import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from cryptography.fernet import Fernet
from sqlalchemy.orm import Session

from app.application.services.google_access_token_service import GoogleAccessTokenService
from app.domain.entities import OAuthCredential, User
from app.domain.errors import AuthenticationError
from app.infrastructure.database.repositories.oauth_credential_repository import (
    SqlAlchemyOAuthCredentialRepository,
)
from app.infrastructure.database.repositories.user_repository import SqlAlchemyUserRepository
from app.infrastructure.security.token_encryption import TokenEncryptionService
from app.integrations.google.fake_oauth_adapter import FakeGoogleOAuthAdapter
from tests.support import FakeClock

pytestmark = pytest.mark.unit


def _seed_credential(
    db_session: Session,
    token_encryption: TokenEncryptionService,
    *,
    now: datetime,
    expires_at: datetime,
    access_token: str = "old-access-token",
    refresh_token: str | None = "old-refresh-token",
) -> str:
    user_id = str(uuid.uuid4())
    SqlAlchemyUserRepository(db_session).create(
        User(
            id=user_id,
            google_subject=f"google-sub-{user_id}",
            email=f"{user_id}@example.com",
            display_name=None,
            profile_image_url=None,
            is_active=True,
            last_login_at=now,
            created_at=now,
            updated_at=now,
        )
    )

    credentials = SqlAlchemyOAuthCredentialRepository(db_session)
    credentials.create(
        OAuthCredential(
            id=str(uuid.uuid4()),
            user_id=user_id,
            provider="google",
            encrypted_access_token=token_encryption.encrypt(access_token),
            encrypted_refresh_token=(
                token_encryption.encrypt(refresh_token) if refresh_token else None
            ),
            token_expires_at=expires_at,
            created_at=now,
            updated_at=now,
        )
    )
    db_session.commit()
    return user_id


def test_returns_decrypted_token_without_refreshing_when_not_expired(db_session: Session) -> None:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    token_encryption = TokenEncryptionService(Fernet.generate_key().decode())
    user_id = _seed_credential(
        db_session, token_encryption, now=now, expires_at=now + timedelta(hours=1)
    )
    oauth = FakeGoogleOAuthAdapter()
    service = GoogleAccessTokenService(
        credential_repository=SqlAlchemyOAuthCredentialRepository(db_session),
        oauth_port=oauth,
        token_encryption=token_encryption,
        clock=FakeClock(now),
    )

    token = asyncio.run(service.get_valid_access_token(user_id))

    assert token == "old-access-token"


def test_refreshes_when_token_is_expired(db_session: Session) -> None:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    token_encryption = TokenEncryptionService(Fernet.generate_key().decode())
    user_id = _seed_credential(
        db_session, token_encryption, now=now, expires_at=now - timedelta(seconds=1)
    )
    oauth = FakeGoogleOAuthAdapter()
    oauth.register_refresh_token(
        "old-refresh-token",
        new_access_token="new-access-token",
        new_refresh_token="new-refresh-token",
    )

    service = GoogleAccessTokenService(
        credential_repository=SqlAlchemyOAuthCredentialRepository(db_session),
        oauth_port=oauth,
        token_encryption=token_encryption,
        clock=FakeClock(now),
    )

    token = asyncio.run(service.get_valid_access_token(user_id))

    assert token == "new-access-token"

    stored = SqlAlchemyOAuthCredentialRepository(db_session).get_by_user_and_provider(
        user_id, "google"
    )
    assert stored is not None
    assert token_encryption.decrypt(stored.encrypted_access_token) == "new-access-token"  # type: ignore[arg-type]
    assert token_encryption.decrypt(stored.encrypted_refresh_token) == "new-refresh-token"  # type: ignore[arg-type]


def test_preserves_existing_refresh_token_when_google_does_not_return_a_new_one(
    db_session: Session,
) -> None:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    token_encryption = TokenEncryptionService(Fernet.generate_key().decode())
    user_id = _seed_credential(
        db_session,
        token_encryption,
        now=now,
        expires_at=now - timedelta(seconds=1),
        refresh_token="keep-this-refresh-token",
    )
    oauth = FakeGoogleOAuthAdapter()
    oauth.register_refresh_token(
        "keep-this-refresh-token",
        new_access_token="new-access-token",
        new_refresh_token=None,
    )

    service = GoogleAccessTokenService(
        credential_repository=SqlAlchemyOAuthCredentialRepository(db_session),
        oauth_port=oauth,
        token_encryption=token_encryption,
        clock=FakeClock(now),
    )
    asyncio.run(service.get_valid_access_token(user_id))

    stored = SqlAlchemyOAuthCredentialRepository(db_session).get_by_user_and_provider(
        user_id, "google"
    )
    assert stored is not None
    assert token_encryption.decrypt(stored.encrypted_refresh_token) == "keep-this-refresh-token"  # type: ignore[arg-type]


def test_raises_reauthentication_required_when_no_credential_exists(db_session: Session) -> None:
    token_encryption = TokenEncryptionService(Fernet.generate_key().decode())
    service = GoogleAccessTokenService(
        credential_repository=SqlAlchemyOAuthCredentialRepository(db_session),
        oauth_port=FakeGoogleOAuthAdapter(),
        token_encryption=token_encryption,
        clock=FakeClock(datetime(2026, 1, 1, tzinfo=UTC)),
    )

    with pytest.raises(AuthenticationError) as exc_info:
        asyncio.run(service.get_valid_access_token(str(uuid.uuid4())))

    assert exc_info.value.code == "AUTH_REAUTHENTICATION_REQUIRED"


def test_raises_reauthentication_required_when_refresh_fails(db_session: Session) -> None:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    token_encryption = TokenEncryptionService(Fernet.generate_key().decode())
    user_id = _seed_credential(
        db_session, token_encryption, now=now, expires_at=now - timedelta(seconds=1)
    )
    oauth = FakeGoogleOAuthAdapter()
    oauth.fail_refresh = True

    service = GoogleAccessTokenService(
        credential_repository=SqlAlchemyOAuthCredentialRepository(db_session),
        oauth_port=oauth,
        token_encryption=token_encryption,
        clock=FakeClock(now),
    )

    with pytest.raises(AuthenticationError) as exc_info:
        asyncio.run(service.get_valid_access_token(user_id))

    assert exc_info.value.code == "AUTH_REAUTHENTICATION_REQUIRED"

    stored = SqlAlchemyOAuthCredentialRepository(db_session).get_by_user_and_provider(
        user_id, "google"
    )
    assert stored is not None
    assert stored.is_valid is False
