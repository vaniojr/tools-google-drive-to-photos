from app.domain.entities import Export
from app.domain.errors import ConflictError, NotFoundError
from app.domain.repositories import ExportRepository


class GetExportForDownloadUseCase:
    """Resolves one export for download, enforcing ownership before the
    API layer ever touches `storage_path` (05-modelo-dados.md SS20: "The
    API must validate export ownership before allowing download.")."""

    def __init__(self, *, export_repository: ExportRepository) -> None:
        self._exports = export_repository

    def execute(self, *, export_id: str, user_id: str) -> Export:
        export = self._exports.get_by_id_for_user(export_id, user_id)
        if export is None:
            raise NotFoundError(f"Export {export_id} does not exist.", code="EXPORT_NOT_FOUND")
        if export.status != "ready":
            raise ConflictError("This export is not ready for download.", code="EXPORT_NOT_READY")
        return export
