from dataclasses import dataclass

from app.domain.entities import AuditEvent
from app.domain.errors import NotFoundError
from app.domain.repositories import AuditEventRepository, MigrationRepository


@dataclass(frozen=True)
class AuditTimelinePage:
    events: list[AuditEvent]
    total_count: int


class GetAuditTimelineUseCase:
    """Returns one migration's immutable audit trail, newest first
    (07-roadmap.md Phase 9 "Audit timeline") — scoped to its owner, same
    ownership check as every other per-migration read."""

    def __init__(
        self,
        *,
        migration_repository: MigrationRepository,
        audit_event_repository: AuditEventRepository,
    ) -> None:
        self._migrations = migration_repository
        self._audit_events = audit_event_repository

    def execute(
        self, *, migration_id: str, user_id: str, limit: int, offset: int
    ) -> AuditTimelinePage:
        migration = self._migrations.get_by_id_for_user(migration_id, user_id)
        if migration is None:
            raise NotFoundError(
                f"Migration {migration_id} does not exist.", code="MIGRATION_NOT_FOUND"
            )
        events, total_count = self._audit_events.list_by_migration_id(
            migration.id, limit=limit, offset=offset
        )
        return AuditTimelinePage(events=events, total_count=total_count)
