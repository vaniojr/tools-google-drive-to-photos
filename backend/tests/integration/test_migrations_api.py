import uuid
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.domain.entities import AppAlbum, MigrationItem
from app.infrastructure.database.repositories.album_repository import SqlAlchemyAlbumRepository
from app.infrastructure.database.repositories.migration_folder_repository import (
    SqlAlchemyMigrationFolderRepository,
)
from app.infrastructure.database.repositories.migration_item_repository import (
    SqlAlchemyMigrationItemRepository,
)
from app.infrastructure.database.repositories.migration_repository import (
    SqlAlchemyMigrationRepository,
)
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


def _advance_to_ready_for_confirmation(
    session_factory: sessionmaker[Session], *, migration_id: str, folder_ids: list[str]
) -> None:
    """Directly persists the outcome Phase 3's worker would eventually
    produce, so these Phase 4 API tests can focus on the dry-run/confirm/
    cancel contract without re-driving the (already separately tested)
    inventory worker through the test client."""
    session = session_factory()
    try:
        folder_repository = SqlAlchemyMigrationFolderRepository(session)
        item_repository = SqlAlchemyMigrationItemRepository(session)
        migration_repository = SqlAlchemyMigrationRepository(session)
        now = datetime.now(UTC)

        for folder_id in folder_ids:
            item_repository.create(
                MigrationItem(
                    id=str(uuid.uuid4()),
                    migration_folder_id=folder_id,
                    google_drive_file_id=f"file-{folder_id}",
                    file_name="a.jpg",
                    compatibility_status="supported_photo",
                    status="discovered",
                    attempt_count=0,
                    cleanup_attempt_count=0,
                    is_retryable=False,
                    size_bytes=1000,
                    created_at=now,
                    updated_at=now,
                )
            )
            folder = folder_repository.get_by_id(folder_id)
            assert folder is not None
            folder.complete_inventory(
                total_file_count=1,
                supported_file_count=1,
                unsupported_file_count=0,
                total_bytes=1000,
                now=now,
            )
            folder_repository.update(folder)

        migration = migration_repository.get_by_id(migration_id)
        assert migration is not None
        migration.apply_inventory_rollup(
            total_folder_count=len(folder_ids),
            total_file_count=len(folder_ids),
            supported_file_count=len(folder_ids),
            unsupported_file_count=0,
            total_bytes=1000 * len(folder_ids),
            now=now,
        )
        migration.mark_ready_for_confirmation(now)
        migration_repository.update(migration)
        session.commit()
    finally:
        session.close()


def test_create_migration_requires_authentication(client: TestClient) -> None:
    response = client.post(
        "/api/migrations", json={"folders": [{"driveFolderId": "f1", "name": "Japan"}]}
    )

    assert response.status_code == 401


