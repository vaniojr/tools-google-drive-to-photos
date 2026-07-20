from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.domain.entities import MIGRATION_TERMINAL_STATUSES, Migration, MigrationDashboardTotals
from app.domain.errors import NotFoundError
from app.infrastructure.database.models.migration import MigrationModel


def _to_entity(model: MigrationModel) -> Migration:
    return Migration(
        id=model.id,
        user_id=model.user_id,
        status=model.status,
        requested_folder_count=model.requested_folder_count,
        total_folder_count=model.total_folder_count,
        total_file_count=model.total_file_count,
        supported_file_count=model.supported_file_count,
        unsupported_file_count=model.unsupported_file_count,
        completed_file_count=model.completed_file_count,
        failed_file_count=model.failed_file_count,
        cleanup_failed_count=model.cleanup_failed_count,
        total_bytes=model.total_bytes,
        processed_bytes=model.processed_bytes,
        is_cleanup_enabled=model.is_cleanup_enabled,
        dry_run_snapshot=model.dry_run_snapshot,
        confirmation_version=model.confirmation_version,
        cancellation_requested_at=model.cancellation_requested_at,
        started_at=model.started_at,
        completed_at=model.completed_at,
        failed_at=model.failed_at,
        cancelled_at=model.cancelled_at,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


class SqlAlchemyMigrationRepository:
    """SQLAlchemy-backed implementation of the MigrationRepository protocol."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, migration_id: str) -> Migration | None:
        model = self._session.get(MigrationModel, migration_id)
        return _to_entity(model) if model else None

    def get_by_id_for_user(self, migration_id: str, user_id: str) -> Migration | None:
        model = self._session.execute(
            select(MigrationModel).where(
                MigrationModel.id == migration_id, MigrationModel.user_id == user_id
            )
        ).scalar_one_or_none()
        return _to_entity(model) if model else None

    def list_by_user_id(
        self, user_id: str, *, limit: int, offset: int
    ) -> tuple[list[Migration], int]:
        """Newest first (07-roadmap.md Phase 9 "Migration history") — a
        long-lived account can accumulate many migrations, so this is
        always paginated, never returned in full (same reasoning as
        `MigrationItemRepository.list_by_folder_id_page`)."""
        total = self._session.execute(
            select(func.count())
            .select_from(MigrationModel)
            .where(MigrationModel.user_id == user_id)
        ).scalar_one()
        models = (
            self._session.execute(
                select(MigrationModel)
                .where(MigrationModel.user_id == user_id)
                .order_by(MigrationModel.created_at.desc())
                .limit(limit)
                .offset(offset)
            )
            .scalars()
            .all()
        )
        return [_to_entity(model) for model in models], int(total)

    def create(self, migration: Migration) -> None:
        self._session.add(
            MigrationModel(
                id=migration.id,
                user_id=migration.user_id,
                status=migration.status,
                requested_folder_count=migration.requested_folder_count,
                total_folder_count=migration.total_folder_count,
                total_file_count=migration.total_file_count,
                supported_file_count=migration.supported_file_count,
                unsupported_file_count=migration.unsupported_file_count,
                completed_file_count=migration.completed_file_count,
                failed_file_count=migration.failed_file_count,
                cleanup_failed_count=migration.cleanup_failed_count,
                total_bytes=migration.total_bytes,
                processed_bytes=migration.processed_bytes,
                is_cleanup_enabled=migration.is_cleanup_enabled,
                dry_run_snapshot=migration.dry_run_snapshot,
                confirmation_version=migration.confirmation_version,
                cancellation_requested_at=migration.cancellation_requested_at,
                started_at=migration.started_at,
                completed_at=migration.completed_at,
                failed_at=migration.failed_at,
                cancelled_at=migration.cancelled_at,
                created_at=migration.created_at,
                updated_at=migration.updated_at,
            )
        )
        # Dependent migration_folders/jobs rows reference this id within the
        # same transaction; autoflush is disabled (SS11.3), so flush now.
        self._session.flush()

    def update(self, migration: Migration) -> None:
        model = self._session.get(MigrationModel, migration.id)
        if model is None:
            raise NotFoundError(
                f"Migration {migration.id} does not exist.", code="MIGRATION_NOT_FOUND"
            )
        model.status = migration.status
        model.total_folder_count = migration.total_folder_count
        model.total_file_count = migration.total_file_count
        model.supported_file_count = migration.supported_file_count
        model.unsupported_file_count = migration.unsupported_file_count
        model.completed_file_count = migration.completed_file_count
        model.failed_file_count = migration.failed_file_count
        model.cleanup_failed_count = migration.cleanup_failed_count
        model.total_bytes = migration.total_bytes
        model.processed_bytes = migration.processed_bytes
        model.is_cleanup_enabled = migration.is_cleanup_enabled
        model.dry_run_snapshot = migration.dry_run_snapshot
        model.confirmation_version = migration.confirmation_version
        model.cancellation_requested_at = migration.cancellation_requested_at
        model.started_at = migration.started_at
        model.completed_at = migration.completed_at
        model.failed_at = migration.failed_at
        model.cancelled_at = migration.cancelled_at
        model.updated_at = migration.updated_at

    def get_dashboard_totals_for_user(self, user_id: str) -> MigrationDashboardTotals:
        self._session.flush()
        row = self._session.execute(
            select(
                func.count(),
                func.sum(
                    case((MigrationModel.status.notin_(MIGRATION_TERMINAL_STATUSES), 1), else_=0)
                ),
                func.coalesce(func.sum(MigrationModel.completed_file_count), 0),
                func.coalesce(func.sum(MigrationModel.processed_bytes), 0),
                func.coalesce(
                    func.sum(
                        MigrationModel.failed_file_count + MigrationModel.cleanup_failed_count
                    ),
                    0,
                ),
            ).where(MigrationModel.user_id == user_id)
        ).one()
        total, active, completed_file_count, processed_bytes, failed_items_count = row
        return MigrationDashboardTotals(
            total_migrations=int(total),
            active_migrations=int(active) if active is not None else 0,
            completed_file_count=int(completed_file_count),
            processed_bytes=int(processed_bytes),
            failed_items_count=int(failed_items_count),
        )
