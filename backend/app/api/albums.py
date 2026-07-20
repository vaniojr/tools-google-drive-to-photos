import logging

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.api.dependencies import get_current_user, get_list_albums_use_case
from app.application.use_cases.list_albums import ListAlbumsUseCase
from app.domain.entities import AppAlbum, User

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/albums", tags=["albums"])


class AlbumResponse(BaseModel):
    id: str
    googlePhotosAlbumId: str
    title: str
    sourceDriveFolderName: str | None
    mediaItemCount: int
    status: str


def _to_response(album: AppAlbum) -> AlbumResponse:
    return AlbumResponse(
        id=album.id,
        googlePhotosAlbumId=album.google_photos_album_id,
        title=album.title,
        sourceDriveFolderName=album.source_drive_folder_name,
        mediaItemCount=album.media_item_count,
        status=album.status,
    )


@router.get("")
def list_albums(
    user: User = Depends(get_current_user),
    use_case: ListAlbumsUseCase = Depends(get_list_albums_use_case),
) -> list[AlbumResponse]:
    """Lists only albums this application created for the current user
    (09-google-api.md SS56) — never the user's whole Google Photos library."""
    albums = use_case.execute(user_id=user.id)
    return [_to_response(album) for album in albums]