def test_create_migration_persists_a_draft_and_queues_inventory(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter
) -> None:
    _login(client, fake_google_oauth)

    response = client.post(
        "/api/migrations",
        json={
            "folders": [
                {"driveFolderId": "drive-folder-1", "name": "Japan"},
                {"driveFolderId": "drive-folder-2", "name": "Brazil"},
            ]
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "inventory_queued"
    assert body["requestedFolderCount"] == 2
    assert {folder["sourceName"] for folder in body["folders"]} == {"Japan", "Brazil"}
    assert all(folder["status"] == "pending_inventory" for folder in body["folders"])


def test_create_migration_rejects_an_empty_folder_list(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter
) -> None:
    _login(client, fake_google_oauth)

    response = client.post("/api/migrations", json={"folders": []})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "MIGRATION_NO_FOLDERS_SELECTED"


def test_create_migration_rejects_a_duplicate_folder_in_the_same_request(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter
) -> None:
    _login(client, fake_google_oauth)

    response = client.post(
        "/api/migrations",
        json={
            "folders": [
                {"driveFolderId": "drive-folder-1", "name": "Japan"},
                {"driveFolderId": "drive-folder-1", "name": "Japan (again)"},
            ]
        },
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "MIGRATION_FOLDER_ALREADY_SELECTED"


def test_get_migration_requires_authentication(client: TestClient) -> None:
    response = client.get("/api/migrations/some-id")

    assert response.status_code == 401


def test_get_migration_returns_404_for_an_unknown_id(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter
) -> None:
    _login(client, fake_google_oauth)

    response = client.get("/api/migrations/does-not-exist")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "MIGRATION_NOT_FOUND"


def test_get_migration_returns_the_current_state(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter
) -> None:
    _login(client, fake_google_oauth)
    created = client.post(
        "/api/migrations", json={"folders": [{"driveFolderId": "drive-folder-1", "name": "Japan"}]}
    ).json()

    response = client.get(f"/api/migrations/{created['id']}")

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == created["id"]
    assert body["status"] == "inventory_queued"
    assert len(body["folders"]) == 1


def test_a_user_cannot_fetch_another_users_migration(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter
) -> None:
    _login(client, fake_google_oauth, sub="google-sub-a", email="a@example.com")
    created = client.post(
        "/api/migrations", json={"folders": [{"driveFolderId": "drive-folder-1", "name": "Japan"}]}
    ).json()

    _login(client, fake_google_oauth, sub="google-sub-b", email="b@example.com")
    response = client.get(f"/api/migrations/{created['id']}")

    assert response.status_code == 404


def test_generate_dry_run_requires_authentication(client: TestClient) -> None:
    response = client.post("/api/migrations/some-id/dry-run")

    assert response.status_code == 401


def test_generate_dry_run_rejects_a_migration_still_being_inventoried(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter
) -> None:
    _login(client, fake_google_oauth)
    created = client.post(
        "/api/migrations", json={"folders": [{"driveFolderId": "drive-folder-1", "name": "Japan"}]}
    ).json()

    response = client.post(f"/api/migrations/{created['id']}/dry-run")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "MIGRATION_NOT_READY_FOR_DRY_RUN"


def test_generate_dry_run_returns_planned_album_titles(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter, session_factory: sessionmaker
) -> None:
    _login(client, fake_google_oauth)
    created = client.post(
        "/api/migrations", json={"folders": [{"driveFolderId": "drive-folder-1", "name": "Japan"}]}
    ).json()
    _advance_to_ready_for_confirmation(
        session_factory, migration_id=created["id"], folder_ids=[created["folders"][0]["id"]]
    )

    response = client.post(f"/api/migrations/{created['id']}/dry-run")

    assert response.status_code == 200
    body = response.json()
    assert body["dryRun"]["version"] == 1
    assert body["confirmationVersion"] == 1
    assert body["dryRun"]["folders"][0]["targetAlbumTitle"] == "Japan"
    assert body["dryRun"]["folders"][0]["supportedPhotos"] == 1


def test_confirm_requires_the_current_dry_run_version(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter, session_factory: sessionmaker
) -> None:
    _login(client, fake_google_oauth)
    created = client.post(
        "/api/migrations", json={"folders": [{"driveFolderId": "drive-folder-1", "name": "Japan"}]}
    ).json()
    _advance_to_ready_for_confirmation(
        session_factory, migration_id=created["id"], folder_ids=[created["folders"][0]["id"]]
    )
    client.post(f"/api/migrations/{created['id']}/dry-run")

    response = client.post(
        f"/api/migrations/{created['id']}/confirm",
        json={"confirmationVersion": 999, "cleanupEnabled": True},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "MIGRATION_CONFIRMATION_VERSION_OUTDATED"


def test_confirm_queues_execution_and_records_cleanup_choice(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter, session_factory: sessionmaker
) -> None:
    """Phase 5: confirming immediately queues a `create_album` job for every
    folder with a planned album, moving the migration to `queued`."""
    _login(client, fake_google_oauth)
    created = client.post(
        "/api/migrations", json={"folders": [{"driveFolderId": "drive-folder-1", "name": "Japan"}]}
    ).json()
    _advance_to_ready_for_confirmation(
        session_factory, migration_id=created["id"], folder_ids=[created["folders"][0]["id"]]
    )
    client.post(f"/api/migrations/{created['id']}/dry-run")

    response = client.post(
        f"/api/migrations/{created['id']}/confirm",
        json={"confirmationVersion": 1, "cleanupEnabled": False},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "queued"
    assert body["isCleanupEnabled"] is False
    assert body["folders"][0]["status"] == "album_pending"
    assert body["folders"][0]["targetAlbumTitle"] == "Japan"


def test_cancel_requires_authentication(client: TestClient) -> None:
    response = client.post("/api/migrations/some-id/cancel")

    assert response.status_code == 401


def test_cancel_stops_a_migration_before_confirmation(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter
) -> None:
    _login(client, fake_google_oauth)
    created = client.post(
        "/api/migrations", json={"folders": [{"driveFolderId": "drive-folder-1", "name": "Japan"}]}
    ).json()

    response = client.post(f"/api/migrations/{created['id']}/cancel")

    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"


def test_cancel_of_a_confirmed_migration_with_no_active_jobs_finalizes_immediately(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter, session_factory: sessionmaker
) -> None:
    """07-roadmap.md Phase 8: cancelling a `queued` migration now requests
    cancellation rather than being rejected outright — and since no job
    has actually been claimed yet at this point, it finalizes to
    `cancelled` in the same request."""
    _login(client, fake_google_oauth)
    created = client.post(
        "/api/migrations", json={"folders": [{"driveFolderId": "drive-folder-1", "name": "Japan"}]}
    ).json()
    _advance_to_ready_for_confirmation(
        session_factory, migration_id=created["id"], folder_ids=[created["folders"][0]["id"]]
    )
    client.post(f"/api/migrations/{created['id']}/dry-run")
    client.post(
        f"/api/migrations/{created['id']}/confirm",
        json={"confirmationVersion": 1, "cleanupEnabled": True},
    )

    response = client.post(f"/api/migrations/{created['id']}/cancel")

    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"


def test_cancel_rejects_an_already_completed_migration(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter, session_factory: sessionmaker
) -> None:
    _login(client, fake_google_oauth)
    created = client.post(
        "/api/migrations", json={"folders": [{"driveFolderId": "drive-folder-1", "name": "Japan"}]}
    ).json()
    session = session_factory()
    try:
        migration_repository = SqlAlchemyMigrationRepository(session)
        migration = migration_repository.get_by_id(created["id"])
        assert migration is not None
        migration.complete_processing(outcome="completed", now=datetime.now(UTC))
        migration_repository.update(migration)
        session.commit()
    finally:
        session.close()

    response = client.post(f"/api/migrations/{created['id']}/cancel")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "MIGRATION_NOT_CANCELLABLE"


def _seed_failed_item(
    session_factory: sessionmaker[Session], *, migration_id: str, folder_id: str
) -> str:
    """07-roadmap.md Phase 8 test setup: directly persists a folder/item in
    the post-upload-failure state a real worker run would eventually
    produce, so these retry-endpoint tests don't need to re-drive the
    whole upload pipeline through the test client."""
    session = session_factory()
    try:
        now = datetime.now(UTC)
        item_repository = SqlAlchemyMigrationItemRepository(session)
        item = MigrationItem(
            id=str(uuid.uuid4()),
            migration_folder_id=folder_id,
            google_drive_file_id="file-1",
            file_name="a.jpg",
            compatibility_status="supported_photo",
            status="failed",
            attempt_count=5,
            cleanup_attempt_count=0,
            is_retryable=True,
            size_bytes=1000,
            last_error_code="DRIVE_DOWNLOAD_FAILED",
            last_error_message="boom",
            created_at=now,
            updated_at=now,
        )
        item_repository.create(item)

        migration_for_album = SqlAlchemyMigrationRepository(session).get_by_id(migration_id)
        assert migration_for_album is not None
        album_repository = SqlAlchemyAlbumRepository(session)
        album = AppAlbum(
            id=str(uuid.uuid4()),
            user_id=migration_for_album.user_id,
            google_photos_album_id="google-photos-album-1",
            title="Japan",
            media_item_count=0,
            status="active",
            created_at=now,
            updated_at=now,
        )
        album_repository.create(album)

        folder_repository = SqlAlchemyMigrationFolderRepository(session)
        folder = folder_repository.get_by_id(folder_id)
        assert folder is not None
        folder.complete_album_creation(album_id=album.id, album_title="Japan", now=now)
        folder_repository.update(folder)
        folder.complete_processing(outcome="partially_completed", now=now)
        folder_repository.update(folder)

        migration_repository = SqlAlchemyMigrationRepository(session)
        migration = migration_repository.get_by_id(migration_id)
        assert migration is not None
        migration.complete_processing(outcome="partially_completed", now=now)
        migration_repository.update(migration)
        session.commit()
        return item.id
    finally:
        session.close()


def test_retry_item_resets_it_and_returns_the_updated_item(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter, session_factory: sessionmaker
) -> None:
    _login(client, fake_google_oauth)
    created = client.post(
        "/api/migrations", json={"folders": [{"driveFolderId": "drive-folder-1", "name": "Japan"}]}
    ).json()
    folder_id = created["folders"][0]["id"]
    item_id = _seed_failed_item(session_factory, migration_id=created["id"], folder_id=folder_id)

    response = client.post(f"/api/migrations/{created['id']}/items/{item_id}/retry")

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == item_id
    assert body["status"] == "ready"


def test_retry_item_rejects_an_item_belonging_to_another_user(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter, session_factory: sessionmaker
) -> None:
    _login(client, fake_google_oauth, sub="google-sub-owner", email="owner@example.com")
    created = client.post(
        "/api/migrations", json={"folders": [{"driveFolderId": "drive-folder-1", "name": "Japan"}]}
    ).json()
    folder_id = created["folders"][0]["id"]
    item_id = _seed_failed_item(session_factory, migration_id=created["id"], folder_id=folder_id)

    _login(client, fake_google_oauth, sub="google-sub-attacker", email="attacker@example.com")
    response = client.post(f"/api/migrations/{created['id']}/items/{item_id}/retry")

    assert response.status_code == 404


def test_retry_folder_reschedules_its_eligible_items(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter, session_factory: sessionmaker
) -> None:
    _login(client, fake_google_oauth)
    created = client.post(
        "/api/migrations", json={"folders": [{"driveFolderId": "drive-folder-1", "name": "Japan"}]}
    ).json()
    folder_id = created["folders"][0]["id"]
    _seed_failed_item(session_factory, migration_id=created["id"], folder_id=folder_id)

    response = client.post(f"/api/migrations/{created['id']}/folders/{folder_id}/retry")

    assert response.status_code == 200
    folder = next(f for f in response.json()["folders"] if f["id"] == folder_id)
    assert folder["status"] == "processing"


def test_retry_migration_reschedules_every_eligible_folder(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter, session_factory: sessionmaker
) -> None:
    _login(client, fake_google_oauth)
    created = client.post(
        "/api/migrations", json={"folders": [{"driveFolderId": "drive-folder-1", "name": "Japan"}]}
    ).json()
    folder_id = created["folders"][0]["id"]
    _seed_failed_item(session_factory, migration_id=created["id"], folder_id=folder_id)

    response = client.post(f"/api/migrations/{created['id']}/retry")

    assert response.status_code == 200
    assert response.json()["status"] == "running"


def test_retry_migration_rejects_a_migration_with_nothing_eligible(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter
) -> None:
    _login(client, fake_google_oauth)
    created = client.post(
        "/api/migrations", json={"folders": [{"driveFolderId": "drive-folder-1", "name": "Japan"}]}
    ).json()

    response = client.post(f"/api/migrations/{created['id']}/retry")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "MIGRATION_NOT_RETRYABLE"


def test_list_migrations_requires_authentication(client: TestClient) -> None:
    response = client.get("/api/migrations")

    assert response.status_code == 401


def test_list_migrations_returns_the_users_migrations_newest_first(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter
) -> None:
    _login(client, fake_google_oauth)
    first = client.post(
        "/api/migrations", json={"folders": [{"driveFolderId": "drive-folder-1", "name": "Japan"}]}
    ).json()
    second = client.post(
        "/api/migrations",
        json={"folders": [{"driveFolderId": "drive-folder-2", "name": "Brazil"}]},
    ).json()

    response = client.get("/api/migrations")

    assert response.status_code == 200
    body = response.json()
    assert body["totalCount"] == 2
    assert [migration["id"] for migration in body["migrations"]] == [second["id"], first["id"]]


def test_list_migrations_never_returns_another_users_migrations(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter
) -> None:
    _login(client, fake_google_oauth, sub="google-sub-a", email="a@example.com")
    client.post(
        "/api/migrations", json={"folders": [{"driveFolderId": "drive-folder-1", "name": "Japan"}]}
    )

    _login(client, fake_google_oauth, sub="google-sub-b", email="b@example.com")
    response = client.get("/api/migrations")

    assert response.status_code == 200
    assert response.json() == {"migrations": [], "totalCount": 0}


def test_review_items_requires_authentication(client: TestClient) -> None:
    response = client.get("/api/migrations/some-id/review-items?kind=errors")

    assert response.status_code == 401


def test_review_items_lists_failed_items_across_folders(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter, session_factory: sessionmaker
) -> None:
    _login(client, fake_google_oauth)
    created = client.post(
        "/api/migrations", json={"folders": [{"driveFolderId": "drive-folder-1", "name": "Japan"}]}
    ).json()
    folder_id = created["folders"][0]["id"]
    _seed_failed_item(session_factory, migration_id=created["id"], folder_id=folder_id)

    response = client.get(f"/api/migrations/{created['id']}/review-items?kind=errors")

    assert response.status_code == 200
    body = response.json()
    assert body["totalCount"] == 1
    assert body["items"][0]["fileName"] == "a.jpg"
    assert body["items"][0]["migrationFolderId"] == folder_id
    assert body["items"][0]["folderSourceName"] == "Japan"


def test_review_items_rejects_an_unknown_kind(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter
) -> None:
    _login(client, fake_google_oauth)
    created = client.post(
        "/api/migrations", json={"folders": [{"driveFolderId": "drive-folder-1", "name": "Japan"}]}
    ).json()

    response = client.get(f"/api/migrations/{created['id']}/review-items?kind=bogus")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_REVIEW_ITEM_KIND"


def test_audit_timeline_requires_authentication(client: TestClient) -> None:
    response = client.get("/api/migrations/some-id/audit-timeline")

    assert response.status_code == 401


def test_audit_timeline_returns_events_recorded_for_the_migration(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter
) -> None:
    _login(client, fake_google_oauth)
    created = client.post(
        "/api/migrations", json={"folders": [{"driveFolderId": "drive-folder-1", "name": "Japan"}]}
    ).json()

    client.post(f"/api/migrations/{created['id']}/cancel")
    response = client.get(f"/api/migrations/{created['id']}/audit-timeline")

    assert response.status_code == 200
    body = response.json()
    assert body["totalCount"] == 1
    assert body["events"][0]["eventType"] == "migration_cancel_requested"


def test_audit_timeline_returns_404_for_another_users_migration(
    client: TestClient, fake_google_oauth: FakeGoogleOAuthAdapter
) -> None:
    _login(client, fake_google_oauth, sub="google-sub-owner", email="owner@example.com")
    created = client.post(
        "/api/migrations", json={"folders": [{"driveFolderId": "drive-folder-1", "name": "Japan"}]}
    ).json()

    _login(client, fake_google_oauth, sub="google-sub-attacker", email="attacker@example.com")
    response = client.get(f"/api/migrations/{created['id']}/audit-timeline")

    assert response.status_code == 404
