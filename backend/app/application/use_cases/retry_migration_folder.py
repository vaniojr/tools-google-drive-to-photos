import uuid

from app.application.use_cases.retry_migration_item import (
    RETRYABLE_ITEM_STATUSES,
    RetryMigrationItemUseCase,
)
from app.domain.clock import Clock
from app.domain.entities import AuditEvent, Job, MigrationFolder
from app.domain.errors import ConflictError, NotFoundError
from app.domain.repositories import (
    ApplicationSettingsRepository,
    AuditEventRepository,
    JobRepository,
    MigrationFolderRepository,
    MigrationItemRepository,
    MigrationRepository,
)

CREATE_ALBUM_JOB_TYPE = "create_album"


class RetryMigrationFolderUseCase:
    """Retries one folder (07-roadmap.md Phase 8, FR-016): "only eligible
    items are scheduled; completed items remain untouched; album is
    reused" (08-testes.md SS22).

    Two distinct failure shapes exist at the folder level:

    * The album itself was never created (`target_album_id is None`,
      `status == "failed"`) — retried by reusing the already-known
      `target_album_title` (never recomputed — DEC-033's confirmed
      snapshot is still authoritative) and queuing a fresh `create_album`
      job.
    * The album exists but some items inside it failed — delegated to
      `RetryMigrationItemUseCase` per eligible item, so the exact same
      eligibility rules and job-type decisions apply at every level
      (no duplicated logic between item/folder/migration retry).
    """

    def __init__(
        self,
        *,
        migration_repository: MigrationRepository,
        migration_folder_repository: MigrationFolderRepository,
        migration_item_repository: MigrationItemRepository,
        job_repository: JobRepository,
        audit_event_repository: AuditEventRepository,
        application_settings_repository: ApplicationSettingsRepository,
        retry_migration_item_use_case: RetryMigrationItemUseCase,
        default_max_attempts: int,
        clock: Clock,
    ) -> None:
        self._migrations = migration_repository
        self._migration_folders = migration_folder_repository
        self._migration_items = migration_item_repository
        self._jobs = job_repository
        self._audit_events = audit_event_repository
        self._settings = application_settings_repository
        self._retry_item = retry_migration_item_use_case
        self._default_max_attempts = default_max_attempts
        self._clock = clock

    def execute(
        self, *, migration_id: str, migration_folder_id: str, user_id: str
    ) -> MigrationFolder:
        migration = self._migrations.get_by_id_for_user(migration_id, user_id)
        if migration is None:
            raise NotFoundError(
                f"Migration {migration_id} does not exist.", code="MIGRATION_NOT_FOUND"
            )
        if migration.status in {"cancellation_requested", "cancelled"}:
            raise ConflictError("This migration was cancelled.", code="MIGRATION_NOT_RETRYABLE")
        folder = self._migration_folders.get_by_id(migration_folder_id)
        if folder is None or folder.migration_id != migration.id:
            raise NotFoundError(
                f"Migration folder {migration_folder_id} does not exist.",
                code="MIGRATION_FOLDER_NOT_FOUND",
            )

        now = self._clock.now()

        if folder.target_album_id is None:
            if folder.status != "failed" or folder.target_album_title is None:
                raise ConflictError(
                    "This folder is not eligible for retry.", code="MIGRATION_FOLDER_NOT_RETRYABLE"
                )
            folder.queue_album_creation(target_album_title=folder.target_album_title, now=now)
            self._migration_folders.update(folder)

            settings = self._settings.get_by_user_id(migration.user_id)
            max_attempts = settings.max_retry_attempts if settings else self._default_max_attempts
            self._jobs.create(
                Job(
                    id=str(uuid.uuid4()),
                    user_id=migration.user_id,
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
        else:
            retried_any = False
            for item in self._migration_items.list_by_folder_id(folder.id):
                if item.status in RETRYABLE_ITEM_STATUSES:
                    self._retry_item.execute(
                        migration_id=migration.id, migration_item_id=item.id, user_id=user_id
                    )
                    retried_any = True
            if not retried_any:
                raise ConflictError(
                    "This folder has no items eligible for retry.",
                    code="MIGRATION_FOLDER_NOT_RETRYABLE",
                )
            # `_retry_item` already reopens the folder/migration per item,
            # but re-fetch here since those calls used their own instances.
            folder = self._migration_folders.get_by_id(folder.id) or folder

        self._audit_events.append(
            AuditEvent(
                id=str(uuid.uuid4()),
                event_type="folder_retry_requested",
                created_at=now,
                user_id=migration.user_id,
                migration_id=migration.id,
                migration_folder_id=folder.id,
            )
        )
        return folder
