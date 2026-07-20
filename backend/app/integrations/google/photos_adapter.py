import logging
from typing import Any

import httpx

from app.domain.errors import (
    AuthenticationError,
    PermanentProviderError,
    RateLimitError,
    TemporaryProviderError,
)
from app.integrations.google.photos_models import (
    PhotosAlbum,
    PhotosAlbumPage,
    PhotosMediaItem,
    ResumableUploadSession,
)

logger = logging.getLogger(__name__)

ALBUMS_ENDPOINT = "https://photoslibrary.googleapis.com/v1/albums"
UPLOADS_ENDPOINT = "https://photoslibrary.googleapis.com/v1/uploads"
MEDIA_ITEMS_BATCH_CREATE_ENDPOINT = "https://photoslibrary.googleapis.com/v1/mediaItems:batchCreate"
DEFAULT_PAGE_SIZE = 50

# 05-modelo-dados.md SS28 defines one documented code per Photos operation
# family; `list_app_created_albums` has none of its own since it only ever
# occurs within the album-creation flow (reconciliation), so it shares
# create_album's code.
_ERROR_CODE_BY_OPERATION = {
    "create_album": "PHOTOS_ALBUM_CREATE_FAILED",
    "list_app_created_albums": "PHOTOS_ALBUM_CREATE_FAILED",
    "upload_bytes": "PHOTOS_UPLOAD_FAILED",
    "start_resumable_upload": "PHOTOS_UPLOAD_FAILED",
    "upload_resumable_chunk": "PHOTOS_UPLOAD_FAILED",
    "create_media_item": "PHOTOS_MEDIA_ITEM_CREATE_FAILED",
}


