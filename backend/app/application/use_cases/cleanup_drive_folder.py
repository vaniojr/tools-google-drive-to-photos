import uuid
from collections.abc import Callable

from app.application.services.google_access_token_service import GoogleAccessTokenService
from app.domain.clock import Clock
from app.domain.entities import AuditEvent
from app.domain.errors import ConflictError, NotFoundError, TemporaryProviderError
from app.domain.repositories import (
    AuditEventRepository,
    MigrationFolderRepository,
    MigrationRepository,
)
from app.integrations.google.drive_port import GoogleDrivePort


class CleanupDriveFolderUseCase:
    """Moves the selected Drive folder itself to Trash once every item
    inside it finished processing cleanly (DEC-065) — an addition beyond
    the originally documented Phase 7 scope (05-modelo-dados.md never
    modeled folder-level trashing), added after real-account validation
    showed the source folder was left behind even when every file inside
    it was successfully migrated.

    Only ever queued when the folder already reached `status ==
    "completed"` (07-roadmap.md Phase 7: no unsupported, failed or
    cleanup-failed item) — but that alone is not proof the folder is safe
    to trash: this project's own inventory only ever looks at direct
    children (07-roadmap.md Phase 3), so a subfolder would never appear in
    `migration_items` at all, and a file could have been added to the
    Drive folder after inventory ran (DEC-033's "source changed after
    confirmation" concern). This use case re-lists the folder's direct
    children right before the destructive call and only trashes it if that
    fresh listing is genuinely empty — anything else is treated as "leave
    it alone", never as an error, since a folder gaining new content is
    not this application's fault or business to override. Trashing a
    non-empty folder would also drag along any unsupported files still
    inside it, silently breaking the documented guarantee that "unsupported
    files remain in Google Drive" (09-google-api.md SS82).
    """

    def __init__(
        self,
        *,
        migration_repository: MigrationRepository,
        migration_folder_repository: MigrationFolderRepository,
        audit_event_repository: AuditEventRepository,
        drive_port: GoogleDrivePort,
        token_service: GoogleAccessTokenService,
        clock: Clock,
    ) -> None:
        self._migrations = migration_repository
        self._migration_folders = migration_folder_repository
        self._audit_events = audit_event_repository
        self._drive_port = drive_port
        self._token_service = token_service
        self._clock = clock

    async def execute(
        self, *, migration_folder_id: str, on_checkpoint: Callable[[], None] | None = None
    ) -> None:
        def _checkpoint() -> None:
            if on_checkpoint is not None:
                on_checkpoint()

        folder = self._migration_folders.get_by_id(migration_folder_id)
        if folder is None:
            raise NotFoundError(
                f"Migration folder {migration_folder_id} does not exist.",
                code="MIGRATION_FOLDER_NOT_FOUND",
            )
        if folder.trashed_at is not None:
            return  # Already done — idempotent no-op if this ever re-executes.
        if folder.status != "completed":
            # Structurally shouldn't happen: only queued once the folder
            # itself reaches `completed` (never for `partially_completed`,
            # which by definition left something behind in Drive on
            # purpose — see the module docstring).
            raise ConflictError(
                "Folder has not completed cleanly yet.", code="MIGRATION_FOLDER_NOT_FOUND"
            )

        migration = self._migrations.get_by_id(folder.migration_id)
        if migration is None:
            raise NotFoundError(
                f"Migration {folder.migration_id} does not exist.", code="MIGRATION_NOT_FOUND"
            )
        if not migration.is_cleanup_enabled:
            # Structurally shouldn't happen: only queued when cleanup was
            # explicitly approved.
            raise ConflictError(
                "Drive cleanup was not approved for this migration.", code="MIGRATION_NOT_FOUND"
            )

        access_token = await self._token_service.get_valid_access_token(migration.user_id)

        files_page = await self._drive_port.list_files(
            access_token=access_token, parent_id=folder.google_drive_folder_id
        )
        folders_page = await self._drive_port.list_folders(
            access_token=access_token, parent_id=folder.google_drive_folder_id
        )
        if files_page.files or folders_page.folders:
            # Something is in there our own records don't know about (a
            # subfolder never inventoried, or a file added after
            # confirmation) — never override that by guessing; just leave
            # the folder alone and record why.
            self._audit_events.append(
                AuditEvent(
                    id=str(uuid.uuid4()),
                    event_type="source_folder_trash_skipped_not_empty",
                    created_at=self._clock.now(),
                    user_id=migration.user_id,
                    migration_id=migration.id,
                    migration_folder_id=folder.id,
                    message="Folder still had content on a fresh listing; left in Drive.",
                )
            )
            _checkpoint()
            return

        try:
            await self._drive_port.trash_file(
                access_token=access_token, file_id=folder.google_drive_folder_id
            )
        except TemporaryProviderError:
            metadata = await self._drive_port.get_file_metadata(
                access_token=access_token, file_id=folder.google_drive_folder_id
            )
            if not metadata.trashed:
                raise  # Genuinely still needs a retry.

        now = self._clock.now()
        folder.mark_source_trashed(now)
        self._migration_folders.update(folder)
        self._audit_events.append(
            AuditEvent(
                id=str(uuid.uuid4()),
                event_type="source_folder_trashed",
                created_at=now,
                user_id=migration.user_id,
                migration_id=migration.id,
                migration_folder_id=folder.id,
            )
        )
        _checkpoint()
