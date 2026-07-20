import logging
from collections.abc import AsyncIterator
from datetime import datetime
from typing import Any

import httpx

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

logger = logging.getLogger(__name__)

FILES_ENDPOINT = "https://www.googleapis.com/drive/v3/files"
FOLDER_MIME_TYPE = "application/vnd.google-apps.folder"
DEFAULT_PAGE_SIZE = 100
DOWNLOAD_CHUNK_SIZE = 256 * 1024
INVENTORY_FIELDS = (
    "nextPageToken, files(id, name, mimeType, size, md5Checksum, modifiedTime, "
    "version, capabilities/canDownload, thumbnailLink)"
)


def _escape_query_value(value: str) -> str:
    """Escape a value inserted into a Drive `q` string literal.

    User-provided text must never reach `q` unescaped (09-google-api.md
    SS23) — a raw single quote would let a search term break out of its
    literal and alter the query's meaning.
    """
    return value.replace("\\", "\\\\").replace("'", "\\'")


def _parse_drive_file(item: dict[str, Any]) -> DriveFile:
    modified_time_raw = item.get("modifiedTime")
    size_raw = item.get("size")
    return DriveFile(
        id=item["id"],
        name=item["name"],
        mime_type=item.get("mimeType"),
        size_bytes=int(size_raw) if size_raw is not None else None,
        md5_checksum=item.get("md5Checksum"),
        modified_time=datetime.fromisoformat(modified_time_raw) if modified_time_raw else None,
        version=item.get("version"),
        can_download=item.get("capabilities", {}).get("canDownload", True),
        thumbnail_url=item.get("thumbnailLink"),
    )