class GooglePhotosAdapter:
    """Real Google Photos Library API v1 adapter for album creation
    (09-google-api.md SS38) and app-created album listing (SS56). Upload and
    media item operations are added when Phase 6 needs them.
    """

    def __init__(self, *, http_client: httpx.AsyncClient) -> None:
        self._http = http_client

    async def create_album(self, *, access_token: str, title: str) -> PhotosAlbum:
        response = await self._http.post(
            ALBUMS_ENDPOINT,
            headers={"Authorization": f"Bearer {access_token}"},
            json={"album": {"title": title}},
        )
        logger.info(
            "google_photos_request",
            extra={"operation": "create_album", "status": response.status_code},
        )
        self._raise_for_status(response, operation="create_album")
        body: dict[str, Any] = response.json()
        return PhotosAlbum(id=body["id"], title=body["title"])

    async def list_app_created_albums(
        self, *, access_token: str, page_token: str | None = None
    ) -> PhotosAlbumPage:
        params: dict[str, str | int] = {"pageSize": DEFAULT_PAGE_SIZE}
        if page_token:
            params["pageToken"] = page_token

        response = await self._http.get(
            ALBUMS_ENDPOINT,
            headers={"Authorization": f"Bearer {access_token}"},
            params=params,
        )
        logger.info(
            "google_photos_request",
            extra={"operation": "list_app_created_albums", "status": response.status_code},
        )
        self._raise_for_status(response, operation="list_app_created_albums")
        body: dict[str, Any] = response.json()
        albums = [
            PhotosAlbum(id=item["id"], title=item.get("title", ""))
            for item in body.get("albums", [])
        ]
        return PhotosAlbumPage(albums=albums, next_page_token=body.get("nextPageToken"))

    async def upload_bytes(self, *, access_token: str, mime_type: str, content: bytes) -> str:
        response = await self._http.post(
            UPLOADS_ENDPOINT,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/octet-stream",
                "X-Goog-Upload-Content-Type": mime_type,
                "X-Goog-Upload-Protocol": "raw",
            },
            content=content,
        )
        logger.info(
            "google_photos_request",
            extra={"operation": "upload_bytes", "status": response.status_code},
        )
        self._raise_for_status(response, operation="upload_bytes")
        return response.text

    async def start_resumable_upload(
        self, *, access_token: str, mime_type: str, total_bytes: int
    ) -> ResumableUploadSession:
        response = await self._http.post(
            UPLOADS_ENDPOINT,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Length": "0",
                "X-Goog-Upload-Command": "start",
                "X-Goog-Upload-Content-Type": mime_type,
                "X-Goog-Upload-Protocol": "resumable",
                "X-Goog-Upload-Raw-Size": str(total_bytes),
            },
        )
        logger.info(
            "google_photos_request",
            extra={"operation": "start_resumable_upload", "status": response.status_code},
        )
        self._raise_for_status(response, operation="start_resumable_upload")
        upload_url = response.headers.get("X-Goog-Upload-URL")
        if not upload_url:
            raise TemporaryProviderError(
                "Google Photos did not return an upload URL for the resumable session.",
                code="PHOTOS_UPLOAD_FAILED",
            )
        granularity = int(response.headers.get("X-Goog-Upload-Chunk-Granularity", "0"))
        return ResumableUploadSession(upload_url=upload_url, chunk_granularity=granularity)

    async def upload_resumable_chunk(
        self,
        *,
        access_token: str,
        upload_url: str,
        chunk: bytes,
        offset: int,
        is_final: bool,
    ) -> str | None:
        command = "upload, finalize" if is_final else "upload"
        response = await self._http.post(
            upload_url,
            headers={
                "Authorization": f"Bearer {access_token}",
                "X-Goog-Upload-Command": command,
                "X-Goog-Upload-Offset": str(offset),
            },
            content=chunk,
        )
        logger.info(
            "google_photos_request",
            extra={"operation": "upload_resumable_chunk", "status": response.status_code},
        )
        self._raise_for_status(response, operation="upload_resumable_chunk")
        return response.text if is_final else None

    async def create_media_item(
        self, *, access_token: str, album_id: str, upload_token: str, file_name: str
    ) -> PhotosMediaItem:
        response = await self._http.post(
            MEDIA_ITEMS_BATCH_CREATE_ENDPOINT,
            headers={"Authorization": f"Bearer {access_token}"},
            json={
                "albumId": album_id,
                "newMediaItems": [
                    {
                        "simpleMediaItem": {"fileName": file_name, "uploadToken": upload_token},
                    }
                ],
            },
        )
        logger.info(
            "google_photos_request",
            extra={"operation": "create_media_item", "status": response.status_code},
        )
        self._raise_for_status(response, operation="create_media_item")
        body: dict[str, Any] = response.json()
        results = body.get("newMediaItemResults", [])
        # HTTP success for the whole batch does not guarantee this item
        # succeeded (09-google-api.md SS46) — each result must be inspected.
        if not results or "mediaItem" not in results[0]:
            raise PermanentProviderError(
                "Google Photos did not create a media item for this upload.",
                code="PHOTOS_MEDIA_ITEM_CREATE_FAILED",
            )
        media_item = results[0]["mediaItem"]
        return PhotosMediaItem(id=media_item["id"], product_url=media_item.get("productUrl"))

    def _raise_for_status(self, response: httpx.Response, *, operation: str) -> None:
        if response.status_code == 200:
            return
        if response.status_code == 401:
            raise AuthenticationError(
                "Google rejected the Photos request; the access token may be invalid.",
                code="AUTH_REAUTHENTICATION_REQUIRED",
            )
        if response.status_code == 429:
            raise RateLimitError(
                "Google Photos rate-limited this request.", code="GOOGLE_RATE_LIMITED"
            )
        error_code = _ERROR_CODE_BY_OPERATION.get(operation, "PHOTOS_ALBUM_CREATE_FAILED")
        raise TemporaryProviderError(
            f"Google Photos returned an unexpected error during {operation}: "
            f"{response.status_code}",
            code=error_code,
        )
