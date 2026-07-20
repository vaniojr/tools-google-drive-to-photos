import os
from pathlib import Path

from app.domain.errors import InfrastructureError

TEMP_FILE_SUFFIX = ".tmp"


class TemporaryStorageManager:
    """Manages per-item temporary files during download/upload
    (09-google-api.md SS76, 08-testes.md SS19).

    Internal filenames are always `{migration_id}/{item_id}.tmp` — `id`
    values are internally generated UUIDs, never the Drive-reported
    filename, so a malicious or unexpected original filename (e.g.
    `../../app.db`) never reaches the filesystem path at all.
    """

    def __init__(self, *, base_dir: str, max_bytes: int) -> None:
        self._base_dir = Path(base_dir)
        self._max_bytes = max_bytes

    def path_for(self, *, migration_id: str, item_id: str) -> Path:
        directory = self._base_dir / "migrations" / migration_id
        directory.mkdir(parents=True, exist_ok=True)
        return directory / f"{item_id}{TEMP_FILE_SUFFIX}"

    def delete(self, path: Path) -> None:
        """Best-effort cleanup — a file that never got created (e.g. the
        download failed before writing anything) is not an error."""
        path.unlink(missing_ok=True)

    def check_capacity(self, *, additional_bytes: int) -> None:
        """Raises before starting a download that would push the temp
        directory's own usage over `MAX_TEMP_STORAGE_GB`. This tracks the
        application's own temp footprint, not overall disk free space —
        an unrelated full disk still surfaces naturally as an OSError when
        writing."""
        current = self._current_usage_bytes()
        if current + additional_bytes > self._max_bytes:
            raise InfrastructureError(
                "Temporary storage limit reached; try again once other "
                "migrations finish processing.",
                code="TEMP_STORAGE_FULL",
            )

    def _current_usage_bytes(self) -> int:
        if not self._base_dir.exists():
            return 0
        total = 0
        for dirpath, _dirnames, filenames in os.walk(self._base_dir):
            for filename in filenames:
                try:
                    total += (Path(dirpath) / filename).stat().st_size
                except OSError:
                    continue  # file removed concurrently — not this check's problem
        return total
