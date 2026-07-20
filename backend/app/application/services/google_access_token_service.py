from datetime import timedelta

from app.domain.clock import Clock
from app.domain.errors import AuthenticationError
from app.domain.repositories import OAuthCredentialRepository
from app.infrastructure.security.token_encryption import TokenEncryptionService
from app.integrations.google.oauth_port import GoogleOAuthPort

PROVIDER_GOOGLE = "google"

# Refresh a little before actual expiry so a request never races the token
# expiring mid-flight (09-google-api.md SS19).
REFRESH_BUFFER_SECONDS = 60


class GoogleAccessTokenService:
    """Ensures callers always get a currently-valid Google access token,
    refreshing it first when needed (09-google-api.md SS19 Token Refresh
    workflow). Used by any use case that calls a Google API on the user's
    behalf — Drive, and later Photos.
    """

    def __init__(
        self,
        *,
        credential_repository: OAuthCredentialRepository,
        oauth_port: GoogleOAuthPort,
        token_encryption: TokenEncryptionService,
        clock: Clock,
    ) -> None:
        self._credentials = credential_repository
        self._oauth_port = oauth_port
        self._token_encryption = token_encryption
        self._clock = clock

    async def get_valid_access_token(self, user_id: str) -> str:
        credential = self._credentials.get_by_user_and_provider(user_id, PROVIDER_GOOGLE)
        if credential is None or not credential.is_valid or not credential.encrypted_access_token:
            raise AuthenticationError(
                "Google account is not connected.", code="AUTH_REAUTHENTICATION_REQUIRED"
            )

        now = self._clock.now()
        needs_refresh = credential.token_expires_at is None or now >= (
            credential.token_expires_at - timedelta(seconds=REFRESH_BUFFER_SECONDS)
        )

        if not needs_refresh:
            return self._token_encryption.decrypt(credential.encrypted_access_token)

        if not credential.encrypted_refresh_token:
            raise AuthenticationError(
                "No refresh token available; reconnect your Google account.",
                code="AUTH_REAUTHENTICATION_REQUIRED",
            )

        refresh_token = self._token_encryption.decrypt(credential.encrypted_refresh_token)
        try:
            new_tokens = await self._oauth_port.refresh_access_token(refresh_token=refresh_token)
        except AuthenticationError as exc:
            # Refresh failing permanently means the grant was revoked or
            # expired outside our control — require the user to reconnect
            # rather than retry indefinitely (09-google-api.md SS20).
            credential.revoke(now)
            self._credentials.update(credential)
            raise AuthenticationError(
                "Google refresh failed; reconnect your Google account.",
                code="AUTH_REAUTHENTICATION_REQUIRED",
            ) from exc

        credential.encrypted_access_token = self._token_encryption.encrypt(new_tokens.access_token)
        # Preserve the existing refresh token when Google does not return a
        # new one (09-google-api.md SS9).
        if new_tokens.refresh_token is not None:
            credential.encrypted_refresh_token = self._token_encryption.encrypt(
                new_tokens.refresh_token
            )
        credential.token_expires_at = now + timedelta(seconds=new_tokens.expires_in)
        credential.updated_at = now
        self._credentials.update(credential)

        return new_tokens.access_token
