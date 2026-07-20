import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.integrations.google.fake_oauth_adapter import FakeGoogleOAuthAdapter
from app.worker.heartbeat import upsert_heartbeat

pytestmark = pytest.mark.integration


def _login(
    client: TestClient,
    fake_google_oauth: FakeGoogleOAuthAdapter,
    *,
    sub: str = "google-sub-1",
    email: str = "user@example.com",
) -> None:
    fake_google_oauth.register_code(f"code-{sub}", sub=sub, email=email)
    start_response = client.get("/api/auth/google", follow_redirects=False)
    state = start_response.cookies["oauth_state"]
    client.get(f"/api/auth/google/callback?code=code-{sub}&state={state}", follow_redirects=False)


def test_dashboard_summary_requires_authentication(client: TestClient) -> None:
    response = client.get("/api/dashboard/summary")

    assert response.status_code == 401


def test_dashboard_summary_reflects_the_users_migrations(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter
) -> None:
    _login(client, fake_google_oauth)
    client.post(
        "/api/migrations", json={"folders": [{"driveFolderId": "drive-folder-1", "name": "Japan"}]}
    )

    response = client.get("/api/dashboard/summary")

    assert response.status_code == 200
    body = response.json()
    assert body["totalMigrations"] == 1
    assert body["activeMigrations"] == 1
    assert body["totalAlbums"] == 0


def test_worker_health_requires_authentication(client: TestClient) -> None:
    response = client.get("/api/workers")

    assert response.status_code == 401


def test_worker_health_reports_a_registered_worker(
    client: TestClient,
    fake_google_oauth: FakeGoogleOAuthAdapter,
    session_factory: sessionmaker[Session],
) -> None:
    _login(client, fake_google_oauth)
    session = session_factory()
    try:
        upsert_heartbeat(session, worker_id="worker-1", hostname="worker-1", status="idle")
        session.commit()
    finally:
        session.close()

    response = client.get("/api/workers")

    assert response.status_code == 200
    body = response.json()
    assert len(body) == 1
    assert body[0]["id"] == "worker-1"
    assert body[0]["isHealthy"] is True


def test_worker_health_returns_an_empty_list_when_no_worker_registered(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter
) -> None:
    _login(client, fake_google_oauth)

    response = client.get("/api/workers")

    assert response.status_code == 200
    assert response.json() == []
