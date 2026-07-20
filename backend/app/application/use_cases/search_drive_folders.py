from app.application.services.google_access_token_service import GoogleAccessTokenService
from app.integrations.google.drive_models import DriveFolderPage
from app.integrations.google.drive_port import GoogleDrivePort


class SearchDriveFoldersUseCase:
    """Searches folders by name across the user's Drive (FR-003).

    Global, not scoped to a subtree — matches the left-panel "folder search"
    behavior described in 01-product.md SS7.
    """

    def __init__(
        self, *, drive_port: GoogleDrivePort, token_service: GoogleAccessTokenService
    ) -> None:
        self._drive_port = drive_port
        self._token_service = token_service

    async def execute(
        self, *, user_id: str, query: str, page_token: str | None = None
    ) -> DriveFolderPage:
        access_token = await self._token_service.get_valid_access_token(user_id)
        return await self._drive_port.search_folders(
            access_token=access_token, query=query, page_token=page_token
        )
