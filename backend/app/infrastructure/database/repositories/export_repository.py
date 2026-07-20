from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.entities import Export
from app.domain.errors import NotFoundError
from app.infrastructure.database.models.export import ExportModel


def _to_entity(model: ExportModel) -> Export:
    return Export(
        id=model.id,
        user_id=model.user_id,
        migration_id=model.migration_id,
        export_type=model.export_type,
        status=model.status,
        created_at=model.created_at,
        file_name=model.file_name,
        storage_path=model.storage_path,
        mime_type=model.mime_type,
        size_bytes=model.size_bytes,
        expires_at=model.expires_at,
        last_error_message=model.last_error_message,
        completed_at=model.completed_at,
    )


class SqlAlchemyExportRepository:
    """SQLAlchemy-backed implementation of the ExportRepository protocol."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, export_id: str) -> Export | None:
        model = self._session.get(ExportModel, export_id)
        return _to_entity(model) if model else None

    def get_by_id_for_user(self, export_id: str, user_id: str) -> Export | None:
        model = self._session.execute(
            select(ExportModel).where(ExportModel.id == export_id, ExportModel.user_id == user_id)
        ).scalar_one_or_none()
        return _to_entity(model) if model else None

    def list_by_migration_id_for_user(self, migration_id: str, user_id: str) -> list[Export]:
        models = (
            self._session.execute(
                select(ExportModel)
                .where(ExportModel.migration_id == migration_id, ExportModel.user_id == user_id)
                .order_by(ExportModel.created_at.desc())
            )
            .scalars()
            .all()
        )
        return [_to_entity(model) for model in models]

    def create(self, export: Export) -> None:
        self._session.add(
            ExportModel(
                id=export.id,
                user_id=export.user_id,
                migration_id=export.migration_id,
                export_type=export.export_type,
                status=export.status,
                file_name=export.file_name,
                storage_path=export.storage_path,
                mime_type=export.mime_type,
                size_bytes=export.size_bytes,
                expires_at=export.expires_at,
                last_error_message=export.last_error_message,
                created_at=export.created_at,
                completed_at=export.completed_at,
            )
        )
        # A `generate_export` job created in the same transaction carries
        # this id in its payload; autoflush is disabled (SS11.3), so a
        # same-transaction lookup right after would otherwise miss it.
        self._session.flush()

    def update(self, export: Export) -> None:
        model = self._session.get(ExportModel, export.id)
        if model is None:
            raise NotFoundError(f"Export {export.id} does not exist.", code="EXPORT_NOT_FOUND")
        model.status = export.status
        model.file_name = export.file_name
        model.storage_path = export.storage_path
        model.mime_type = export.mime_type
        model.size_bytes = export.size_bytes
        model.expires_at = export.expires_at
        model.last_error_message = export.last_error_message
        model.completed_at = export.completed_at
