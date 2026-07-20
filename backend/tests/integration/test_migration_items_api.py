import uuid
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.domain.entities import MigrationItem
from app.infrastructure.database.repositories.migration_item_repository import (
    SqlAlchemyMigrationItemRepository,
)
from app.integrations.google.fake_oauth_adapter import FakeGoogleOAuthAdapter

pytestmark = pytest.mark.integration


def _login(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter, *, sub: str, email: str
) -> None:
    fake_google_oauth.register_code(f"code-{sub}", sub=sub, email=email)
    start_response = client.get("/api/auth/google", follow_redirects=False)
    state = start_response.cookies["oauth_state"]
    client.get(f"/api/auth/google/callback?code=code-{sub}&state={state}", follow_redirects=False)


def _seed_items(session_factory: sessionmaker[Session], *, folder_id: str, count: int) -> None:
    session = session_factory()
    try:
        repository = SqlAlchemyMigrationItemRepository(session)
        now = datetime.now(UTC)
        for index in range(count):
            repository.create(
                MigrationItem(
                    id=str(uuid.uuid4()),
                    migration_folder_id=folder_id,
                    google_drive_file_id=f"file-{index}",
                    file_name=f"photo-{index:03d}.jpg",
                    compatibility_status="supported_photo",
                    status="ready",
                    attempt_count=0,
                    cleanup_attempt_count=0,
                    is_retryable=False,
                    size_bytes=1000,
                    created_at=now,
                    updated_at=now,
                )
            )
        session.commit()
    finally:
        session.close()


def test_get_migration_items_requires_authentication(client: TestClient) -> None:
    response = client.get("/api/migrations/some-id/folders/some-folder/items")

    assert response.status_code == 401


def test_get_migration_items_returns_404_for_another_users_migration(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter, session_factory: sessionmaker
) -> None:
    _login(client, fake_google_oauth, sub="google-sub-a", email="a@example.com")
    created = client.post(
        "/api/migrations", json={"folders": [{"driveFolderId": "drive-folder-1", "name": "Japan"}]}
    ).json()
    _seed_items(session_factory, folder_id=created["folders"][0]["id"], count=1)

    _login(client, fake_google_oauth, sub="google-sub-b", email="b@example.com")
    response = client.get(
        f"/api/migrations/{created['id']}/folders/{created['folders'][0]['id']}/items"
    )

    assert response.status_code == 404


def test_get_migration_items_returns_a_page_of_items(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter, session_factory: sessionmaker
) -> None:
    _login(client, fake_google_oauth, sub="google-sub-1", email="user@example.com")
    created = client.post(
        "/api/migrations", json={"folders": [{"driveFolderId": "drive-folder-1", "name": "Japan"}]}
    ).json()
    folder_id = created["folders"][0]["id"]
    _seed_items(session_factory, folder_id=folder_id, count=3)

    response = client.get(
        f"/api/migrations/{created['id']}/folders/{folder_id}/items",
        params={"limit": 2, "offset": 0},
    )

    assert response.status_code == 200
    body = response.json()
    assert len(body) == 2
    assert body[0]["fileName"] == "photo-000.jpg"
    assert body[0]["status"] == "ready"
    assert body[0]["compatibilityStatus"] == "supported_photo"


def test_get_migration_items_returns_404_for_a_folder_belonging_to_another_migration(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter, session_factory: sessionmaker
) -> None:
    _login(client, fake_google_oauth, sub="google-sub-1", email="user@example.com")
    first = client.post(
        "/api/migrations", json={"folders": [{"driveFolderId": "drive-folder-1", "name": "Japan"}]}
    ).json()
    second = client.post(
        "/api/migrations", json={"folders": [{"driveFolderId": "drive-folder-2", "name": "Brazil"}]}
    ).json()

    response = client.get(
        f"/api/migrations/{first['id']}/folders/{second['folders'][0]['id']}/items"
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "MIGRATION_FOLDER_NOT_FOUND"
