from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.entities import MigrationFolder
from app.domain.errors import NotFoundError
from app.infrastructure.database.models.migration_folder import MigrationFolderModel


def _to_entity(model: MigrationFolderModel) -> MigrationFolder:
    return MigrationFolder(
        id=model.id,
        migration_id=model.migration_id,
        google_drive_folder_id=model.google_drive_folder_id,
        source_name=model.source_name,
        source_path=model.source_path,
        target_album_id=model.target_album_id,
        target_album_title=model.target_album_title,
        status=model.status,
        total_file_count=model.total_file_count,
        supported_file_count=model.supported_file_count,
        unsupported_file_count=model.unsupported_file_count,
        completed_file_count=model.completed_file_count,
        failed_file_count=model.failed_file_count,
        total_bytes=model.total_bytes,
        started_at=model.started_at,
        completed_at=model.completed_at,
        trashed_at=model.trashed_at,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


class SqlAlchemyMigrationFolderRepository:
    """SQLAlchemy-backed implementation of the MigrationFolderRepository protocol."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, folder_id: str) -> MigrationFolder | None:
        model = self._session.get(MigrationFolderModel, folder_id)
        return _to_entity(model) if model else None

    def list_by_migration_id(self, migration_id: str) -> list[MigrationFolder]:
        models = (
            self._session.execute(
                select(MigrationFolderModel).where(
                    MigrationFolderModel.migration_id == migration_id
                )
            )
            .scalars()
            .all()
        )
        return [_to_entity(model) for model in models]

    def get_by_migration_and_drive_folder(
        self, migration_id: str, google_drive_folder_id: str
    ) -> MigrationFolder | None:
        model = self._session.execute(
            select(MigrationFolderModel).where(
                MigrationFolderModel.migration_id == migration_id,
                MigrationFolderModel.google_drive_folder_id == google_drive_folder_id,
            )
        ).scalar_one_or_none()
        return _to_entity(model) if model else None

    def create(self, folder: MigrationFolder) -> None:
        self._session.add(
            MigrationFolderModel(
                id=folder.id,
                migration_id=folder.migration_id,
                google_drive_folder_id=folder.google_drive_folder_id,
                source_name=folder.source_name,
                source_path=folder.source_path,
                target_album_id=folder.target_album_id,
                target_album_title=folder.target_album_title,
                status=folder.status,
                total_file_count=folder.total_file_count,
                supported_file_count=folder.supported_file_count,
                unsupported_file_count=folder.unsupported_file_count,
                completed_file_count=folder.completed_file_count,
                failed_file_count=folder.failed_file_count,
                total_bytes=folder.total_bytes,
                started_at=folder.started_at,
                completed_at=folder.completed_at,
                trashed_at=folder.trashed_at,
                created_at=folder.created_at,
                updated_at=folder.updated_at,
            )
        )
        # Dependent migration_items/jobs rows reference this id within the
        # same transaction; autoflush is disabled (SS11.3), so flush now.
        self._session.flush()

    def update(self, folder: MigrationFolder) -> None:
        model = self._session.get(MigrationFolderModel, folder.id)
        if model is None:
            raise NotFoundError(
                f"Migration folder {folder.id} does not exist.", code="MIGRATION_FOLDER_NOT_FOUND"
            )
        model.status = folder.status
        model.total_file_count = folder.total_file_count
        model.supported_file_count = folder.supported_file_count
        model.unsupported_file_count = folder.unsupported_file_count
        model.completed_file_count = folder.completed_file_count
        model.failed_file_count = folder.failed_file_count
        model.total_bytes = folder.total_bytes
        model.target_album_id = folder.target_album_id
        model.target_album_title = folder.target_album_title
        model.started_at = folder.started_at
        model.completed_at = folder.completed_at
        model.trashed_at = folder.trashed_at
        model.updated_at = folder.updated_at
