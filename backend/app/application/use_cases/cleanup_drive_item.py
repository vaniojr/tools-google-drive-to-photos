import uuid
from collections.abc import Callable

from app.application.services.google_access_token_service import GoogleAccessTokenService
from app.application.use_cases.recalculate_upload_progress import RecalculateUploadProgressUseCase
from app.domain.clock import Clock
from app.domain.entities import AuditEvent
from app.domain.errors import ConflictError, NotFoundError, TemporaryProviderError
from app.domain.repositories import (
    AuditEventRepository,
    MigrationFolderRepository,
    MigrationItemRepository,
    MigrationRepository,
)
from app.integrations.google.drive_port import GoogleDrivePort

_CONFIRMATION_EVENT_TYPE = "item_confirmation_persisted"


class CleanupDriveItemUseCase:
    """Moves one already-uploaded item's Drive source to Trash
    (07-roadmap.md Phase 7, 09-google-api.md SS34). Only ever reached after
    `ProcessMediaItemUseCase` has already committed the
    `item_confirmation_persisted` audit event — the precondition this use
    case re-validates before ever calling Drive (SS35), never trusting the
    caller alone.

    Raises on any failure; deciding retry-vs-terminal is
    `ProcessCleanupDriveItemJobUseCase`'s job, mirroring how
    `ProcessMediaItemUseCase` leaves that decision to
    `ProcessMediaItemJobUseCase`. The one exception this use case *does*
    resolve itself is an ambiguous `trash_file` result (timeout/5xx): it
    reconciles via `get_file_metadata` (SS36) before deciding whether the
    file is already trashed (success) or genuinely still needs a retry —
    the upload itself must never be repeated regardless of the outcome.
    """

    def __init__(
        self,
        *,
        migration_repository: MigrationRepository,
        migration_folder_repository: MigrationFolderRepository,
        migration_item_repository: MigrationItemRepository,
        audit_event_repository: AuditEventRepository,
        drive_port: GoogleDrivePort,
        token_service: GoogleAccessTokenService,
        recalculate_progress_use_case: RecalculateUploadProgressUseCase,
        clock: Clock,
    ) -> None:
        self._migrations = migration_repository
        self._migration_folders = migration_folder_repository
        self._migration_items = migration_item_repository
        self._audit_events = audit_event_repository
        self._drive_port = drive_port
        self._token_service = token_service
        self._recalculate_progress = recalculate_progress_use_case
        self._clock = clock

    async def execute(
        self, *, migration_item_id: str, on_checkpoint: Callable[[], None] | None = None
    ) -> None:
        """`on_checkpoint` releases SQLite's write lock before the Drive
        network call, mirroring every other Phase 6/7 use case
        (`ProcessMediaItemUseCase`'s docstring has the full reasoning)."""

        def _checkpoint() -> None:
            if on_checkpoint is not None:
                on_checkpoint()

        item = self._migration_items.get_by_id(migration_item_id)
        if item is None:
            raise NotFoundError(
                f"Migration item {migration_item_id} does not exist.",
                code="MIGRATION_ITEM_NOT_FOUND",
            )
        if item.status == "completed":
            return  # Already done — idempotent no-op if this ever re-executes.
        if item.google_photos_media_item_id is None:
            # Structurally shouldn't happen: this job type is only ever
            # queued right after `ProcessMediaItemUseCase` persists it.
            raise ConflictError(
                "Item has no persisted Google Photos media item yet.",
                code="MIGRATION_ITEM_NOT_FOUND",
            )
        if not self._audit_events.exists_for_item(
            migration_item_id=item.id, event_type=_CONFIRMATION_EVENT_TYPE
        ):
            # Defensive: the Drive Trash precondition (09-google-api.md
            # SS35) — never call Drive without the durable proof that the
            # upload was already safely persisted.
            raise ConflictError(
                "No upload confirmation audit event exists for this item yet.",
                code="MIGRATION_ITEM_NOT_FOUND",
            )

        folder = self._migration_folders.get_by_id(item.migration_folder_id)
        if folder is None:
            raise NotFoundError(
                f"Migration folder {item.migration_folder_id} does not exist.",
                code="MIGRATION_FOLDER_NOT_FOUND",
            )
        migration = self._migrations.get_by_id(folder.migration_id)
        if migration is None:
            raise NotFoundError(
                f"Migration {folder.migration_id} does not exist.", code="MIGRATION_NOT_FOUND"
            )
        if not migration.is_cleanup_enabled:
            # Structurally shouldn't happen: `ProcessMediaItemUseCase` only
            # queues this job type when cleanup was explicitly approved.
            raise ConflictError(
                "Drive cleanup was not approved for this migration.", code="MIGRATION_NOT_FOUND"
            )

        access_token = await self._token_service.get_valid_access_token(migration.user_id)

        now = self._clock.now()
        item.start_trashing_source(now)
        self._migration_items.update(item)
        _checkpoint()

        try:
            await self._drive_port.trash_file(
                access_token=access_token, file_id=item.google_drive_file_id
            )
        except TemporaryProviderError:
            metadata = await self._drive_port.get_file_metadata(
                access_token=access_token, file_id=item.google_drive_file_id
            )
            if not metadata.trashed:
                raise  # Genuinely still needs a retry — never repeat the upload either way.

        now = self._clock.now()
        item.mark_completed(now)
        self._migration_items.update(item)
        self._audit_events.append(
            AuditEvent(
                id=str(uuid.uuid4()),
                event_type="source_trashed",
                created_at=now,
                user_id=migration.user_id,
                migration_id=migration.id,
                migration_folder_id=folder.id,
                migration_item_id=item.id,
                new_status=item.status,
            )
        )
        self._recalculate_progress.execute(migration_folder_id=folder.id)
        _checkpoint()
