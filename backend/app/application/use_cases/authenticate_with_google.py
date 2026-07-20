import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.domain.clock import Clock
from app.domain.entities import ApplicationSettings, OAuthCredential, User, UserSession
from app.domain.repositories import (
    ApplicationSettingsRepository,
    OAuthCredentialRepository,
    SessionRepository,
    UserRepository,
)
from app.infrastructure.security.token_encryption import TokenEncryptionService
from app.infrastructure.security.tokens import generate_random_token, hash_token
from app.integrations.google.models import GoogleTokenResponse
from app.integrations.google.oauth_port import GoogleOAuthPort

PROVIDER_GOOGLE = "google"


@dataclass(frozen=True)
class AuthenticateWithGoogleResult:
    user: User
    session_token: str
    session_expires_at: datetime


class AuthenticateWithGoogleUseCase:
    """Handles the OAuth callback: exchanges the code, resolves identity,
    persists encrypted credentials and creates a local session
    (06-fluxos.md SS3, 09-google-api.md SS7)."""

    def __init__(
        self,
        *,
        oauth_port: GoogleOAuthPort,
        user_repository: UserRepository,
        session_repository: SessionRepository,
        credential_repository: OAuthCredentialRepository,
        settings_repository: ApplicationSettingsRepository,
        token_encryption: TokenEncryptionService,
        clock: Clock,
        redirect_uri: str,
        session_ttl_hours: int,
    ) -> None:
        self._oauth_port = oauth_port
        self._users = user_repository
        self._sessions = session_repository
        self._credentials = credential_repository
        self._settings = settings_repository
        self._token_encryption = token_encryption
        self._clock = clock
        self._redirect_uri = redirect_uri
        self._session_ttl_hours = session_ttl_hours

    async def execute(
        self, *, code: str, ip_address: str | None, user_agent: str | None
    ) -> AuthenticateWithGoogleResult:
        now = self._clock.now()

        tokens = await self._oauth_port.exchange_code_for_tokens(
            code=code, redirect_uri=self._redirect_uri
        )
        identity = await self._oauth_port.get_user_info(access_token=tokens.access_token)

        user = self._users.get_by_google_subject(identity.sub)
        if user is None:
            user = User(
                id=str(uuid.uuid4()),
                google_subject=identity.sub,
                email=identity.email,
                display_name=identity.name,
                profile_image_url=identity.picture,
                is_active=True,
                last_login_at=now,
                created_at=now,
                updated_at=now,
            )
            self._users.create(user)
            self._settings.create(
                ApplicationSettings(
                    id=str(uuid.uuid4()),
                    user_id=user.id,
                    delete_after_upload=True,
                    upload_concurrency=2,
                    max_retry_attempts=5,
                    language="pt",
                    timezone=None,
                    created_at=now,
                    updated_at=now,
                )
            )
        else:
            user.update_profile(
                email=identity.email,
                display_name=identity.name,
                profile_image_url=identity.picture,
            )
            user.record_login(now)
            self._users.update(user)

        self._persist_credentials(user_id=user.id, tokens=tokens, now=now)

        raw_session_token = generate_random_token()
        session = UserSession(
            id=str(uuid.uuid4()),
            user_id=user.id,
            session_token_hash=hash_token(raw_session_token),
            expires_at=now + timedelta(hours=self._session_ttl_hours),
            last_seen_at=now,
            ip_address=ip_address,
            user_agent=user_agent,
            revoked_at=None,
            created_at=now,
        )
        self._sessions.create(session)

        return AuthenticateWithGoogleResult(
            user=user,
            session_token=raw_session_token,
            session_expires_at=session.expires_at,
        )

    def _persist_credentials(
        self, *, user_id: str, tokens: GoogleTokenResponse, now: datetime
    ) -> None:
        existing = self._credentials.get_by_user_and_provider(user_id, PROVIDER_GOOGLE)

        encrypted_access_token = self._token_encryption.encrypt(tokens.access_token)
        # Preserve an existing encrypted refresh token when Google returns
        # only a new access token (09-google-api.md SS9).
        encrypted_refresh_token = (
            self._token_encryption.encrypt(tokens.refresh_token)
            if tokens.refresh_token is not None
            else (existing.encrypted_refresh_token if existing else None)
        )
        token_expires_at = now + timedelta(seconds=tokens.expires_in)
        scopes = tokens.scope.split() if tokens.scope else []

        if existing is None:
            self._credentials.create(
                OAuthCredential(
                    id=str(uuid.uuid4()),
                    user_id=user_id,
                    provider=PROVIDER_GOOGLE,
                    encrypted_access_token=encrypted_access_token,
                    encrypted_refresh_token=encrypted_refresh_token,
                    token_expires_at=token_expires_at,
                    scopes=scopes,
                    token_type=tokens.token_type,
                    is_valid=True,
                    revoked_at=None,
                    created_at=now,
                    updated_at=now,
                )
            )
        else:
            existing.encrypted_access_token = encrypted_access_token
            existing.encrypted_refresh_token = encrypted_refresh_token
            existing.token_expires_at = token_expires_at
            existing.scopes = scopes
            existing.token_type = tokens.token_type
            existing.is_valid = True
            existing.revoked_at = None
            existing.updated_at = now
            self._credentials.update(existing)
