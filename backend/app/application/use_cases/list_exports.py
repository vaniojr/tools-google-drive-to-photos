from app.domain.entities import Export
from app.domain.errors import NotFoundError
from app.domain.repositories import ExportRepository, MigrationRepository


class ListExportsUseCase:
    """Lists every export generated for one migration, newest first
    (07-roadmap.md Phase 9 "CSV exports") — scoped to its owner, same
    ownership check as every other per-migration read."""

    def __init__(
        self,
        *,
        migration_repository: MigrationRepository,
        export_repository: ExportRepository,
    ) -> None:
        self._migrations = migration_repository
        self._exports = export_repository

    def execute(self, *, migration_id: str, user_id: str) -> list[Export]:
        migration = self._migrations.get_by_id_for_user(migration_id, user_id)
        if migration is None:
            raise NotFoundError(
                f"Migration {migration_id} does not exist.", code="MIGRATION_NOT_FOUND"
            )
        return self._exports.list_by_migration_id_for_user(migration.id, user_id)
