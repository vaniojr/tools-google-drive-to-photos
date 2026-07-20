from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import datetime

from app.domain.errors import (
    AuthenticationError,
    AuthorizationError,
    NotFoundError,
    RateLimitError,
    TemporaryProviderError,
)
from app.integrations.google.drive_models import (
    DriveFile,
    DriveFileMetadata,
    DriveFilePage,
    DriveFolder,
    DriveFolderPage,
)

_DOWNLOAD_CHUNK_SIZE = 64 * 1024


@dataclass
class _StoredFolder:
    folder: DriveFolder
    trashed: bool = False


@dataclass
class _StoredFile:
    file: DriveFile
    parent_id: str
    content: bytes
    trashed: bool = False


class FakeGoogleDriveAdapter:
    """In-memory GoogleDrivePort implementation for tests (08-testes.md SS14).

    Tests seed the fake Drive tree with `add_folder`/`add_file`, then drive
    the real use cases exactly as the real adapter would behave — including
    configurable pagination and failure injection.
    """

    def __init__(self) -> None:
        self._folders: dict[str, _StoredFolder] = {}
        self._files: dict[str, _StoredFile] = {}
        self.page_size = 100
        self.deny_permission = False
        self.simulate_rate_limit = False
        self.simulate_reauthentication_required = False
        # When set, download_file yields this many bytes of the file's
        # content and then raises, simulating a connection drop mid-stream
        # (08-testes.md SS19 "incomplete download cleanup").
        self.simulate_download_interrupted_after_bytes: int | None = None
        # Recorded so tests can confirm each request used the correct
        # user's own access token (no cross-user mixups in the DI chain).
        self.last_access_token: str | None = None
        # Phase 7 cleanup simulation flags (08-testes.md SS21).
        self.simulate_trash_not_found = False
        # Raised by `trash_file` to simulate an ambiguous result (timeout/5xx)
        # that the caller must reconcile via `get_file_metadata`, never a
        # certain rejection (09-google-api.md SS36).
        self.simulate_trash_ambiguous_failure = False

    def add_folder(self, *, id: str, name: str, parent_id: str) -> DriveFolder:  # noqa: A002
        folder = DriveFolder(id=id, name=name, parents=[parent_id])
        self._folders[id] = _StoredFolder(folder=folder)
        return folder

    def add_file(
        self,
        *,
        id: str,  # noqa: A002
        name: str,
        parent_id: str,
        mime_type: str | None = "image/jpeg",
        size_bytes: int | None = 1024,
        md5_checksum: str | None = "d41d8cd98f00b204e9800998ecf8427e",
        modified_time: datetime | None = None,
        version: str | None = "1",
        can_download: bool = True,
        thumbnail_url: str | None = None,
        content: bytes | None = None,
    ) -> DriveFile:
        file = DriveFile(
            id=id,
            name=name,
            mime_type=mime_type,
            size_bytes=size_bytes,
            md5_checksum=md5_checksum,
            modified_time=modified_time,
            version=version,
            can_download=can_download,
            thumbnail_url=thumbnail_url,
        )
        resolved_content = (
            content if content is not None else (b"fake-bytes" * 100)[: size_bytes or 1024]
        )
        self._files[id] = _StoredFile(file=file, parent_id=parent_id, content=resolved_content)
        return file

    def mark_trashed_externally(self, file_id: str) -> None:
        """Simulates a `trash_file` call that reached Google despite the
        caller seeing a failure — used to test the SS36 reconciliation path
        (`simulate_trash_ambiguous_failure` + this = "already trashed").
        Works for both file and folder ids — Drive treats a folder as just
        another file resource for trash purposes (09-google-api.md SS34.1)."""
        if file_id in self._files:
            self._files[file_id].trashed = True
        else:
            self._folders[file_id].trashed = True

    async def download_file(self, *, access_token: str, file_id: str) -> AsyncIterator[bytes]:
        self.last_access_token = access_token
        self._maybe_raise()
        stored = self._files.get(file_id)
        if stored is None:
            raise NotFoundError(
                "The requested Drive file was not found.", code="DRIVE_FILE_NOT_FOUND"
            )
        limit = self.simulate_download_interrupted_after_bytes
        content = stored.content if limit is None else stored.content[:limit]
        for start in range(0, len(content), _DOWNLOAD_CHUNK_SIZE):
            yield content[start : start + _DOWNLOAD_CHUNK_SIZE]
        if limit is not None:
            raise TemporaryProviderError(
                "Simulated connection drop mid-download.", code="DRIVE_DOWNLOAD_FAILED"
            )

    async def trash_file(self, *, access_token: str, file_id: str) -> None:
        # Folders are just another file resource for trash purposes in the
        # real Drive API (09-google-api.md SS34.1), so this looks in both
        # stores — whichever the id actually belongs to.
        self.last_access_token = access_token
        self._maybe_raise()
        if self.simulate_trash_ambiguous_failure:
            raise TemporaryProviderError(
                "Simulated ambiguous Drive Trash result.", code="DRIVE_TRASH_FAILED"
            )
        stored = self._files.get(file_id) or self._folders.get(file_id)
        if stored is None or self.simulate_trash_not_found:
            raise NotFoundError(
                "The requested Drive file was not found.", code="DRIVE_FILE_NOT_FOUND"
            )
        stored.trashed = True

    async def get_file_metadata(self, *, access_token: str, file_id: str) -> DriveFileMetadata:
        self.last_access_token = access_token
        self._maybe_raise()
        stored = self._files.get(file_id) or self._folders.get(file_id)
        if stored is None:
            raise NotFoundError(
                "The requested Drive file was not found.", code="DRIVE_FILE_NOT_FOUND"
            )
        return DriveFileMetadata(id=file_id, trashed=stored.trashed)

    async def list_folders(
        self, *, access_token: str, parent_id: str, page_token: str | None = None
    ) -> DriveFolderPage:
        self.last_access_token = access_token
        self._maybe_raise()
        matches = sorted(
            (
                stored.folder
                for stored in self._folders.values()
                if parent_id in stored.folder.parents and not stored.trashed
            ),
            key=lambda folder: folder.name,
        )
        page, next_token = self._paginate(matches, page_token)
        return DriveFolderPage(folders=page, next_page_token=next_token)

    async def search_folders(
        self, *, access_token: str, query: str, page_token: str | None = None
    ) -> DriveFolderPage:
        self.last_access_token = access_token
        self._maybe_raise()
        needle = query.lower()
        matches = sorted(
            (
                stored.folder
                for stored in self._folders.values()
                if needle in stored.folder.name.lower()
            ),
            key=lambda folder: folder.name,
        )
        page, next_token = self._paginate(matches, page_token)
        return DriveFolderPage(folders=page, next_page_token=next_token)

    async def list_files(
        self, *, access_token: str, parent_id: str, page_token: str | None = None
    ) -> DriveFilePage:
        self.last_access_token = access_token
        self._maybe_raise()
        matches = sorted(
            (
                stored.file
                for stored in self._files.values()
                if stored.parent_id == parent_id and not stored.trashed
            ),
            key=lambda file: file.name,
        )
        page, next_token = self._paginate(matches, page_token)
        return DriveFilePage(files=page, next_page_token=next_token)

    def _paginate[T](self, items: list[T], page_token: str | None) -> tuple[list[T], str | None]:
        start = int(page_token) if page_token else 0
        end = start + self.page_size
        page = items[start:end]
        next_token = str(end) if end < len(items) else None
        return page, next_token

    def _maybe_raise(self) -> None:
        if self.simulate_reauthentication_required:
            raise AuthenticationError(
                "Google rejected the Drive request; the access token may be invalid.",
                code="AUTH_REAUTHENTICATION_REQUIRED",
            )
        if self.deny_permission:
            raise AuthorizationError(
                "The Google account has not granted permission for this Drive resource.",
                code="DRIVE_PERMISSION_DENIED",
            )
        if self.simulate_rate_limit:
            raise RateLimitError(
                "Google Drive rate-limited this request.", code="GOOGLE_RATE_LIMITED"
            )
