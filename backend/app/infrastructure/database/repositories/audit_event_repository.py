from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session

from app.domain.entities import AuditEvent
from app.infrastructure.database.models.audit_event import AuditEventModel


def _to_entity(model: AuditEventModel) -> AuditEvent:
    return AuditEvent(
        id=model.id,
        event_type=model.event_type,
        created_at=model.created_at,
        user_id=model.user_id,
        migration_id=model.migration_id,
        migration_folder_id=model.migration_folder_id,
        migration_item_id=model.migration_item_id,
        previous_status=model.previous_status,
        new_status=model.new_status,
        message=model.message,
        metadata=model.event_metadata,
        correlation_id=model.correlation_id,
    )


class SqlAlchemyAuditEventRepository:
    """SQLAlchemy-backed implementation of the AuditEventRepository
    protocol. Append-only by construction — no `update`/`delete` method
    exists here (05-modelo-dados.md SS19)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def append(self, event: AuditEvent) -> None:
        self._session.add(
            AuditEventModel(
                id=event.id,
                user_id=event.user_id,
                migration_id=event.migration_id,
                migration_folder_id=event.migration_folder_id,
                migration_item_id=event.migration_item_id,
                event_type=event.event_type,
                previous_status=event.previous_status,
                new_status=event.new_status,
                message=event.message,
                event_metadata=event.metadata,
                correlation_id=event.correlation_id,
                created_at=event.created_at,
            )
        )

    def exists_for_item(self, *, migration_item_id: str, event_type: str) -> bool:
        self._session.flush()
        return bool(
            self._session.execute(
                select(
                    exists().where(
                        AuditEventModel.migration_item_id == migration_item_id,
                        AuditEventModel.event_type == event_type,
                    )
                )
            ).scalar()
        )

    def list_by_migration_id(
        self, migration_id: str, *, limit: int, offset: int
    ) -> tuple[list[AuditEvent], int]:
        """Newest first (07-roadmap.md Phase 9 "Audit timeline") — the
        immutable, append-only trail is a natural fit for the same
        newest-first pagination convention used everywhere else."""
        self._session.flush()
        total = self._session.execute(
            select(func.count())
            .select_from(AuditEventModel)
            .where(AuditEventModel.migration_id == migration_id)
        ).scalar_one()
        models = (
            self._session.execute(
                select(AuditEventModel)
                .where(AuditEventModel.migration_id == migration_id)
                .order_by(AuditEventModel.created_at.desc())
                .limit(limit)
                .offset(offset)
            )
            .scalars()
            .all()
        )
        return [_to_entity(model) for model in models], int(total)

    def list_all_by_migration_id(self, migration_id: str) -> list[AuditEvent]:
        self._session.flush()
        models = (
            self._session.execute(
                select(AuditEventModel)
                .where(AuditEventModel.migration_id == migration_id)
                .order_by(AuditEventModel.created_at.desc())
            )
            .scalars()
            .all()
        )
        return [_to_entity(model) for model in models]
