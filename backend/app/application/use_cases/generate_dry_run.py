import json

from app.domain.album_naming import plan_album_titles
from app.domain.clock import Clock
from app.domain.entities import Migration
from app.domain.errors import ConflictError, NotFoundError
from app.domain.repositories import (
    AlbumRepository,
    MigrationFolderRepository,
    MigrationItemRepository,
    MigrationRepository,
)


class GenerateDryRunUseCase:
    """Builds and persists the dry run snapshot (05-modelo-dados.md SS27,
    07-roadmap.md Phase 4). Reads only what Phase 3 already persisted —
    no Drive or Google Photos call happens here, and nothing external is
    written (roadmap Rule: "Dry run must not modify Google Drive/Photos").
    """

    def __init__(
        self,
        *,
        migration_repository: MigrationRepository,
        migration_folder_repository: MigrationFolderRepository,
        migration_item_repository: MigrationItemRepository,
        album_repository: AlbumRepository,
        clock: Clock,
    ) -> None:
        self._migrations = migration_repository
        self._migration_folders = migration_folder_repository
        self._migration_items = migration_item_repository
        self._albums = album_repository
        self._clock = clock

    def execute(self, *, migration_id: str, user_id: str) -> Migration:
        migration = self._migrations.get_by_id_for_user(migration_id, user_id)
        if migration is None:
            raise NotFoundError(
                f"Migration {migration_id} does not exist.", code="MIGRATION_NOT_FOUND"
            )
        if migration.status != "ready_for_confirmation":
            raise ConflictError(
                "A dry run can only be generated once inventory has completed.",
                code="MIGRATION_NOT_READY_FOR_DRY_RUN",
            )

        folders = self._migration_folders.list_by_migration_id(migration.id)
        # Rule 5 (08-testes.md SS7): a folder without supported media never
        # gets a planned album.
        folders_with_media = [folder for folder in folders if folder.supported_file_count > 0]
        # DEC-051: seed with the base (pre-suffix) names of every album this
        # user already has, so a new migration's plan never collides with a
        # title a *past* migration already claimed. Seeding with base names
        # (not final, already-suffixed titles) keeps plan_album_titles'
        # count-based suffixing correct — see AlbumRepository.
        # list_source_names_for_user's docstring.
        existing_source_names = self._albums.list_source_names_for_user(migration.user_id)
        all_names = existing_source_names + [folder.source_name for folder in folders_with_media]
        planned_titles = plan_album_titles(all_names)[len(existing_source_names) :]
        title_by_folder_id = dict(
            zip((folder.id for folder in folders_with_media), planned_titles, strict=True)
        )

        warnings: list[str] = []
        folder_snapshots = []
        for folder in folders:
            counts = self._migration_items.count_by_compatibility(folder.id)
            supported_photos = counts.get("supported_photo", 0)
            supported_videos = counts.get("supported_video", 0)
            unsupported_files = folder.total_file_count - supported_photos - supported_videos

            folder_snapshots.append(
                {
                    "drive_folder_id": folder.google_drive_folder_id,
                    "source_name": folder.source_name,
                    "target_album_title": title_by_folder_id.get(folder.id),
                    "supported_photos": supported_photos,
                    "supported_videos": supported_videos,
                    "unsupported_files": unsupported_files,
                    "total_bytes": folder.total_bytes,
                }
            )

            if folder.status == "no_supported_media":
                warnings.append(
                    f'"{folder.source_name}" has no supported media and will not create an album.'
                )
            elif unsupported_files > 0:
                warnings.append(
                    f'"{folder.source_name}" has {unsupported_files} unsupported file'
                    f"{'s' if unsupported_files != 1 else ''} that will stay in Google Drive."
                )

        now = self._clock.now()
        snapshot = {
            "version": (migration.confirmation_version or 0) + 1,
            "generated_at": now.isoformat(),
            "folders": folder_snapshots,
            "warnings": warnings,
            "cleanup_enabled": migration.is_cleanup_enabled,
        }

        migration.record_dry_run(json.dumps(snapshot), now=now)
        self._migrations.update(migration)
        return migration
