import uuid
from datetime import datetime

from app.domain.clock import Clock
from app.domain.entities import (
    FOLDER_PROCESSING_TERMINAL_STATUSES,
    ITEM_PROCESSING_TERMINAL_STATUSES,
    SUCCESSFULLY_UPLOADED_ITEM_STATUSES,
    Job,
    Migration,
)
from app.domain.repositories import (
    ApplicationSettingsRepository,
    JobRepository,
    MigrationFolderRepository,
    MigrationItemRepository,
    MigrationRepository,
)

CLEANUP_DRIVE_FOLDER_JOB_TYPE = "cleanup_drive_folder"


class RecalculateUploadProgressUseCase:
    """Rolls upload and cleanup counters up from `migration_items` onto the
    owning folder and migration (05-modelo-dados.md SS26: counters are
    derived data, recomputed — never incrementally trusted), and advances
    folder/migration `status` to a terminal value once every item (Phase 6)
    and, when enabled, its Drive cleanup (Phase 7) has finished. Shared by
    `ProcessMediaItemUseCase`, `ProcessMediaItemJobUseCase` and
    `ProcessCleanupDriveItemJobUseCase`, mirroring `InventoryFolderUseCase`'s
    rollup pattern from Phase 3.

    A folder that reaches `completed` (never `partially_completed`, which
    means something was deliberately left in Drive) also gets a
    `cleanup_drive_folder` job queued when the migration approved cleanup —
    an addition beyond Phase 7's original documented scope, added after
    real-account validation showed the selected Drive folder itself was
    left behind even when every file inside it migrated successfully
    (DEC-065; see `CleanupDriveFolderUseCase` for the safety reasoning).
    """

    def __init__(
        self,
        *,
        migration_repository: MigrationRepository,
        migration_folder_repository: MigrationFolderRepository,
        migration_item_repository: MigrationItemRepository,
        job_repository: JobRepository,
        application_settings_repository: ApplicationSettingsRepository,
        default_max_attempts: int,
        clock: Clock,
    ) -> None:
        self._migrations = migration_repository
        self._migration_folders = migration_folder_repository
        self._migration_items = migration_item_repository
        self._jobs = job_repository
        self._settings = application_settings_repository
        self._default_max_attempts = default_max_attempts
        self._clock = clock

    def execute(self, *, migration_folder_id: str) -> None:
        folder = self._migration_folders.get_by_id(migration_folder_id)
        if folder is None:
            return

        migration = self._migrations.get_by_id(folder.migration_id)
        if migration is None:
            return

        now = self._clock.now()
        counts = self._migration_items.count_by_status(folder.id)
        completed_file_count = sum(
            counts.get(status, 0) for status in SUCCESSFULLY_UPLOADED_ITEM_STATUSES
        )
        folder.apply_upload_progress(
            completed_file_count=completed_file_count,
            failed_file_count=counts.get("failed", 0),
            now=now,
        )
        if folder.status == "processing" and self._is_folder_processing_done(counts):
            outcome = "completed" if self._folder_fully_succeeded(counts) else "partially_completed"
            folder.complete_processing(outcome=outcome, now=now)
            if outcome == "completed" and migration.is_cleanup_enabled:
                self._queue_folder_cleanup_job(folder_id=folder.id, migration=migration, now=now)
        self._migration_folders.update(folder)

        siblings = self._migration_folders.list_by_migration_id(migration.id)
        sibling_counts = {
            sibling.id: self._migration_items.count_by_status(sibling.id) for sibling in siblings
        }
        migration.apply_upload_progress(
            completed_file_count=sum(sibling.completed_file_count for sibling in siblings),
            failed_file_count=sum(sibling.failed_file_count for sibling in siblings),
            processed_bytes=sum(
                self._migration_items.sum_uploaded_size_bytes(sibling.id) for sibling in siblings
            ),
            now=now,
        )
        migration.apply_cleanup_progress(
            cleanup_failed_count=sum(
                counts.get("uploaded_cleanup_failed", 0) for counts in sibling_counts.values()
            ),
            now=now,
        )
        if migration.status in {"queued", "running"} and all(
            sibling.status in FOLDER_PROCESSING_TERMINAL_STATUSES for sibling in siblings
        ):
            outcome = (
                "completed"
                if all(sibling.status == "completed" for sibling in siblings)
                else "partially_completed"
            )
            migration.complete_processing(outcome=outcome, now=now)
        self._migrations.update(migration)

    def _queue_folder_cleanup_job(
        self, *, folder_id: str, migration: Migration, now: datetime
    ) -> None:
        settings = self._settings.get_by_user_id(migration.user_id)
        max_attempts = settings.max_retry_attempts if settings else self._default_max_attempts
        self._jobs.create(
            Job(
                id=str(uuid.uuid4()),
                user_id=migration.user_id,
                migration_id=migration.id,
                migration_folder_id=folder_id,
                job_type=CLEANUP_DRIVE_FOLDER_JOB_TYPE,
                status="pending",
                priority=0,
                attempt_count=0,
                max_attempts=max_attempts,
                available_at=now,
                created_at=now,
                updated_at=now,
            )
        )

    def _is_folder_processing_done(self, counts: dict[str, int]) -> bool:
        non_terminal = sum(
            count
            for status, count in counts.items()
            if status not in ITEM_PROCESSING_TERMINAL_STATUSES
        )
        return non_terminal == 0 and sum(counts.values()) > 0

    def _folder_fully_succeeded(self, counts: dict[str, int]) -> bool:
        return not any(
            counts.get(status, 0) > 0
            for status in ("unsupported", "failed", "uploaded_cleanup_failed", "cancelled")
        )
