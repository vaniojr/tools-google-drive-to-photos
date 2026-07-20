import uuid
from collections.abc import Callable
from datetime import datetime

from app.application.services.google_access_token_service import GoogleAccessTokenService
from app.domain.clock import Clock
from app.domain.entities import Migration, MigrationItem
from app.domain.errors import NotFoundError
from app.domain.file_classification import classify_file
from app.domain.repositories import (
    MigrationFolderRepository,
    MigrationItemRepository,
    MigrationRepository,
)
from app.integrations.google.drive_models import DriveFile
from app.integrations.google.drive_port import GoogleDrivePort

_UNSUPPORTED_COMPATIBILITY_STATUSES = frozenset(
    {
        "unsupported_mime_type",
        "unsupported_extension",
        "file_too_large",
        "missing_metadata",
        "permission_denied",
        "manual_review_required",
    }
)


class InventoryFolderUseCase:
    """Analyzes a single selected Drive folder: lists its direct-child files
    (never subfolders), classifies each one, and persists the results
    (06-fluxos.md SS8, 07-roadmap.md Phase 3).

    Raises on any Drive/infrastructure failure instead of catching them —
    turning a failure into a scheduled retry or a terminal failure is the
    job-processing layer's responsibility (ProcessInventoryJobUseCase), not
    this use case's. This one only knows how to do the inventory itself.
    """

    def __init__(
        self,
        *,
        migration_repository: MigrationRepository,
        migration_folder_repository: MigrationFolderRepository,
        migration_item_repository: MigrationItemRepository,
        drive_port: GoogleDrivePort,
        token_service: GoogleAccessTokenService,
        clock: Clock,
    ) -> None:
        self._migrations = migration_repository
        self._migration_folders = migration_folder_repository
        self._migration_items = migration_item_repository
        self._drive_port = drive_port
        self._token_service = token_service
        self._clock = clock

    async def execute(
        self, *, migration_folder_id: str, on_page: Callable[[], None] | None = None
    ) -> None:
        folder = self._migration_folders.get_by_id(migration_folder_id)
        if folder is None:
            raise NotFoundError(
                f"Migration folder {migration_folder_id} does not exist.",
                code="MIGRATION_FOLDER_NOT_FOUND",
            )
        migration = self._migrations.get_by_id(folder.migration_id)
        if migration is None:
            raise NotFoundError(
                f"Migration {folder.migration_id} does not exist.", code="MIGRATION_NOT_FOUND"
            )

        now = self._clock.now()
        if migration.status == "inventory_queued":
            migration.start_inventory(now)
            self._migrations.update(migration)

        folder.start_inventory(now)
        self._migration_folders.update(folder)

        access_token = await self._token_service.get_valid_access_token(migration.user_id)

        page_token: str | None = None
        while True:
            page = await self._drive_port.list_files(
                access_token=access_token,
                parent_id=folder.google_drive_folder_id,
                page_token=page_token,
            )
            for drive_file in page.files:
                self._upsert_item(folder_id=folder.id, drive_file=drive_file, now=now)

            page_token = page.next_page_token
            if on_page is not None:
                on_page()
            if not page_token:
                break

        self._complete_folder(folder.id, now=now)
        self._maybe_finalize_migration(migration, now=now)

    def _upsert_item(self, *, folder_id: str, drive_file: DriveFile, now: datetime) -> None:
        compatibility_status = classify_file(
            file_name=drive_file.name,
            mime_type=drive_file.mime_type,
            size_bytes=drive_file.size_bytes,
            can_download=drive_file.can_download,
        )
        status = (
            "unsupported"
            if compatibility_status in _UNSUPPORTED_COMPATIBILITY_STATUSES
            else "discovered"
        )
        extension = drive_file.name.rsplit(".", 1)[1].lower() if "." in drive_file.name else None

        existing = self._migration_items.get_by_folder_and_drive_file(folder_id, drive_file.id)
        if existing is not None:
            # Re-running inventory (retry or worker restart) must not
            # duplicate rows — reclassify the existing one in place instead.
            existing.compatibility_status = compatibility_status
            existing.status = status
            existing.mime_type = drive_file.mime_type
            existing.size_bytes = drive_file.size_bytes
            existing.updated_at = now
            self._migration_items.update(existing)
            return

        self._migration_items.create(
            MigrationItem(
                id=str(uuid.uuid4()),
                migration_folder_id=folder_id,
                google_drive_file_id=drive_file.id,
                google_drive_version=drive_file.version,
                file_name=drive_file.name,
                extension=extension,
                mime_type=drive_file.mime_type,
                size_bytes=drive_file.size_bytes,
                checksum_md5=drive_file.md5_checksum,
                modified_at_source=drive_file.modified_time,
                thumbnail_url=drive_file.thumbnail_url,
                compatibility_status=compatibility_status,
                status=status,
                attempt_count=0,
                cleanup_attempt_count=0,
                is_retryable=False,
                created_at=now,
                updated_at=now,
            )
        )

    def _complete_folder(self, folder_id: str, *, now: datetime) -> None:
        counts = self._migration_items.count_by_compatibility(folder_id)
        total_bytes = self._migration_items.sum_size_bytes(folder_id)
        supported = counts.get("supported_photo", 0) + counts.get("supported_video", 0)
        total_file_count = sum(counts.values())
        unsupported_file_count = total_file_count - supported

        folder = self._migration_folders.get_by_id(folder_id)
        if folder is None:
            raise NotFoundError(
                f"Migration folder {folder_id} does not exist.", code="MIGRATION_FOLDER_NOT_FOUND"
            )
        folder.complete_inventory(
            total_file_count=total_file_count,
            supported_file_count=supported,
            unsupported_file_count=unsupported_file_count,
            total_bytes=total_bytes,
            now=now,
        )
        self._migration_folders.update(folder)

    def _maybe_finalize_migration(self, migration: Migration, *, now: datetime) -> None:
        """Once every sibling folder has reached a terminal inventory state,
        rolls counters up onto the migration and marks it ready for
        confirmation. Recomputed from the folders every time (not
        incrementally trusted), so this is safe to call redundantly from
        several folders finishing around the same time, or after a retry
        (05-modelo-dados.md SS26: a reconciliation pass must be able to
        recalculate counters).

        Re-fetches the migration first and bails out if it is no longer
        `inventory_queued`/`inventory_running` — the user may have cancelled
        it (Phase 4) from a separate request while this folder's inventory
        was still in flight, and a stale in-memory `migration` object must
        never blindly overwrite that with `ready_for_confirmation`.
        """
        current = self._migrations.get_by_id(migration.id)
        if current is None or current.status not in ("inventory_queued", "inventory_running"):
            return

        siblings = self._migration_folders.list_by_migration_id(migration.id)
        if not siblings or not all(sibling.is_inventory_terminal() for sibling in siblings):
            return

        migration = current
        migration.apply_inventory_rollup(
            total_folder_count=len(siblings),
            total_file_count=sum(sibling.total_file_count for sibling in siblings),
            supported_file_count=sum(sibling.supported_file_count for sibling in siblings),
            unsupported_file_count=sum(sibling.unsupported_file_count for sibling in siblings),
            total_bytes=sum(sibling.total_bytes for sibling in siblings),
            now=now,
        )
        migration.mark_ready_for_confirmation(now)
        self._migrations.update(migration)
