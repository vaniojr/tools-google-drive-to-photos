from collections.abc import AsyncIterator
from typing import Protocol

from app.integrations.google.drive_models import DriveFileMetadata, DriveFilePage, DriveFolderPage


class GoogleDrivePort(Protocol):
    """Drive operations needed through Phase 7 (09-google-api.md SS68.1).
    Folder browsing (Phase 2), direct-child file listing for inventory
    (Phase 3), file download (Phase 6) and moving a source to Trash plus
    its reconciliation lookup (Phase 7) live here."""

    async def list_folders(
        self, *, access_token: str, parent_id: str, page_token: str | None = None
    ) -> DriveFolderPage: ...

    async def search_folders(
        self, *, access_token: str, query: str, page_token: str | None = None
    ) -> DriveFolderPage: ...

    async def list_files(
        self, *, access_token: str, parent_id: str, page_token: str | None = None
    ) -> DriveFilePage:
        """Lists direct-child files (not folders) for inventory
        (09-google-api.md SS24). Never recurses into subfolders."""
        ...

    def download_file(self, *, access_token: str, file_id: str) -> AsyncIterator[bytes]:
        """Streams a blob file's content (09-google-api.md SS31). A plain
        (non-`async`) method returning an async generator — calling it
        opens the stream lazily, only actually issuing the HTTP request
        once the caller starts iterating, so a caller that never iterates
        never leaks a connection."""
        ...

    async def trash_file(self, *, access_token: str, file_id: str) -> None:
        """Moves a source file to Drive Trash (09-google-api.md SS34) —
        never a permanent delete. May raise on a definitive rejection
        (`AuthorizationError`/`NotFoundError`) or an ambiguous failure
        (`TemporaryProviderError`) that the caller must reconcile via
        `get_file_metadata` before retrying (SS36)."""
        ...

    async def get_file_metadata(self, *, access_token: str, file_id: str) -> DriveFileMetadata:
        """Used only to reconcile an ambiguous `trash_file` result
        (09-google-api.md SS36) — checks whether the file is already
        trashed rather than blindly retrying a destructive call."""
        ...
