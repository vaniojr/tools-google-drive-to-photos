from app.application.services.google_access_token_service import GoogleAccessTokenService
from app.integrations.google.drive_models import DriveFolderPage
from app.integrations.google.drive_port import GoogleDrivePort

DRIVE_ROOT = "root"


class ListDriveFoldersUseCase:
    """Lists folders directly under a parent (09-google-api.md SS22/SS23).

    `parent_id` defaults to Google's own "root" alias, so the same use case
    serves both the initial folder list and lazy-loaded children — they are
    the same Drive operation with a different parent.
    """

    def __init__(
        self, *, drive_port: GoogleDrivePort, token_service: GoogleAccessTokenService
    ) -> None:
        self._drive_port = drive_port
        self._token_service = token_service

    async def execute(
        self, *, user_id: str, parent_id: str = DRIVE_ROOT, page_token: str | None = None
    ) -> DriveFolderPage:
        access_token = await self._token_service.get_valid_access_token(user_id)
        return await self._drive_port.list_folders(
            access_token=access_token, parent_id=parent_id, page_token=page_token
        )
