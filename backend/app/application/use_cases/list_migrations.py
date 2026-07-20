from dataclasses import dataclass

from app.domain.entities import Migration
from app.domain.repositories import MigrationRepository


@dataclass(frozen=True)
class MigrationsPage:
    migrations: list[Migration]
    total_count: int


class ListMigrationsUseCase:
    """Lists a user's past and current migrations, newest first
    (07-roadmap.md Phase 9 "Migration history" / FR-017). Scoped to the
    caller's own `user_id` — never takes one as an argument to look up,
    only ever the authenticated caller's."""

    def __init__(self, *, migration_repository: MigrationRepository) -> None:
        self._migrations = migration_repository

    def execute(self, *, user_id: str, limit: int, offset: int) -> MigrationsPage:
        migrations, total_count = self._migrations.list_by_user_id(
            user_id, limit=limit, offset=offset
        )
        return MigrationsPage(migrations=migrations, total_count=total_count)
