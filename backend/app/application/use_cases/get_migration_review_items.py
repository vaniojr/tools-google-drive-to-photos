from dataclasses import dataclass

from app.domain.entities import MigrationItem
from app.domain.errors import NotFoundError, ValidationError
from app.domain.repositories import MigrationItemRepository, MigrationRepository

# 07-roadmap.md Phase 9 "Error panel": anything that needs the user's
# attention, whether or not it happens to still be automatically retryable.
ERROR_ITEM_STATUSES = frozenset({"failed", "manual_action_required", "uploaded_cleanup_failed"})
# 07-roadmap.md Phase 9 "Unsupported file panel".
UNSUPPORTED_ITEM_STATUSES = frozenset({"unsupported"})

_STATUS_SETS_BY_KIND = {
    "errors": ERROR_ITEM_STATUSES,
    "unsupported": UNSUPPORTED_ITEM_STATUSES,
}


@dataclass(frozen=True)
class MigrationReviewItem:
    item: MigrationItem
    migration_folder_id: str
    folder_source_name: str


@dataclass(frozen=True)
class MigrationReviewItemsPage:
    items: list[MigrationReviewItem]
    total_count: int


class GetMigrationReviewItemsUseCase:
    """Lists items across *every* folder of one migration that need the
    user's attention — either because something went wrong (`"errors"`)
    or because the file was never eligible for upload in the first place
    (`"unsupported"`) — 07-roadmap.md Phase 9. Unlike the per-folder items
    endpoint (Phase 6), the user should never have to expand every folder
    one at a time to find what needs review.
    """

    def __init__(
        self,
        *,
        migration_repository: MigrationRepository,
        migration_item_repository: MigrationItemRepository,
    ) -> None:
        self._migrations = migration_repository
        self._migration_items = migration_item_repository

    def execute(
        self, *, migration_id: str, user_id: str, kind: str, limit: int, offset: int
    ) -> MigrationReviewItemsPage:
        migration = self._migrations.get_by_id_for_user(migration_id, user_id)
        if migration is None:
            raise NotFoundError(
                f"Migration {migration_id} does not exist.", code="MIGRATION_NOT_FOUND"
            )
        statuses = _STATUS_SETS_BY_KIND.get(kind)
        if statuses is None:
            raise ValidationError(
                f"Unknown review item kind: {kind!r}.", code="INVALID_REVIEW_ITEM_KIND"
            )

        rows, total_count = self._migration_items.list_by_migration_id_and_statuses(
            migration.id, statuses=statuses, limit=limit, offset=offset
        )
        return MigrationReviewItemsPage(
            items=[
                MigrationReviewItem(
                    item=item, migration_folder_id=folder_id, folder_source_name=folder_name
                )
                for item, folder_id, folder_name in rows
            ],
            total_count=total_count,
        )
