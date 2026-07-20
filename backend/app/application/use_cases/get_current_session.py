from dataclasses import dataclass

from app.domain.entities import User
from app.domain.repositories import OAuthCredentialRepository
from app.integrations.google.scopes import DRIVE_FULL_SCOPE, PHOTOS_APPEND_SCOPE

PROVIDER_GOOGLE = "google"


@dataclass(frozen=True)
class CurrentSessionResult:
    user: User
    drive_connected: bool
    photos_connected: bool


class GetCurrentSessionUseCase:
    """Enriches the authenticated user with whether Drive access has been
    granted yet (09-google-api.md SS16 incremental authorization) — the
    frontend uses this to decide whether to show "Connect Drive" or the
    folder explorer."""

    def __init__(self, credential_repository: OAuthCredentialRepository) -> None:
        self._credentials = credential_repository

    def execute(self, user: User) -> CurrentSessionResult:
        credential = self._credentials.get_by_user_and_provider(user.id, PROVIDER_GOOGLE)
        drive_connected = (
            credential is not None and credential.is_valid and DRIVE_FULL_SCOPE in credential.scopes
        )
        photos_connected = (
            credential is not None
            and credential.is_valid
            and PHOTOS_APPEND_SCOPE in credential.scopes
        )
        return CurrentSessionResult(
            user=user, drive_connected=drive_connected, photos_connected=photos_connected
        )
