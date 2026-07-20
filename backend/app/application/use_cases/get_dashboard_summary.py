from dataclasses import dataclass

from app.domain.repositories import AlbumRepository, MigrationRepository


@dataclass(frozen=True)
class DashboardSummary:
    total_migrations: int
    active_migrations: int
    total_albums: int
    completed_file_count: int
    processed_bytes: int
    failed_items_count: int


class GetDashboardSummaryUseCase:
    """Aggregates the metrics the dashboard shows for one user
    (07-roadmap.md Phase 9 "Dashboard") — total/active migrations, album
    count, files and bytes migrated, and items still needing attention.
    Every number comes from an existing roll-up column or an already
    unpaginated per-user list (`AlbumRepository.list_by_user_id`, the same
    one the "Your Google Photos albums" panel already fetches in full),
    never a fresh per-migration scan."""

    def __init__(
        self, *, migration_repository: MigrationRepository, album_repository: AlbumRepository
    ) -> None:
        self._migrations = migration_repository
        self._albums = album_repository

    def execute(self, *, user_id: str) -> DashboardSummary:
        totals = self._migrations.get_dashboard_totals_for_user(user_id)
        albums = self._albums.list_by_user_id(user_id)
        return DashboardSummary(
            total_migrations=totals.total_migrations,
            active_migrations=totals.active_migrations,
            total_albums=len(albums),
            completed_file_count=totals.completed_file_count,
            processed_bytes=totals.processed_bytes,
            failed_items_count=totals.failed_items_count,
        )
