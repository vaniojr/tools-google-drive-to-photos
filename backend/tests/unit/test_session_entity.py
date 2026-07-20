from datetime import UTC, datetime, timedelta

import pytest

from app.domain.entities import UserSession

pytestmark = pytest.mark.unit


def _make_session(*, expires_at: datetime, revoked_at: datetime | None = None) -> UserSession:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    return UserSession(
        id="session-1",
        user_id="user-1",
        session_token_hash="hash",
        expires_at=expires_at,
        last_seen_at=now,
        ip_address=None,
        user_agent=None,
        revoked_at=revoked_at,
        created_at=now,
    )


def test_session_is_valid_before_expiry() -> None:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    session = _make_session(expires_at=now + timedelta(hours=1))

    assert session.is_valid(now) is True


def test_session_is_invalid_after_expiry() -> None:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    session = _make_session(expires_at=now - timedelta(seconds=1))

    assert session.is_valid(now) is False


def test_session_is_invalid_when_revoked_even_if_not_expired() -> None:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    session = _make_session(expires_at=now + timedelta(hours=1), revoked_at=now)

    assert session.is_valid(now) is False


def test_revoke_sets_revoked_at() -> None:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    session = _make_session(expires_at=now + timedelta(hours=1))

    session.revoke(now)

    assert session.revoked_at == now
    assert session.is_valid(now) is False


def test_touch_updates_last_seen_at() -> None:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    later = now + timedelta(minutes=5)
    session = _make_session(expires_at=now + timedelta(hours=1))

    session.touch(later)

    assert session.last_seen_at == later
