import pytest
from fastapi.testclient import TestClient

from app.integrations.google.fake_oauth_adapter import FakeGoogleOAuthAdapter

pytestmark = pytest.mark.integration


def _login(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter, *, sub: str, email: str
) -> None:
    fake_google_oauth.register_code(f"code-{sub}", sub=sub, email=email)
    start_response = client.get("/api/auth/google", follow_redirects=False)
    state = start_response.cookies["oauth_state"]
    client.get(f"/api/auth/google/callback?code=code-{sub}&state={state}", follow_redirects=False)


def test_session_endpoint_rejects_an_unauthenticated_request(client: TestClient) -> None:
    response = client.get("/api/auth/session")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_SESSION_MISSING"


def test_session_endpoint_returns_the_current_user_after_login(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter
) -> None:
    _login(client, fake_google_oauth, sub="google-sub-1", email="user@example.com")

    response = client.get("/api/auth/session")

    assert response.status_code == 200
    body = response.json()
    assert body["email"] == "user@example.com"
    assert body["googleConnected"] is True
    assert "encrypted_access_token" not in body
    assert "sessionTokenHash" not in body


def test_session_reports_drive_not_connected_right_after_login(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter
) -> None:
    _login(client, fake_google_oauth, sub="google-sub-1", email="user@example.com")

    response = client.get("/api/auth/session")

    assert response.json()["driveConnected"] is False


def test_session_reports_drive_connected_after_the_connect_drive_flow(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter
) -> None:
    _login(client, fake_google_oauth, sub="google-sub-1", email="user@example.com")

    fake_google_oauth.register_code(
        "drive-code",
        sub="google-sub-1",
        email="user@example.com",
        scope="openid email profile https://www.googleapis.com/auth/drive",
    )
    connect_start = client.get("/api/auth/google/connect-drive", follow_redirects=False)
    state = connect_start.cookies["oauth_state"]
    client.get(f"/api/auth/google/callback?code=drive-code&state={state}", follow_redirects=False)

    response = client.get("/api/auth/session")

    assert response.json()["driveConnected"] is True


def test_session_reports_photos_not_connected_right_after_login(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter
) -> None:
    _login(client, fake_google_oauth, sub="google-sub-1", email="user@example.com")

    response = client.get("/api/auth/session")

    assert response.json()["photosConnected"] is False


def test_session_reports_photos_connected_after_the_connect_photos_flow(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter
) -> None:
    _login(client, fake_google_oauth, sub="google-sub-1", email="user@example.com")

    fake_google_oauth.register_code(
        "photos-code",
        sub="google-sub-1",
        email="user@example.com",
        scope=(
            "openid email profile "
            "https://www.googleapis.com/auth/photoslibrary.appendonly "
            "https://www.googleapis.com/auth/photoslibrary.readonly.appcreateddata"
        ),
    )
    connect_start = client.get("/api/auth/google/connect-photos", follow_redirects=False)
    state = connect_start.cookies["oauth_state"]
    client.get(f"/api/auth/google/callback?code=photos-code&state={state}", follow_redirects=False)

    response = client.get("/api/auth/session")

    assert response.json()["photosConnected"] is True


def test_session_endpoint_rejects_a_tampered_cookie(client: TestClient) -> None:
    client.cookies.set("session_token", "not-a-real-session-token")

    response = client.get("/api/auth/session")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_SESSION_INVALID"


def test_logout_revokes_the_session_so_it_can_no_longer_be_used(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter
) -> None:
    _login(client, fake_google_oauth, sub="google-sub-1", email="user@example.com")
    assert client.get("/api/auth/session").status_code == 200

    logout_response = client.post("/api/auth/logout")

    assert logout_response.status_code == 200
    assert logout_response.json() == {"success": True}
    assert "session_token" not in logout_response.cookies
    assert client.get("/api/auth/session").status_code == 401


def test_logout_without_a_session_cookie_is_idempotent(client: TestClient) -> None:
    response = client.post("/api/auth/logout")

    assert response.status_code == 200
    assert response.json() == {"success": True}
