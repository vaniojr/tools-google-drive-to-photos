import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.application.use_cases.validate_session import ValidateSessionUseCase
from app.domain.entities import User, UserSession
from app.domain.errors import AuthenticationError
from app.infrastructure.database.repositories.session_repository import (
    SqlAlchemySessionRepository,
)
from app.infrastructure.database.repositories.user_repository import SqlAlchemyUserRepository
from app.infrastructure.security.tokens import generate_random_token, hash_token
from tests.support import FakeClock

pytestmark = pytest.mark.integration


def _seed_user_and_session(db_session: Session, *, now: datetime, ttl: timedelta) -> str:
    users = SqlAlchemyUserRepository(db_session)
    sessions = SqlAlchemySessionRepository(db_session)

    user = User(
        id=str(uuid.uuid4()),
        google_subject="google-sub-1",
        email="user@example.com",
        display_name=None,
        profile_image_url=None,
        is_active=True,
        last_login_at=now,
        created_at=now,
        updated_at=now,
    )
    users.create(user)

    raw_token = generate_random_token()
    sessions.create(
        UserSession(
            id=str(uuid.uuid4()),
            user_id=user.id,
            session_token_hash=hash_token(raw_token),
            expires_at=now + ttl,
            last_seen_at=now,
            ip_address=None,
            user_agent=None,
            revoked_at=None,
            created_at=now,
        )
    )
    db_session.commit()
    return raw_token


def test_validate_session_accepts_a_session_within_its_ttl(db_session: Session) -> None:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    clock = FakeClock(now)
    raw_token = _seed_user_and_session(db_session, now=now, ttl=timedelta(hours=1))

    use_case = ValidateSessionUseCase(
        SqlAlchemySessionRepository(db_session), SqlAlchemyUserRepository(db_session), clock
    )

    user = use_case.execute(raw_token)

    assert user.email == "user@example.com"


def test_validate_session_rejects_a_session_past_its_ttl(db_session: Session) -> None:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    clock = FakeClock(now)
    raw_token = _seed_user_and_session(db_session, now=now, ttl=timedelta(hours=1))
    clock.advance(timedelta(hours=1, seconds=1))

    use_case = ValidateSessionUseCase(
        SqlAlchemySessionRepository(db_session), SqlAlchemyUserRepository(db_session), clock
    )

    with pytest.raises(AuthenticationError) as exc_info:
        use_case.execute(raw_token)

    assert exc_info.value.code == "AUTH_SESSION_EXPIRED"


def test_validate_session_touches_last_seen_at_on_success(db_session: Session) -> None:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    clock = FakeClock(now)
    raw_token = _seed_user_and_session(db_session, now=now, ttl=timedelta(hours=1))
    clock.advance(timedelta(minutes=10))

    use_case = ValidateSessionUseCase(
        SqlAlchemySessionRepository(db_session), SqlAlchemyUserRepository(db_session), clock
    )
    use_case.execute(raw_token)
    db_session.commit()

    session = SqlAlchemySessionRepository(db_session).get_by_token_hash(hash_token(raw_token))
    assert session is not None
    assert session.last_seen_at == now + timedelta(minutes=10)


def test_validate_session_rejects_an_unknown_token(db_session: Session) -> None:
    use_case = ValidateSessionUseCase(
        SqlAlchemySessionRepository(db_session),
        SqlAlchemyUserRepository(db_session),
        FakeClock(datetime(2026, 1, 1, tzinfo=UTC)),
    )

    with pytest.raises(AuthenticationError) as exc_info:
        use_case.execute("a-token-that-was-never-issued")

    assert exc_info.value.code == "AUTH_SESSION_INVALID"
