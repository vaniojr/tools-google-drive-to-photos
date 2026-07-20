import pytest
from fastapi.testclient import TestClient

from app.integrations.google.fake_drive_adapter import FakeGoogleDriveAdapter
from app.integrations.google.fake_oauth_adapter import FakeGoogleOAuthAdapter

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


def test_list_root_folders_requires_authentication(client: TestClient) -> None:
    response = client.get("/api/drive/folders")

    assert response.status_code == 401


def test_list_root_folders_returns_empty_when_drive_has_no_folders(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter
) -> None:
    _login(client, fake_google_oauth)

    response = client.get("/api/drive/folders")

    assert response.status_code == 200
    assert response.json() == {"folders": [], "nextPageToken": None}


def test_list_root_folders_returns_seeded_folders(
    client: TestClient,
    fake_google_oauth: FakeGoogleOAuthAdapter,
    fake_google_drive: FakeGoogleDriveAdapter,
) -> None:
    _login(client, fake_google_oauth)
    fake_google_drive.add_folder(id="folder-1", name="Japan", parent_id="root")
    fake_google_drive.add_folder(id="folder-2", name="Brazil", parent_id="root")

    response = client.get("/api/drive/folders")

    assert response.status_code == 200
    names = {folder["name"] for folder in response.json()["folders"]}
    assert names == {"Japan", "Brazil"}


def test_list_root_folders_are_sorted_alphabetically(
    client: TestClient,
    fake_google_oauth: FakeGoogleOAuthAdapter,
    fake_google_drive: FakeGoogleDriveAdapter,
) -> None:
    _login(client, fake_google_oauth)
    fake_google_drive.add_folder(id="folder-1", name="2004-10-17 - passeio", parent_id="root")
    fake_google_drive.add_folder(id="folder-2", name="2004-02-04 - churrasco", parent_id="root")
    fake_google_drive.add_folder(id="folder-3", name="2004-07-04 - macarronada", parent_id="root")

    response = client.get("/api/drive/folders")

    assert response.status_code == 200
    names = [folder["name"] for folder in response.json()["folders"]]
    assert names == [
        "2004-02-04 - churrasco",
        "2004-07-04 - macarronada",
        "2004-10-17 - passeio",
    ]


def test_list_child_folders_uses_parent_id(
    client: TestClient,
    fake_google_oauth: FakeGoogleOAuthAdapter,
    fake_google_drive: FakeGoogleDriveAdapter,
) -> None:
    _login(client, fake_google_oauth)
    fake_google_drive.add_folder(id="folder-1", name="Trips", parent_id="root")
    fake_google_drive.add_folder(id="folder-2", name="Japan", parent_id="folder-1")
    fake_google_drive.add_folder(id="folder-3", name="Brazil", parent_id="root")

    response = client.get("/api/drive/folders", params={"parentId": "folder-1"})

    assert response.status_code == 200
    names = [folder["name"] for folder in response.json()["folders"]]
    assert names == ["Japan"]


def test_pagination_returns_a_next_page_token_until_exhausted(
    client: TestClient,
    fake_google_oauth: FakeGoogleOAuthAdapter,
    fake_google_drive: FakeGoogleDriveAdapter,
) -> None:
    _login(client, fake_google_oauth)
    fake_google_drive.page_size = 1
    fake_google_drive.add_folder(id="folder-1", name="Japan", parent_id="root")
    fake_google_drive.add_folder(id="folder-2", name="Brazil", parent_id="root")

    first_page = client.get("/api/drive/folders").json()
    assert len(first_page["folders"]) == 1
    assert first_page["nextPageToken"] is not None

    second_page = client.get(
        "/api/drive/folders", params={"pageToken": first_page["nextPageToken"]}
    ).json()
    assert len(second_page["folders"]) == 1
    assert second_page["nextPageToken"] is None

    all_names = {first_page["folders"][0]["name"], second_page["folders"][0]["name"]}
    assert all_names == {"Japan", "Brazil"}


def test_search_folders_matches_by_name_case_insensitively(
    client: TestClient,
    fake_google_oauth: FakeGoogleOAuthAdapter,
    fake_google_drive: FakeGoogleDriveAdapter,
) -> None:
    _login(client, fake_google_oauth)
    fake_google_drive.add_folder(id="folder-1", name="Japan Trip", parent_id="root")
    fake_google_drive.add_folder(id="folder-2", name="Brazil Trip", parent_id="root")

    response = client.get("/api/drive/folders/search", params={"q": "japan"})

    assert response.status_code == 200
    names = [folder["name"] for folder in response.json()["folders"]]
    assert names == ["Japan Trip"]


def test_search_rejects_an_empty_query(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter
) -> None:
    _login(client, fake_google_oauth)

    response = client.get("/api/drive/folders/search", params={"q": ""})

    assert response.status_code == 422


def test_permission_denied_is_normalized(
    client: TestClient,
    fake_google_oauth: FakeGoogleOAuthAdapter,
    fake_google_drive: FakeGoogleDriveAdapter,
) -> None:
    _login(client, fake_google_oauth)
    fake_google_drive.deny_permission = True

    response = client.get("/api/drive/folders")

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "DRIVE_PERMISSION_DENIED"


def test_rate_limit_is_normalized(
    client: TestClient,
    fake_google_oauth: FakeGoogleOAuthAdapter,
    fake_google_drive: FakeGoogleDriveAdapter,
) -> None:
    _login(client, fake_google_oauth)
    fake_google_drive.simulate_rate_limit = True

    response = client.get("/api/drive/folders")

    assert response.status_code == 429
    assert response.json()["error"]["code"] == "GOOGLE_RATE_LIMITED"


def test_reauthentication_required_is_normalized(
    client: TestClient,
    fake_google_oauth: FakeGoogleOAuthAdapter,
    fake_google_drive: FakeGoogleDriveAdapter,
) -> None:
    _login(client, fake_google_oauth)
    fake_google_drive.simulate_reauthentication_required = True

    response = client.get("/api/drive/folders")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_REAUTHENTICATION_REQUIRED"


def test_each_request_uses_the_current_users_own_access_token(
    client: TestClient,
    fake_google_oauth: FakeGoogleOAuthAdapter,
    fake_google_drive: FakeGoogleDriveAdapter,
) -> None:
    """Confirms the DI chain resolves credentials for the *authenticated*
    user on each request, not a stale or shared token."""
    _login(client, fake_google_oauth, sub="google-sub-a", email="a@example.com")
    client.get("/api/drive/folders")
    token_a = fake_google_drive.last_access_token

    _login(client, fake_google_oauth, sub="google-sub-b", email="b@example.com")
    client.get("/api/drive/folders")
    token_b = fake_google_drive.last_access_token

    assert token_a is not None
    assert token_b is not None
    assert token_a != token_b
