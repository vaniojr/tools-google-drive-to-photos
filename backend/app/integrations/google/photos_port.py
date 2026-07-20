from typing import Protocol

from app.integrations.google.photos_models import (
    PhotosAlbum,
    PhotosAlbumPage,
    PhotosMediaItem,
    ResumableUploadSession,
)


class GooglePhotosPort(Protocol):
    """Photos operations needed through Phase 6 (09-google-api.md SS68.2)."""

    async def create_album(self, *, access_token: str, title: str) -> PhotosAlbum: ...

    async def list_app_created_albums(
        self, *, access_token: str, page_token: str | None = None
    ) -> PhotosAlbumPage:
        """Lists albums created by this application (09-google-api.md
        SS56). Used for the managed album listing endpoint and to reconcile
        an ambiguous album-creation timeout (SS72)."""
        ...

    async def upload_bytes(self, *, access_token: str, mime_type: str, content: bytes) -> str:
        """Raw upload for files under the resumable threshold
        (09-google-api.md SS43). Returns the temporary upload token."""
        ...

    async def start_resumable_upload(
        self, *, access_token: str, mime_type: str, total_bytes: int
    ) -> ResumableUploadSession:
        """Starts a resumable upload session for files at/over the
        resumable threshold (09-google-api.md SS45.1 step 1)."""
        ...

    async def upload_resumable_chunk(
        self,
        *,
        access_token: str,
        upload_url: str,
        chunk: bytes,
        offset: int,
        is_final: bool,
    ) -> str | None:
        """Uploads one chunk of a resumable session (SS45.1 step 2).
        Returns the upload token when `is_final` is True (Google's
        response body on the finalizing request), otherwise None."""
        ...

    async def create_media_item(
        self, *, access_token: str, album_id: str, upload_token: str, file_name: str
    ) -> PhotosMediaItem:
        """Converts an upload token into a media item inside the given
        album (09-google-api.md SS46/SS49). Must be serialized per user by
        the caller (SS75) — this method itself does not serialize."""
        ...
