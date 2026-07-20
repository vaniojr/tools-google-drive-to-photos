import uuid

from app.application.use_cases.retry_migration_folder import RetryMigrationFolderUseCase
from app.domain.clock import Clock
from app.domain.entities import AuditEvent, Migration
from app.domain.errors import ConflictError, NotFoundError
from app.domain.repositories import (
    AuditEventRepository,
    MigrationFolderRepository,
    MigrationRepository,
)

_RETRYABLE_MIGRATION_STATUSES = frozenset({"failed", "partially_completed"})
_RETRYABLE_FOLDER_STATUSES = frozenset({"failed", "partially_completed"})


class RetryMigrationUseCase:
    """Retries an entire migration (07-roadmap.md Phase 8, FR-016):
    "all eligible failed items are scheduled; completed folders are not
    restarted unnecessarily" (08-testes.md SS22). Delegates to
    `RetryMigrationFolderUseCase` per eligible folder rather than
    duplicating its album-reuse/item-eligibility logic.
    """

    def __init__(
        self,
        *,
        migration_repository: MigrationRepository,
        migration_folder_repository: MigrationFolderRepository,
        audit_event_repository: AuditEventRepository,
        retry_migration_folder_use_case: RetryMigrationFolderUseCase,
        clock: Clock,
    ) -> None:
        self._migrations = migration_repository
        self._migration_folders = migration_folder_repository
        self._audit_events = audit_event_repository
        self._retry_folder = retry_migration_folder_use_case
        self._clock = clock

    def execute(self, *, migration_id: str, user_id: str) -> Migration:
        migration = self._migrations.get_by_id_for_user(migration_id, user_id)
        if migration is None:
            raise NotFoundError(
                f"Migration {migration_id} does not exist.", code="MIGRATION_NOT_FOUND"
            )
        if migration.status not in _RETRYABLE_MIGRATION_STATUSES:
            raise ConflictError(
                "This migration is not eligible for retry.", code="MIGRATION_NOT_RETRYABLE"
            )

        now = self._clock.now()
        retried_any = False
        for folder in self._migration_folders.list_by_migration_id(migration.id):
            if folder.status in _RETRYABLE_FOLDER_STATUSES:
                self._retry_folder.execute(
                    migration_id=migration.id, migration_folder_id=folder.id, user_id=user_id
                )
                retried_any = True

        if not retried_any:
            raise ConflictError(
                "This migration has no folders eligible for retry.",
                code="MIGRATION_NOT_RETRYABLE",
            )

        self._audit_events.append(
            AuditEvent(
                id=str(uuid.uuid4()),
                event_type="migration_retry_requested",
                created_at=now,
                user_id=migration.user_id,
                migration_id=migration.id,
            )
        )
        # `_retry_folder` -> `_retry_item` already reopened the migration
        # to `running` as a side effect of retrying its first eligible
        # item; re-fetch so the response reflects that.
        return self._migrations.get_by_id(migration.id) or migration
