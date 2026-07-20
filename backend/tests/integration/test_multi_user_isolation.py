import pytest
from fastapi.testclient import TestClient

from app.integrations.google.fake_oauth_adapter import FakeGoogleOAuthAdapter

pytestmark = pytest.mark.integration


def _login(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter, *, sub: str, email: str
) -> str:
    fake_google_oauth.register_code(f"code-{sub}", sub=sub, email=email)
    start_response = client.get("/api/auth/google", follow_redirects=False)
    state = start_response.cookies["oauth_state"]
    callback_response = client.get(
        f"/api/auth/google/callback?code=code-{sub}&state={state}", follow_redirects=False
    )
    session_token: str = callback_response.cookies["session_token"]
    return session_token


def test_two_google_accounts_become_two_isolated_local_users(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter
) -> None:
    token_a = _login(client, fake_google_oauth, sub="google-sub-a", email="a@example.com")
    client.cookies.set("session_token", token_a)
    user_a = client.get("/api/auth/session").json()

    token_b = _login(client, fake_google_oauth, sub="google-sub-b", email="b@example.com")
    client.cookies.set("session_token", token_b)
    user_b = client.get("/api/auth/session").json()

    assert user_a["id"] != user_b["id"]
    assert user_a["email"] == "a@example.com"
    assert user_b["email"] == "b@example.com"


def test_logging_out_user_b_does_not_invalidate_user_as_session(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter
) -> None:
    token_a = _login(client, fake_google_oauth, sub="google-sub-a", email="a@example.com")
    token_b = _login(client, fake_google_oauth, sub="google-sub-b", email="b@example.com")

    client.cookies.set("session_token", token_b)
    client.post("/api/auth/logout")

    client.cookies.set("session_token", token_a)
    response = client.get("/api/auth/session")

    assert response.status_code == 200
    assert response.json()["email"] == "a@example.com"
