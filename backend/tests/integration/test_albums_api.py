import uuid
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.domain.entities import AppAlbum
from app.infrastructure.database.repositories.album_repository import SqlAlchemyAlbumRepository
from app.integrations.google.fake_oauth_adapter import FakeGoogleOAuthAdapter

pytestmark = pytest.mark.integration


def _login(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter, *, sub: str, email: str
) -> None:
    fake_google_oauth.register_code(f"code-{sub}", sub=sub, email=email)
    start_response = client.get("/api/auth/google", follow_redirects=False)
    state = start_response.cookies["oauth_state"]
    client.get(f"/api/auth/google/callback?code=code-{sub}&state={state}", follow_redirects=False)


def _current_user_id(client: TestClient) -> str:
    return client.get("/api/auth/session").json()["id"]


def test_list_albums_requires_authentication(client: TestClient) -> None:
    response = client.get("/api/albums")

    assert response.status_code == 401


def test_list_albums_returns_only_the_current_users_albums(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter, db_session: Session
) -> None:
    _login(client, fake_google_oauth, sub="google-sub-a", email="a@example.com")
    user_a_id = _current_user_id(client)

    _login(client, fake_google_oauth, sub="google-sub-b", email="b@example.com")
    user_b_id = _current_user_id(client)

    now = datetime.now(UTC)
    repository = SqlAlchemyAlbumRepository(db_session)
    repository.create(
        AppAlbum(
            id=str(uuid.uuid4()),
            user_id=user_a_id,
            google_photos_album_id="album-a",
            title="Japan",
            media_item_count=5,
            status="active",
            source_drive_folder_name="Japan",
            created_at=now,
            updated_at=now,
        )
    )
    repository.create(
        AppAlbum(
            id=str(uuid.uuid4()),
            user_id=user_b_id,
            google_photos_album_id="album-b",
            title="Brazil",
            media_item_count=2,
            status="active",
            source_drive_folder_name="Brazil",
            created_at=now,
            updated_at=now,
        )
    )
    db_session.commit()

    # Still logged in as user B from the second _login call above.
    response = client.get("/api/albums")

    assert response.status_code == 200
    body = response.json()
    assert len(body) == 1
    assert body[0]["title"] == "Brazil"
    assert body[0]["googlePhotosAlbumId"] == "album-b"


def test_list_albums_is_empty_when_the_user_has_created_none(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter
) -> None:
    _login(client, fake_google_oauth, sub="google-sub-1", email="user@example.com")

    response = client.get("/api/albums")

    assert response.status_code == 200
    assert response.json() == []
