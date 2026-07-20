from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class DriveFolder:
    id: str
    name: str
    parents: list[str]


@dataclass(frozen=True)
class DriveFolderPage:
    folders: list[DriveFolder]
    next_page_token: str | None


@dataclass(frozen=True)
class DriveFile:
    """A direct-child file discovered during inventory (09-google-api.md
    SS24/SS25). Only the fields classification and inventory actually need
    are kept — not every field Drive's resource offers."""

    id: str
    name: str
    mime_type: str | None
    size_bytes: int | None
    md5_checksum: str | None
    modified_time: datetime | None
    version: str | None
    can_download: bool
    thumbnail_url: str | None


@dataclass(frozen=True)
class DriveFilePage:
    files: list[DriveFile]
    next_page_token: str | None


@dataclass(frozen=True)
class DriveFileMetadata:
    """Minimal result of `get_file_metadata` (09-google-api.md SS36) — used
    only to reconcile an ambiguous `trash_file` result, so it carries just
    enough to answer "is this file already trashed?", not the full Drive
    file resource."""

    id: str
    trashed: bool
