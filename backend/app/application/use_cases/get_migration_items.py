from app.domain.entities import MigrationItem
from app.domain.errors import NotFoundError
from app.domain.repositories import (
    MigrationFolderRepository,
    MigrationItemRepository,
    MigrationRepository,
)


class GetMigrationItemsUseCase:
    """Returns one page of a folder's items for the per-file progress view
    (07-roadmap.md Phase 6). A separate, lazy-loaded endpoint rather than
    inlining items on the main migration response — a folder can hold
    thousands of files (08-testes.md SS34 performance scenarios), and the
    migration polling payload must not grow with it."""

    def __init__(
        self,
        *,
        migration_repository: MigrationRepository,
        migration_folder_repository: MigrationFolderRepository,
        migration_item_repository: MigrationItemRepository,
    ) -> None:
        self._migrations = migration_repository
        self._migration_folders = migration_folder_repository
        self._migration_items = migration_item_repository

    def execute(
        self, *, migration_id: str, folder_id: str, user_id: str, limit: int, offset: int
    ) -> list[MigrationItem]:
        migration = self._migrations.get_by_id_for_user(migration_id, user_id)
        if migration is None:
            raise NotFoundError(
                f"Migration {migration_id} does not exist.", code="MIGRATION_NOT_FOUND"
            )
        folder = self._migration_folders.get_by_id(folder_id)
        if folder is None or folder.migration_id != migration.id:
            raise NotFoundError(
                f"Migration folder {folder_id} does not exist.", code="MIGRATION_FOLDER_NOT_FOUND"
            )
        return self._migration_items.list_by_folder_id_page(folder_id, limit=limit, offset=offset)
