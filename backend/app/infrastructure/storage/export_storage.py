from pathlib import Path


class ExportStorageManager:
    """Manages generated CSV export files on disk (07-roadmap.md Phase 9
    "CSV exports"). Internal filenames are always `{export_id}.csv` —
    `id` is an internally generated UUID, never derived from migration or
    user content, mirroring `TemporaryStorageManager`'s "never let
    external content reach a filesystem path" rule."""

    def __init__(self, *, base_dir: str) -> None:
        self._base_dir = Path(base_dir)

    def path_for(self, export_id: str) -> Path:
        self._base_dir.mkdir(parents=True, exist_ok=True)
        return self._base_dir / f"{export_id}.csv"

    def delete(self, path: Path) -> None:
        """Best-effort cleanup — an export whose file was already removed
        (e.g. expired twice) is not an error."""
        path.unlink(missing_ok=True)
