import json
import uuid

from app.domain.clock import Clock
from app.domain.entities import Job, Migration
from app.domain.errors import ConflictError, NotFoundError
from app.domain.repositories import (
    ApplicationSettingsRepository,
    JobRepository,
    MigrationFolderRepository,
    MigrationRepository,
)

CREATE_ALBUM_JOB_TYPE = "create_album"


class ConfirmMigrationUseCase:
    """Confirms a migration's current dry run and immediately queues its
    execution (07-roadmap.md Phase 5): one `create_album` job per folder the
    confirmed snapshot planned an album for. Folders without a planned album
    (`no_supported_media`, roadmap Phase 5 Rule) never get one.

    Reads the album title from the *confirmed* snapshot rather than
    recomputing it, per DEC-033: the confirmed dry run, not a fresh
    recalculation, is authoritative for execution.
    """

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
        self._migration_folders = migration_folder_repository
        self._jobs = job_repository
        self._settings = application_settings_repository
        self._clock = clock
        self._default_max_attempts = default_max_attempts

    def execute(
        self, *, migration_id: str, user_id: str, confirmation_version: int, cleanup_enabled: bool
    ) -> Migration:
        migration = self._migrations.get_by_id_for_user(migration_id, user_id)
        if migration is None:
            raise NotFoundError(
                f"Migration {migration_id} does not exist.", code="MIGRATION_NOT_FOUND"
            )
        if migration.status != "ready_for_confirmation":
            raise ConflictError(
                "This migration is not ready for confirmation.",
                code="MIGRATION_NOT_READY_FOR_CONFIRMATION",
            )
        if migration.confirmation_version is None or migration.dry_run_snapshot is None:
            raise ConflictError(
                "Generate a dry run before confirming this migration.",
                code="MIGRATION_DRY_RUN_NOT_GENERATED",
            )
        # Rule 6 (08-testes.md SS7): reject execution/confirmation once the
        # dry run version the user reviewed is no longer the current one.
        if not migration.matches_confirmation_version(confirmation_version):
            raise ConflictError(
                "This dry run is out of date. Please review it again before confirming.",
                code="MIGRATION_CONFIRMATION_VERSION_OUTDATED",
            )

        now = self._clock.now()
        migration.confirm(cleanup_enabled=cleanup_enabled, now=now)

        snapshot = json.loads(migration.dry_run_snapshot)
        title_by_drive_folder_id: dict[str, str] = {
            folder["drive_folder_id"]: folder["target_album_title"]
            for folder in snapshot["folders"]
            if folder["target_album_title"] is not None
        }

        settings = self._settings.get_by_user_id(user_id)
        max_attempts = settings.max_retry_attempts if settings else self._default_max_attempts

        for folder in self._migration_folders.list_by_migration_id(migration.id):
            planned_title = title_by_drive_folder_id.get(folder.google_drive_folder_id)
            if planned_title is None:
                continue  # No supported media in this folder — no album planned.

            folder.queue_album_creation(target_album_title=planned_title, now=now)
            self._migration_folders.update(folder)

            self._jobs.create(
                Job(
                    id=str(uuid.uuid4()),
                    user_id=user_id,
                    migration_id=migration.id,
                    migration_folder_id=folder.id,
                    job_type=CREATE_ALBUM_JOB_TYPE,
                    status="pending",
                    priority=0,
                    attempt_count=0,
                    max_attempts=max_attempts,
                    available_at=now,
                    created_at=now,
                    updated_at=now,
                )
            )

        migration.queue_execution(now)
        self._migrations.update(migration)
        return migration
