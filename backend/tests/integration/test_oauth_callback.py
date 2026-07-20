import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.integrations.google.fake_oauth_adapter import FakeGoogleOAuthAdapter

pytestmark = pytest.mark.integration


def test_start_google_login_redirects_with_a_state_cookie(client: TestClient) -> None:
    response = client.get("/api/auth/google", follow_redirects=False)

    assert response.status_code == 302
    assert response.headers["location"].startswith("https://accounts.google.com/")
    assert "oauth_state" in response.cookies


def test_callback_with_valid_code_creates_user_and_redirects_with_session_cookie(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter
) -> None:
    fake_google_oauth.register_code("test-code", sub="google-sub-1", email="user@example.com")
    start_response = client.get("/api/auth/google", follow_redirects=False)
    state = start_response.cookies["oauth_state"]

    response = client.get(
        f"/api/auth/google/callback?code=test-code&state={state}", follow_redirects=False
    )

    assert response.status_code == 302
    assert "session_token" in response.cookies
    assert "oauth_state" not in response.cookies


def test_callback_creates_a_settings_row_for_a_new_user(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter, db_session: Session
) -> None:
    fake_google_oauth.register_code("test-code", sub="google-sub-1", email="user@example.com")
    start_response = client.get("/api/auth/google", follow_redirects=False)
    state = start_response.cookies["oauth_state"]

    client.get(f"/api/auth/google/callback?code=test-code&state={state}", follow_redirects=False)

    settings_count = db_session.execute(
        text("SELECT COUNT(*) FROM application_settings")
    ).scalar_one()
    assert settings_count == 1


def test_callback_updates_profile_on_repeat_login_without_duplicating_the_user(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter, db_session: Session
) -> None:
    fake_google_oauth.register_code(
        "first-login", sub="google-sub-1", email="old-email@example.com", name="Old Name"
    )
    first_start = client.get("/api/auth/google", follow_redirects=False)
    client.get(
        f"/api/auth/google/callback?code=first-login&state={first_start.cookies['oauth_state']}",
        follow_redirects=False,
    )

    fake_google_oauth.register_code(
        "second-login", sub="google-sub-1", email="new-email@example.com", name="New Name"
    )
    second_start = client.get("/api/auth/google", follow_redirects=False)
    client.get(
        f"/api/auth/google/callback?code=second-login&state={second_start.cookies['oauth_state']}",
        follow_redirects=False,
    )

    users = db_session.execute(text("SELECT email, display_name FROM users")).all()
    assert len(users) == 1
    assert users[0].email == "new-email@example.com"
    assert users[0].display_name == "New Name"


def test_callback_rejects_missing_state(client: TestClient) -> None:
    response = client.get("/api/auth/google/callback?code=some-code", follow_redirects=False)

    assert response.status_code == 302
    assert "error=invalid_state" in response.headers["location"]
    assert "session_token" not in response.cookies


def test_callback_rejects_a_state_that_does_not_match_the_cookie(client: TestClient) -> None:
    client.get("/api/auth/google", follow_redirects=False)

    response = client.get(
        "/api/auth/google/callback?code=some-code&state=not-the-real-state",
        follow_redirects=False,
    )

    assert "error=invalid_state" in response.headers["location"]
    assert "session_token" not in response.cookies


def test_callback_rejects_an_unregistered_code(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter
) -> None:
    start_response = client.get("/api/auth/google", follow_redirects=False)
    state = start_response.cookies["oauth_state"]

    response = client.get(
        f"/api/auth/google/callback?code=never-registered&state={state}",
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_CODE_EXCHANGE_FAILED"


def test_access_token_is_encrypted_in_the_database(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter, db_session: Session
) -> None:
    fake_google_oauth.register_code(
        "test-code",
        sub="google-sub-1",
        email="user@example.com",
        access_token="raw-access-token-value",
        refresh_token="raw-refresh-token-value",
    )
    start_response = client.get("/api/auth/google", follow_redirects=False)
    state = start_response.cookies["oauth_state"]

    client.get(f"/api/auth/google/callback?code=test-code&state={state}", follow_redirects=False)

    row = db_session.execute(
        text("SELECT encrypted_access_token, encrypted_refresh_token FROM oauth_credentials")
    ).one()
    assert "raw-access-token-value" not in row.encrypted_access_token
    assert "raw-refresh-token-value" not in row.encrypted_refresh_token


def test_session_token_is_only_stored_as_a_hash(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter, db_session: Session
) -> None:
    fake_google_oauth.register_code("test-code", sub="google-sub-1", email="user@example.com")
    start_response = client.get("/api/auth/google", follow_redirects=False)
    state = start_response.cookies["oauth_state"]

    callback_response = client.get(
        f"/api/auth/google/callback?code=test-code&state={state}", follow_redirects=False
    )
    raw_session_token = callback_response.cookies["session_token"]

    stored_hash = db_session.execute(
        text("SELECT session_token_hash FROM user_sessions")
    ).scalar_one()
    assert stored_hash != raw_session_token
    assert raw_session_token not in stored_hash
