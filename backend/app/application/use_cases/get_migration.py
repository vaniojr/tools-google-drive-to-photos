from dataclasses import dataclass

from app.domain.entities import Migration, MigrationFolder
from app.domain.errors import NotFoundError
from app.domain.repositories import MigrationFolderRepository, MigrationRepository


@dataclass(frozen=True)
class MigrationWithFolders:
    migration: Migration
    folders: list[MigrationFolder]


class GetMigrationUseCase:
    """Returns a migration and its folders for the inventory progress/
    results view (07-roadmap.md Phase 3 Frontend Deliverables), scoped to
    its owner so one user can never poll another user's migration."""

    def __init__(
        self,
        *,
        migration_repository: MigrationRepository,
        migration_folder_repository: MigrationFolderRepository,
    ) -> None:
        self._migrations = migration_repository
        self._folders = migration_folder_repository

    def execute(self, *, migration_id: str, user_id: str) -> MigrationWithFolders:
        migration = self._migrations.get_by_id_for_user(migration_id, user_id)
        if migration is None:
            raise NotFoundError(
                f"Migration {migration_id} does not exist.", code="MIGRATION_NOT_FOUND"
            )
        folders = self._folders.list_by_migration_id(migration.id)
        return MigrationWithFolders(migration=migration, folders=folders)
