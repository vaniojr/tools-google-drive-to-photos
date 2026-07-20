import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from app.domain.clock import Clock
from app.domain.entities import Job, Migration, MigrationFolder
from app.domain.errors import ConflictError, ValidationError
from app.domain.repositories import (
    ApplicationSettingsRepository,
    JobRepository,
    MigrationFolderRepository,
    MigrationRepository,
)

INVENTORY_MIGRATION_JOB_TYPE = "inventory_migration"


@dataclass(frozen=True)
class SelectedFolder:
    """A folder the user dragged onto the Photos Panel. The frontend already
    has the folder's name from rendering it in the Drive Explorer (Phase 2),
    so it is passed along here instead of the backend making an extra Drive
    call just to look up a name it was already given once."""

    drive_folder_id: str
    name: str


class CreateMigrationDraftUseCase:
    """Creates a migration draft and queues one inventory job per selected
    folder (07-roadmap.md Phase 3: "Drop on Photos Panel -> Create Migration
    Draft -> Queue Inventory Job", 06-fluxos.md SS7). No Drive call happens
    here — this is a pure database write, immediately queueing work for the
    worker rather than doing any inventory itself."""

    def __init__(
        self,
        *,
        migration_repository: MigrationRepository,
        migration_folder_repository: MigrationFolderRepository,
        job_repository: JobRepository,
        application_settings_repository: ApplicationSettingsRepository,
        clock: Clock,
        default_max_attempts: int,
    ) -> None:
        self._migrations = migration_repository
        self._folders = migration_folder_repository
        self._jobs = job_repository
        self._settings = application_settings_repository
        self._clock = clock
        self._default_max_attempts = default_max_attempts

    def execute(self, *, user_id: str, selected_folders: Sequence[SelectedFolder]) -> Migration:
        if not selected_folders:
            raise ValidationError(
                "Select at least one folder before creating a migration.",
                code="MIGRATION_NO_FOLDERS_SELECTED",
            )

        unique_by_drive_id: dict[str, SelectedFolder] = {}
        for folder in selected_folders:
            if folder.drive_folder_id in unique_by_drive_id:
                raise ConflictError(
                    f"Folder {folder.drive_folder_id} was selected more than once.",
                    code="MIGRATION_FOLDER_ALREADY_SELECTED",
                )
            unique_by_drive_id[folder.drive_folder_id] = folder

        now = self._clock.now()
        settings = self._settings.get_by_user_id(user_id)
        is_cleanup_enabled = settings.delete_after_upload if settings else False
        max_attempts = settings.max_retry_attempts if settings else self._default_max_attempts

        migration = Migration(
            id=str(uuid.uuid4()),
            user_id=user_id,
            status="inventory_queued",
            requested_folder_count=len(unique_by_drive_id),
            total_folder_count=0,
            total_file_count=0,
            supported_file_count=0,
            unsupported_file_count=0,
            completed_file_count=0,
            failed_file_count=0,
            cleanup_failed_count=0,
            total_bytes=0,
            processed_bytes=0,
            is_cleanup_enabled=is_cleanup_enabled,
            created_at=now,
            updated_at=now,
        )
        self._migrations.create(migration)

        for selected in unique_by_drive_id.values():
            migration_folder = MigrationFolder(
                id=str(uuid.uuid4()),
                migration_id=migration.id,
                google_drive_folder_id=selected.drive_folder_id,
                source_name=selected.name,
                status="pending_inventory",
                total_file_count=0,
                supported_file_count=0,
                unsupported_file_count=0,
                completed_file_count=0,
                failed_file_count=0,
                total_bytes=0,
                created_at=now,
                updated_at=now,
            )
            self._folders.create(migration_folder)

            self._jobs.create(
                Job(
                    id=str(uuid.uuid4()),
                    user_id=user_id,
                    migration_id=migration.id,
                    migration_folder_id=migration_folder.id,
                    job_type=INVENTORY_MIGRATION_JOB_TYPE,
                    status="pending",
                    priority=0,
                    attempt_count=0,
                    max_attempts=max_attempts,
                    available_at=now,
                    created_at=now,
                    updated_at=now,
                )
            )

        return migration
