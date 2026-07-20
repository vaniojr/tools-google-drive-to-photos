from pathlib import Path

from app.domain.clock import Clock
from app.domain.errors import NotFoundError
from app.domain.repositories import ExportRepository
from app.infrastructure.storage.export_storage import ExportStorageManager


class ExpireExportUseCase:
    """Deletes one export's generated CSV file and marks the row
    `expired` (07-roadmap.md Phase 9 "CSV exports", 05-modelo-dados.md
    SS33 "Generated CSV files: configurable expiration"). Always
    triggered by the `expire_export` job the export itself queued when
    it became `ready` (self-scheduling, DEC-071) — never a sweep over
    every export, so there is no separate scheduler component.

    Idempotent: an export that is no longer `ready` (already expired, or
    never reached `ready` in the first place) is left untouched — this
    can happen if the job is ever retried after a lease loss.
    """

    def __init__(
        self,
        *,
        export_repository: ExportRepository,
        export_storage: ExportStorageManager,
        clock: Clock,
    ) -> None:
        self._exports = export_repository
        self._storage = export_storage
        self._clock = clock

    def execute(self, *, export_id: str) -> None:
        export = self._exports.get_by_id(export_id)
        if export is None:
            raise NotFoundError(f"Export {export_id} does not exist.", code="EXPORT_NOT_FOUND")
        if export.status != "ready":
            return

        if export.storage_path is not None:
            self._storage.delete(Path(export.storage_path))

        export.mark_expired(self._clock.now())
        self._exports.update(export)
