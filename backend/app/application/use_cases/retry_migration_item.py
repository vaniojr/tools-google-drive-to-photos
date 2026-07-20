import uuid

from app.domain.clock import Clock
from app.domain.entities import AuditEvent, Job, MigrationItem
from app.domain.errors import ConflictError, NotFoundError
from app.domain.repositories import (
    ApplicationSettingsRepository,
    AuditEventRepository,
    JobRepository,
    MigrationFolderRepository,
    MigrationItemRepository,
    MigrationRepository,
)

PROCESS_MEDIA_ITEM_JOB_TYPE = "process_media_item"
CLEANUP_DRIVE_ITEM_JOB_TYPE = "cleanup_drive_item"

# BR-007 (02-requisitos.md): "Retry only processes failed files." A
# `manual_action_required` item is included here too — per the user's
# explicit choice for this phase, its risk (a possible duplicate media
# item, since there is no correlation-search API to safely auto-resolve
# the Critical Ambiguity Window — DEC-058/09-google-api.md SS71) is
# disclosed in the frontend's manual action panel, not hidden by refusing
# the retry outright. `unsupported`/`completed`/any in-flight status are
# never eligible.
RETRYABLE_ITEM_STATUSES = frozenset({"failed", "manual_action_required", "uploaded_cleanup_failed"})
# These two restart the whole download/upload/create-media-item sequence
# from scratch (08-testes.md SS22 "failed upload retries upload").
# `uploaded_cleanup_failed` is the exception — 05-modelo-dados.md SS15's
# "a retry in this state must only repeat the cleanup step" — so it is not
# reset at all; a fresh `cleanup_drive_item` job re-enters
# `CleanupDriveItemUseCase`, which is already re-entrant regardless of the
# item's current status.
_RESTART_FROM_SCRATCH_STATUSES = frozenset({"failed", "manual_action_required"})
_FOLDER_REOPEN_STATUSES = frozenset({"completed", "partially_completed", "failed"})
_MIGRATION_REOPEN_STATUSES = frozenset({"partially_completed", "failed"})


class RetryMigrationItemUseCase:
    """Retries one eligible item (07-roadmap.md Phase 8, FR-016). Always
    creates a brand-new `Job` row rather than reviving the old, already
    terminal one — keeping the failed attempt's own history intact for
    audit (BR-009, FR-017 "History must include ... Retries") instead of
    overwriting it in place.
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
        default_max_attempts: int,
        clock: Clock,
    ) -> None:
        self._migrations = migration_repository
        self._migration_folders = migration_folder_repository
        self._migration_items = migration_item_repository
        self._jobs = job_repository
        self._audit_events = audit_event_repository
        self._settings = application_settings_repository
        self._default_max_attempts = default_max_attempts
        self._clock = clock

    def execute(self, *, migration_id: str, migration_item_id: str, user_id: str) -> MigrationItem:
        migration = self._migrations.get_by_id_for_user(migration_id, user_id)
        if migration is None:
            raise NotFoundError(
                f"Migration {migration_id} does not exist.", code="MIGRATION_NOT_FOUND"
            )
        if migration.status in {"cancellation_requested", "cancelled"}:
            raise ConflictError("This migration was cancelled.", code="MIGRATION_NOT_RETRYABLE")

        item = self._migration_items.get_by_id(migration_item_id)
        if item is None:
            raise NotFoundError(
                f"Migration item {migration_item_id} does not exist.",
                code="MIGRATION_ITEM_NOT_FOUND",
            )
        folder = self._migration_folders.get_by_id(item.migration_folder_id)
        if folder is None or folder.migration_id != migration.id:
            # Never reveal whether an item id from another user's/migration's
            # data exists at all.
            raise NotFoundError(
                f"Migration item {migration_item_id} does not exist.",
                code="MIGRATION_ITEM_NOT_FOUND",
            )
        if item.status not in RETRYABLE_ITEM_STATUSES:
            raise ConflictError(
                "This item is not eligible for retry.", code="MIGRATION_ITEM_NOT_RETRYABLE"
            )

        now = self._clock.now()
        if item.status in _RESTART_FROM_SCRATCH_STATUSES:
            item.mark_ready(now)
            self._migration_items.update(item)
            job_type = PROCESS_MEDIA_ITEM_JOB_TYPE
        else:
            job_type = CLEANUP_DRIVE_ITEM_JOB_TYPE

        settings = self._settings.get_by_user_id(migration.user_id)
        max_attempts = settings.max_retry_attempts if settings else self._default_max_attempts
        self._jobs.create(
            Job(
                id=str(uuid.uuid4()),
                user_id=migration.user_id,
                migration_id=migration.id,
                migration_folder_id=folder.id,
                migration_item_id=item.id,
                job_type=job_type,
                status="pending",
                priority=0,
                attempt_count=0,
                max_attempts=max_attempts,
                available_at=now,
                created_at=now,
                updated_at=now,
            )
        )
        self._audit_events.append(
            AuditEvent(
                id=str(uuid.uuid4()),
                event_type="item_retry_requested",
                created_at=now,
                user_id=migration.user_id,
                migration_id=migration.id,
                migration_folder_id=folder.id,
                migration_item_id=item.id,
                previous_status=item.status if job_type == CLEANUP_DRIVE_ITEM_JOB_TYPE else None,
            )
        )

        # The folder/migration may have already reached a terminal outcome
        # around this item's earlier failure — reopen so a subsequent
        # `RecalculateUploadProgressUseCase` call can re-close it once the
        # retry finishes, instead of leaving a stale `completed`/
        # `partially_completed` status that no longer reflects reality.
        if folder.status in _FOLDER_REOPEN_STATUSES:
            folder.reopen_for_retry(now)
            self._migration_folders.update(folder)
        if migration.status in _MIGRATION_REOPEN_STATUSES:
            migration.reopen_for_retry(now)
            self._migrations.update(migration)

        return item
