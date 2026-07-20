from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.application.use_cases.generate_export import GenerateExportUseCase
from app.infrastructure.database.repositories.audit_event_repository import (
    SqlAlchemyAuditEventRepository,
)
from app.infrastructure.database.repositories.export_repository import SqlAlchemyExportRepository
from app.infrastructure.database.repositories.job_repository import SqlAlchemyJobRepository
from app.infrastructure.database.repositories.migration_folder_repository import (
    SqlAlchemyMigrationFolderRepository,
)
from app.infrastructure.database.repositories.migration_item_repository import (
    SqlAlchemyMigrationItemRepository,
)
from app.infrastructure.database.repositories.migration_repository import (
    SqlAlchemyMigrationRepository,
)
from app.infrastructure.storage.export_storage import ExportStorageManager
from app.integrations.google.fake_oauth_adapter import FakeGoogleOAuthAdapter
from tests.support import FakeClock

pytestmark = pytest.mark.integration

NOW = datetime(2026, 1, 1, tzinfo=UTC)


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


def _run_generate_export_job(
    session_factory: sessionmaker[Session], *, export_id: str, tmp_path: str
) -> None:
    """Directly runs the CSV generation the worker would eventually pick
    up, so these API-level tests can exercise the download endpoint
    without driving the whole async worker loop through the test
    client."""
    session = session_factory()
    try:
        use_case = GenerateExportUseCase(
            export_repository=SqlAlchemyExportRepository(session),
            migration_repository=SqlAlchemyMigrationRepository(session),
            migration_folder_repository=SqlAlchemyMigrationFolderRepository(session),
            migration_item_repository=SqlAlchemyMigrationItemRepository(session),
            audit_event_repository=SqlAlchemyAuditEventRepository(session),
            job_repository=SqlAlchemyJobRepository(session),
            export_storage=ExportStorageManager(base_dir=tmp_path),
            clock=FakeClock(NOW),
            export_ttl_hours=24,
        )
        use_case.execute(export_id=export_id)
        session.commit()
    finally:
        session.close()


def test_request_export_requires_authentication(client: TestClient) -> None:
    response = client.post(
        "/api/migrations/some-id/exports", json={"exportType": "failed_items_csv"}
    )

    assert response.status_code == 401


def test_request_export_creates_a_pending_export(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter
) -> None:
    _login(client, fake_google_oauth)
    created = client.post(
        "/api/migrations", json={"folders": [{"driveFolderId": "drive-folder-1", "name": "Japan"}]}
    ).json()

    response = client.post(
        f"/api/migrations/{created['id']}/exports", json={"exportType": "failed_items_csv"}
    )

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "pending"
    assert body["exportType"] == "failed_items_csv"
    assert body["migrationId"] == created["id"]


def test_request_export_rejects_an_unknown_export_type(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter
) -> None:
    _login(client, fake_google_oauth)
    created = client.post(
        "/api/migrations", json={"folders": [{"driveFolderId": "drive-folder-1", "name": "Japan"}]}
    ).json()

    response = client.post(
        f"/api/migrations/{created['id']}/exports", json={"exportType": "bogus_csv"}
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_EXPORT_TYPE"


def test_list_exports_returns_every_export_for_the_migration(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter
) -> None:
    _login(client, fake_google_oauth)
    created = client.post(
        "/api/migrations", json={"folders": [{"driveFolderId": "drive-folder-1", "name": "Japan"}]}
    ).json()
    client.post(f"/api/migrations/{created['id']}/exports", json={"exportType": "failed_items_csv"})
    client.post(
        f"/api/migrations/{created['id']}/exports", json={"exportType": "migration_summary_csv"}
    )

    response = client.get(f"/api/migrations/{created['id']}/exports")

    assert response.status_code == 200
    body = response.json()
    assert len(body) == 2
    assert {export["exportType"] for export in body} == {
        "failed_items_csv",
        "migration_summary_csv",
    }


def test_download_rejects_an_export_that_is_not_ready(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter
) -> None:
    _login(client, fake_google_oauth)
    created = client.post(
        "/api/migrations", json={"folders": [{"driveFolderId": "drive-folder-1", "name": "Japan"}]}
    ).json()
    export = client.post(
        f"/api/migrations/{created['id']}/exports", json={"exportType": "failed_items_csv"}
    ).json()

    response = client.get(f"/api/migrations/{created['id']}/exports/{export['id']}/download")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "EXPORT_NOT_READY"


def test_download_returns_the_generated_csv_once_ready(
    client: TestClient,
    fake_google_oauth: FakeGoogleOAuthAdapter,
    session_factory: sessionmaker[Session],
    tmp_path: Path,
) -> None:
    _login(client, fake_google_oauth)
    created = client.post(
        "/api/migrations", json={"folders": [{"driveFolderId": "drive-folder-1", "name": "Japan"}]}
    ).json()
    export = client.post(
        f"/api/migrations/{created['id']}/exports", json={"exportType": "migration_summary_csv"}
    ).json()
    _run_generate_export_job(session_factory, export_id=export["id"], tmp_path=str(tmp_path))

    response = client.get(f"/api/migrations/{created['id']}/exports/{export['id']}/download")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "folder_name" in response.text


def test_download_rejects_another_users_export(
    client: TestClient,
    fake_google_oauth: FakeGoogleOAuthAdapter,
    session_factory: sessionmaker[Session],
    tmp_path: Path,
) -> None:
    _login(client, fake_google_oauth, sub="google-sub-owner", email="owner@example.com")
    created = client.post(
        "/api/migrations", json={"folders": [{"driveFolderId": "drive-folder-1", "name": "Japan"}]}
    ).json()
    export = client.post(
        f"/api/migrations/{created['id']}/exports", json={"exportType": "migration_summary_csv"}
    ).json()
    _run_generate_export_job(session_factory, export_id=export["id"], tmp_path=str(tmp_path))

    _login(client, fake_google_oauth, sub="google-sub-attacker", email="attacker@example.com")
    response = client.get(f"/api/migrations/{created['id']}/exports/{export['id']}/download")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "EXPORT_NOT_FOUND"


def test_request_export_returns_404_for_another_users_migration(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter
) -> None:
    _login(client, fake_google_oauth, sub="google-sub-owner", email="owner@example.com")
    created = client.post(
        "/api/migrations", json={"folders": [{"driveFolderId": "drive-folder-1", "name": "Japan"}]}
    ).json()

    _login(client, fake_google_oauth, sub="google-sub-attacker", email="attacker@example.com")
    response = client.post(
        f"/api/migrations/{created['id']}/exports", json={"exportType": "failed_items_csv"}
    )

    assert response.status_code == 404
