import itertools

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


class FakeGooglePhotosAdapter:
    """In-memory GooglePhotosPort implementation for tests (08-testes.md
    SS14), mirroring `FakeGoogleDriveAdapter`'s shape: tests seed/inspect
    state directly and drive the real use cases through configurable
    failure injection instead of a live Google Photos account.
    """

    def __init__(self) -> None:
        self._albums: dict[str, PhotosAlbum] = {}
        self._id_counter = itertools.count(1)
        self.simulate_reauthentication_required = False
        self.simulate_rate_limit = False
        # Titles for which the *next* create_album call raises
        # TemporaryProviderError even though an album with that title is
        # already recorded as if Google had created it — simulates a
        # request that succeeded remotely but whose response was lost
        # locally (09-google-api.md SS72), the scenario reconciliation
        # exists to recover from.
        self._timeout_titles: set[str] = set()
        self.last_access_token: str | None = None
        self.simulate_upload_failure = False
        self.simulate_media_item_create_failure = False
        # Distinct from `simulate_media_item_create_failure`: this raises
        # TemporaryProviderError (ambiguous — Google may have created the
        # item despite the local failure, 09-google-api.md SS71) instead of
        # PermanentProviderError (a certain, safely-retryable failure).
        self.simulate_media_item_create_ambiguous_failure = False
        # upload token -> uploaded bytes, so create_media_item can validate
        # a real upload happened first, mirroring Google's own token model.
        self._uploaded_content: dict[str, bytes] = {}
        self._resumable_buffers: dict[str, bytearray] = {}
        self.last_resumable_offset: int | None = None
        # Recorded for test assertions (e.g. per-user serialization SS75).
        self.created_media_items: list[dict[str, str]] = []

    def seed_existing_album(self, *, id: str, title: str) -> PhotosAlbum:  # noqa: A002
        album = PhotosAlbum(id=id, title=title)
        self._albums[id] = album
        return album

    def simulate_timeout_after_creating(self, title: str) -> None:
        self._timeout_titles.add(title)

    async def create_album(self, *, access_token: str, title: str) -> PhotosAlbum:
        self.last_access_token = access_token
        self._maybe_raise()
        if title in self._timeout_titles:
            self._timeout_titles.discard(title)
            album = PhotosAlbum(id=f"fake-album-{next(self._id_counter)}", title=title)
            self._albums[album.id] = album
            raise TemporaryProviderError(
                "Simulated timeout after Google Photos may have created the album.",
                code="PHOTOS_ALBUM_CREATE_FAILED",
            )
        album = PhotosAlbum(id=f"fake-album-{next(self._id_counter)}", title=title)
        self._albums[album.id] = album
        return album

    async def list_app_created_albums(
        self, *, access_token: str, page_token: str | None = None
    ) -> PhotosAlbumPage:
        self.last_access_token = access_token
        self._maybe_raise()
        return PhotosAlbumPage(albums=list(self._albums.values()), next_page_token=None)

    async def upload_bytes(self, *, access_token: str, mime_type: str, content: bytes) -> str:
        self.last_access_token = access_token
        self._maybe_raise()
        self._maybe_raise_upload_failure()
        token = f"fake-upload-token-{next(self._id_counter)}"
        self._uploaded_content[token] = content
        return token

    async def start_resumable_upload(
        self, *, access_token: str, mime_type: str, total_bytes: int
    ) -> ResumableUploadSession:
        self.last_access_token = access_token
        self._maybe_raise()
        self._maybe_raise_upload_failure()
        upload_url = f"fake-resumable-session-{next(self._id_counter)}"
        self._resumable_buffers[upload_url] = bytearray()
        return ResumableUploadSession(upload_url=upload_url, chunk_granularity=256 * 1024)

    async def upload_resumable_chunk(
        self,
        *,
        access_token: str,
        upload_url: str,
        chunk: bytes,
        offset: int,
        is_final: bool,
    ) -> str | None:
        self.last_access_token = access_token
        self._maybe_raise()
        self._maybe_raise_upload_failure()
        self.last_resumable_offset = offset
        self._resumable_buffers[upload_url].extend(chunk)
        if not is_final:
            return None
        token = f"fake-upload-token-{next(self._id_counter)}"
        self._uploaded_content[token] = bytes(self._resumable_buffers.pop(upload_url))
        return token

    async def create_media_item(
        self, *, access_token: str, album_id: str, upload_token: str, file_name: str
    ) -> PhotosMediaItem:
        self.last_access_token = access_token
        self._maybe_raise()
        if self.simulate_media_item_create_ambiguous_failure:
            raise TemporaryProviderError(
                "Simulated ambiguous media item creation failure.",
                code="PHOTOS_MEDIA_ITEM_CREATE_FAILED",
            )
        if self.simulate_media_item_create_failure:
            raise PermanentProviderError(
                "Simulated media item creation failure.",
                code="PHOTOS_MEDIA_ITEM_CREATE_FAILED",
            )
        if upload_token not in self._uploaded_content:
            raise PermanentProviderError(
                "Unknown upload token.", code="PHOTOS_MEDIA_ITEM_CREATE_FAILED"
            )
        if album_id not in self._albums:
            # Mirrors Google rejecting an unrecognized albumId with a real
            # 400 Bad Request — catches a caller passing our internal
            # `app_albums.id` instead of `AppAlbum.google_photos_album_id`
            # (exactly the bug this check exists to prevent regressing).
            raise PermanentProviderError(
                "Unknown album id.", code="PHOTOS_MEDIA_ITEM_CREATE_FAILED"
            )
        media_item_id = f"fake-media-item-{next(self._id_counter)}"
        self.created_media_items.append(
            {"album_id": album_id, "upload_token": upload_token, "file_name": file_name}
        )
        return PhotosMediaItem(
            id=media_item_id, product_url=f"https://photos.google.com/fake/{media_item_id}"
        )

    def _maybe_raise_upload_failure(self) -> None:
        if self.simulate_upload_failure:
            raise TemporaryProviderError(
                "Simulated Google Photos upload failure.", code="PHOTOS_UPLOAD_FAILED"
            )

    def _maybe_raise(self) -> None:
        if self.simulate_reauthentication_required:
            raise AuthenticationError(
                "Google rejected the Photos request; the access token may be invalid.",
                code="AUTH_REAUTHENTICATION_REQUIRED",
            )
        if self.simulate_rate_limit:
            raise RateLimitError(
                "Google Photos rate-limited this request.", code="GOOGLE_RATE_LIMITED"
            )
