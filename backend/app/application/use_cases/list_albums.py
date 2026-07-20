from app.domain.entities import AppAlbum
from app.domain.repositories import AlbumRepository


class ListAlbumsUseCase:
    """Returns every album this application created for the current user
    (07-roadmap.md Phase 5 "Managed album listing" — 09-google-api.md SS56:
    the application displays only albums it created, never the user's whole
    Google Photos library)."""

    def __init__(self, *, album_repository: AlbumRepository) -> None:
        self._albums = album_repository

    def execute(self, *, user_id: str) -> list[AppAlbum]:
        return self._albums.list_by_user_id(user_id)
