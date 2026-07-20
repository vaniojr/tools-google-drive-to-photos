from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.entities import AppAlbum
from app.domain.errors import NotFoundError
from app.infrastructure.database.models.app_album import AppAlbumModel


def _to_entity(model: AppAlbumModel) -> AppAlbum:
    return AppAlbum(
        id=model.id,
        user_id=model.user_id,
        google_photos_album_id=model.google_photos_album_id,
        title=model.title,
        source_drive_folder_id=model.source_drive_folder_id,
        source_drive_folder_name=model.source_drive_folder_name,
        media_item_count=model.media_item_count,
        cover_photo_url=model.cover_photo_url,
        status=model.status,
        last_synced_at=model.last_synced_at,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


class SqlAlchemyAlbumRepository:
    """SQLAlchemy-backed implementation of the AlbumRepository protocol."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, album_id: str) -> AppAlbum | None:
        model = self._session.get(AppAlbumModel, album_id)
        return _to_entity(model) if model else None

    def get_by_google_photos_album_id(
        self, user_id: str, google_photos_album_id: str
    ) -> AppAlbum | None:
        model = self._session.execute(
            select(AppAlbumModel).where(
                AppAlbumModel.user_id == user_id,
                AppAlbumModel.google_photos_album_id == google_photos_album_id,
            )
        ).scalar_one_or_none()
        return _to_entity(model) if model else None

    def list_by_user_id(self, user_id: str) -> list[AppAlbum]:
        models = (
            self._session.execute(
                select(AppAlbumModel)
                .where(AppAlbumModel.user_id == user_id)
                .order_by(AppAlbumModel.created_at.desc())
            )
            .scalars()
            .all()
        )
        return [_to_entity(model) for model in models]

    def list_source_names_for_user(self, user_id: str) -> list[str]:
        rows = self._session.execute(
            select(AppAlbumModel.source_drive_folder_name).where(
                AppAlbumModel.user_id == user_id,
                AppAlbumModel.source_drive_folder_name.is_not(None),
            )
        ).all()
        return [row[0] for row in rows]

    def create(self, album: AppAlbum) -> None:
        self._session.add(
            AppAlbumModel(
                id=album.id,
                user_id=album.user_id,
                google_photos_album_id=album.google_photos_album_id,
                title=album.title,
                source_drive_folder_id=album.source_drive_folder_id,
                source_drive_folder_name=album.source_drive_folder_name,
                media_item_count=album.media_item_count,
                cover_photo_url=album.cover_photo_url,
                status=album.status,
                last_synced_at=album.last_synced_at,
                created_at=album.created_at,
                updated_at=album.updated_at,
            )
        )
        # migration_folders.target_album_id may reference this row within
        # the same transaction; autoflush is disabled (SS11.3), so flush now.
        self._session.flush()

    def update(self, album: AppAlbum) -> None:
        model = self._session.get(AppAlbumModel, album.id)
        if model is None:
            raise NotFoundError(f"Album {album.id} does not exist.", code="NOT_FOUND")
        model.title = album.title
        model.media_item_count = album.media_item_count
        model.cover_photo_url = album.cover_photo_url
        model.status = album.status
        model.last_synced_at = album.last_synced_at
        model.updated_at = album.updated_at