class GoogleDriveAdapter:
    """Real Google Drive API v3 adapter for folder browsing
    (09-google-api.md SS22/SS23/SS25/SS26), direct-child file listing for
    inventory (SS24), file download (SS31) and moving a source to Trash
    plus its reconciliation lookup (SS34.1/SS36).
    """

    def __init__(self, *, http_client: httpx.AsyncClient) -> None:
        self._http = http_client

    async def list_folders(
        self, *, access_token: str, parent_id: str, page_token: str | None = None
    ) -> DriveFolderPage:
        escaped_parent = _escape_query_value(parent_id)
        query = (
            f"mimeType = '{FOLDER_MIME_TYPE}' and trashed = false and '{escaped_parent}' in parents"
        )
        body = await self._get(
            access_token=access_token,
            query=query,
            page_token=page_token,
            fields="nextPageToken, files(id, name, parents)",
            operation="list_folders",
        )
        folders = [
            DriveFolder(id=item["id"], name=item["name"], parents=item.get("parents", []))
            for item in body.get("files", [])
        ]
        return DriveFolderPage(folders=folders, next_page_token=body.get("nextPageToken"))

    async def search_folders(
        self, *, access_token: str, query: str, page_token: str | None = None
    ) -> DriveFolderPage:
        escaped_term = _escape_query_value(query)
        drive_query = (
            f"mimeType = '{FOLDER_MIME_TYPE}' "
            "and trashed = false "
            f"and name contains '{escaped_term}'"
        )
        body = await self._get(
            access_token=access_token,
            query=drive_query,
            page_token=page_token,
            fields="nextPageToken, files(id, name, parents)",
            operation="search_folders",
        )
        folders = [
            DriveFolder(id=item["id"], name=item["name"], parents=item.get("parents", []))
            for item in body.get("files", [])
        ]
        return DriveFolderPage(folders=folders, next_page_token=body.get("nextPageToken"))

    async def list_files(
        self, *, access_token: str, parent_id: str, page_token: str | None = None
    ) -> DriveFilePage:
        escaped_parent = _escape_query_value(parent_id)
        query = (
            f"'{escaped_parent}' in parents and trashed = false "
            f"and mimeType != '{FOLDER_MIME_TYPE}'"
        )
        body = await self._get(
            access_token=access_token,
            query=query,
            page_token=page_token,
            fields=INVENTORY_FIELDS,
            operation="list_files",
        )
        files = [_parse_drive_file(item) for item in body.get("files", [])]
        return DriveFilePage(files=files, next_page_token=body.get("nextPageToken"))

    async def download_file(self, *, access_token: str, file_id: str) -> AsyncIterator[bytes]:
        url = f"{FILES_ENDPOINT}/{file_id}"
        async with self._http.stream(
            "GET",
            url,
            headers={"Authorization": f"Bearer {access_token}"},
            params={"alt": "media"},
        ) as response:
            self._raise_for_status(response)
            async for chunk in response.aiter_bytes(chunk_size=DOWNLOAD_CHUNK_SIZE):
                yield chunk

    async def trash_file(self, *, access_token: str, file_id: str) -> None:
        # Verified against Google's official Drive API guide
        # (09-google-api.md SS34.1): PATCH .../files/{fileId} with
        # {"trashed": true} moves the file to Trash — distinct from
        # `files.delete`, which permanently deletes.
        url = f"{FILES_ENDPOINT}/{file_id}"
        response = await self._http.patch(
            url,
            headers={"Authorization": f"Bearer {access_token}"},
            json={"trashed": True},
        )
        logger.info(
            "google_drive_request",
            extra={"operation": "trash_file", "status": response.status_code},
        )
        self._raise_for_status(response)

    async def get_file_metadata(self, *, access_token: str, file_id: str) -> DriveFileMetadata:
        url = f"{FILES_ENDPOINT}/{file_id}"
        response = await self._http.get(
            url,
            headers={"Authorization": f"Bearer {access_token}"},
            params={"fields": "id,trashed"},
        )
        logger.info(
            "google_drive_request",
            extra={"operation": "get_file_metadata", "status": response.status_code},
        )
        self._raise_for_status(response)
        body: dict[str, Any] = response.json()
        return DriveFileMetadata(id=body["id"], trashed=bool(body.get("trashed", False)))

    async def _get(
        self, *, access_token: str, query: str, page_token: str | None, fields: str, operation: str
    ) -> dict[str, Any]:
        params: dict[str, str | int] = {
            "q": query,
            "fields": fields,
            "pageSize": DEFAULT_PAGE_SIZE,
            # `name_natural` is a documented Drive API v3 `orderBy` value
            # (alphabetical, but numeric substrings compare by value rather
            # than lexicographically — e.g. "2004-2-1" before "2004-10-1").
            # Without this, Drive returns folders/files in an unspecified
            # order, which was confusing to browse (found via real usage:
            # a year's worth of dated folders showed in no discernible
            # order).
            "orderBy": "name_natural",
        }
        if page_token:
            params["pageToken"] = page_token

        response = await self._http.get(
            FILES_ENDPOINT,
            headers={"Authorization": f"Bearer {access_token}"},
            params=params,
        )
        logger.info(
            "google_drive_request",
            extra={"operation": operation, "status": response.status_code},
        )
        self._raise_for_status(response)
        body: dict[str, Any] = response.json()
        return body

    def _raise_for_status(self, response: httpx.Response) -> None:
        if response.status_code == 200:
            return
        if response.status_code == 401:
            raise AuthenticationError(
                "Google rejected the Drive request; the access token may be invalid.",
                code="AUTH_REAUTHENTICATION_REQUIRED",
            )
        if response.status_code == 403:
            raise AuthorizationError(
                "The Google account has not granted permission for this Drive resource.",
                code="DRIVE_PERMISSION_DENIED",
            )
        if response.status_code == 404:
            raise NotFoundError(
                "The requested Drive folder was not found.", code="DRIVE_FILE_NOT_FOUND"
            )
        if response.status_code == 429:
            raise RateLimitError(
                "Google Drive rate-limited this request.", code="GOOGLE_RATE_LIMITED"
            )
        raise TemporaryProviderError(
            f"Google Drive returned an unexpected error: {response.status_code}",
            code="DRIVE_REQUEST_FAILED",
        )
