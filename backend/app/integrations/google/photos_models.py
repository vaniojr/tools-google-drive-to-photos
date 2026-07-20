from dataclasses import dataclass


@dataclass(frozen=True)
class PhotosAlbum:
    """An app-created Google Photos album (09-google-api.md SS38/SS56).
    Only the fields album creation and reconciliation actually need."""

    id: str
    title: str


@dataclass(frozen=True)
class PhotosAlbumPage:
    albums: list[PhotosAlbum]
    next_page_token: str | None


@dataclass(frozen=True)
class ResumableUploadSession:
    """Returned by starting a resumable upload (09-google-api.md SS45.1
    step 1). `chunk_granularity` is the byte alignment Google requires for
    every non-final chunk; 0 means no alignment requirement was returned."""

    upload_url: str
    chunk_granularity: int


@dataclass(frozen=True)
class PhotosMediaItem:
    """A created Google Photos media item (09-google-api.md SS46/SS48)."""

    id: str
    product_url: str | None
