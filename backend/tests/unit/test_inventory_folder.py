import asyncio
import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy.orm import Session

from app.application.use_cases.create_migration_draft import (
    CreateMigrationDraftUseCase,
    SelectedFolder,
)
from app.application.use_cases.inventory_folder import InventoryFolderUseCase
from app.domain.entities import ApplicationSettings, Migration, User
from app.infrastructure.database.repositories.application_settings_repository import (
    SqlAlchemyApplicationSettingsRepository,
)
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
from app.infrastructure.database.repositories.user_repository import SqlAlchemyUserRepository
from app.integrations.google.fake_drive_adapter import FakeGoogleDriveAdapter
from tests.support import FakeClock

pytestmark = pytest.mark.unit

NOW = datetime(2026, 1, 1, tzinfo=UTC)


class _FakeTokenService:
    async def get_valid_access_token(self, user_id: str) -> str:
        return "fake-access-token"


def _seed_user(db_session: Session) -> str:
    user_id = str(uuid.uuid4())
    SqlAlchemyUserRepository(db_session).create(
        User(
            id=user_id,
            google_subject=f"google-sub-{user_id}",
            email=f"{user_id}@example.com",
            display_name=None,
            profile_image_url=None,
            is_active=True,
            last_login_at=NOW,
            created_at=NOW,
            updated_at=NOW,
        )
    )
    SqlAlchemyApplicationSettingsRepository(db_session).create(
        ApplicationSettings(
            id=str(uuid.uuid4()),
            user_id=user_id,
            delete_after_upload=True,
            upload_concurrency=2,
            max_retry_attempts=5,
            language="pt",
            timezone=None,
            created_at=NOW,
            updated_at=NOW,
        )
    )
    db_session.commit()
    return user_id


def _create_draft(db_session: Session, user_id: str, folder_names: dict[str, str]) -> Migration:
    """`folder_names` maps google_drive_folder_id -> display name."""
    use_case = CreateMigrationDraftUseCase(
        migration_repository=SqlAlchemyMigrationRepository(db_session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(db_session),
        job_repository=SqlAlchemyJobRepository(db_session),
        application_settings_repository=SqlAlchemyApplicationSettingsRepository(db_session),
        clock=FakeClock(NOW),
        default_max_attempts=5,
    )
    migration = use_case.execute(
        user_id=user_id,
        selected_folders=[
            SelectedFolder(drive_folder_id=drive_id, name=name)
            for drive_id, name in folder_names.items()
        ],
    )
    db_session.commit()
    return migration


def _make_use_case(db_session: Session, drive: FakeGoogleDriveAdapter) -> InventoryFolderUseCase:
    return InventoryFolderUseCase(
        migration_repository=SqlAlchemyMigrationRepository(db_session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(db_session),
        migration_item_repository=SqlAlchemyMigrationItemRepository(db_session),
        drive_port=drive,
        token_service=_FakeTokenService(),
        clock=FakeClock(NOW),
    )


def _run_inventory(db_session: Session, drive: FakeGoogleDriveAdapter, folder_id: str) -> None:
    use_case = _make_use_case(db_session, drive)
    asyncio.run(use_case.execute(migration_folder_id=folder_id))
    db_session.commit()


def test_only_inventories_files_directly_inside_the_selected_folder(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    migration = _create_draft(db_session, user_id, {"drive-folder-1": "Japan"})
    folder = SqlAlchemyMigrationFolderRepository(db_session).list_by_migration_id(migration.id)[0]

    drive = FakeGoogleDriveAdapter()
    drive.add_file(id="file-1", name="a.jpg", parent_id="drive-folder-1")
    drive.add_file(id="file-2", name="b.jpg", parent_id="drive-other-folder")

    _run_inventory(db_session, drive, folder.id)

    items = SqlAlchemyMigrationItemRepository(db_session).list_by_folder_id(folder.id)
    assert [item.google_drive_file_id for item in items] == ["file-1"]


def test_classifies_and_persists_supported_and_unsupported_files(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    migration = _create_draft(db_session, user_id, {"drive-folder-1": "Japan"})
    folder = SqlAlchemyMigrationFolderRepository(db_session).list_by_migration_id(migration.id)[0]

    drive = FakeGoogleDriveAdapter()
    drive.add_file(id="photo", name="a.jpg", parent_id="drive-folder-1", mime_type="image/jpeg")
    drive.add_file(id="doc", name="notes.txt", parent_id="drive-folder-1", mime_type="text/plain")

    _run_inventory(db_session, drive, folder.id)

    items = {
        item.google_drive_file_id: item
        for item in SqlAlchemyMigrationItemRepository(db_session).list_by_folder_id(folder.id)
    }
    assert items["photo"].compatibility_status == "supported_photo"
    assert items["photo"].status == "discovered"
    assert items["doc"].compatibility_status == "unsupported_extension"
    assert items["doc"].status == "unsupported"


def test_marks_the_folder_no_supported_media_when_nothing_is_supported(
    db_session: Session,
) -> None:
    user_id = _seed_user(db_session)
    migration = _create_draft(db_session, user_id, {"drive-folder-1": "Docs"})
    folder = SqlAlchemyMigrationFolderRepository(db_session).list_by_migration_id(migration.id)[0]

    drive = FakeGoogleDriveAdapter()
    drive.add_file(id="doc", name="notes.txt", parent_id="drive-folder-1", mime_type="text/plain")

    _run_inventory(db_session, drive, folder.id)

    updated = SqlAlchemyMigrationFolderRepository(db_session).get_by_id(folder.id)
    assert updated is not None
    assert updated.status == "no_supported_media"
    assert updated.total_file_count == 1
    assert updated.supported_file_count == 0


def test_marks_the_folder_inventory_completed_when_some_files_are_supported(
    db_session: Session,
) -> None:
    user_id = _seed_user(db_session)
    migration = _create_draft(db_session, user_id, {"drive-folder-1": "Japan"})
    folder = SqlAlchemyMigrationFolderRepository(db_session).list_by_migration_id(migration.id)[0]

    drive = FakeGoogleDriveAdapter()
    drive.add_file(id="photo", name="a.jpg", parent_id="drive-folder-1", size_bytes=2048)

    _run_inventory(db_session, drive, folder.id)

    updated = SqlAlchemyMigrationFolderRepository(db_session).get_by_id(folder.id)
    assert updated is not None
    assert updated.status == "inventory_completed"
    assert updated.supported_file_count == 1
    assert updated.total_bytes == 2048


def test_paginates_through_every_page_of_results(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    migration = _create_draft(db_session, user_id, {"drive-folder-1": "Japan"})
    folder = SqlAlchemyMigrationFolderRepository(db_session).list_by_migration_id(migration.id)[0]

    drive = FakeGoogleDriveAdapter()
    drive.page_size = 1
    drive.add_file(id="file-1", name="a.jpg", parent_id="drive-folder-1")
    drive.add_file(id="file-2", name="b.jpg", parent_id="drive-folder-1")
    drive.add_file(id="file-3", name="c.jpg", parent_id="drive-folder-1")

    _run_inventory(db_session, drive, folder.id)

    items = SqlAlchemyMigrationItemRepository(db_session).list_by_folder_id(folder.id)
    assert {item.google_drive_file_id for item in items} == {"file-1", "file-2", "file-3"}


def test_rerunning_inventory_does_not_create_duplicate_items(db_session: Session) -> None:
    """Simulates a worker restart / retry re-running the same folder — must
    upsert, not duplicate (10-coding-standards.md SS13.4 idempotency)."""
    user_id = _seed_user(db_session)
    migration = _create_draft(db_session, user_id, {"drive-folder-1": "Japan"})
    folder = SqlAlchemyMigrationFolderRepository(db_session).list_by_migration_id(migration.id)[0]

    drive = FakeGoogleDriveAdapter()
    drive.add_file(id="file-1", name="a.jpg", parent_id="drive-folder-1")

    _run_inventory(db_session, drive, folder.id)
    _run_inventory(db_session, drive, folder.id)

    items = SqlAlchemyMigrationItemRepository(db_session).list_by_folder_id(folder.id)
    assert len(items) == 1


def test_starts_migration_inventory_when_the_first_folder_begins_processing(
    db_session: Session,
) -> None:
    user_id = _seed_user(db_session)
    migration = _create_draft(db_session, user_id, {"drive-folder-1": "Japan"})
    folder = SqlAlchemyMigrationFolderRepository(db_session).list_by_migration_id(migration.id)[0]

    _run_inventory(db_session, FakeGoogleDriveAdapter(), folder.id)

    updated = SqlAlchemyMigrationRepository(db_session).get_by_id(migration.id)
    assert updated is not None
    assert updated.started_at is not None


def test_migration_stays_running_until_every_folder_finishes(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    migration = _create_draft(
        db_session, user_id, {"drive-folder-1": "Japan", "drive-folder-2": "Brazil"}
    )
    folders = SqlAlchemyMigrationFolderRepository(db_session).list_by_migration_id(migration.id)

    drive = FakeGoogleDriveAdapter()
    _run_inventory(db_session, drive, folders[0].id)

    updated = SqlAlchemyMigrationRepository(db_session).get_by_id(migration.id)
    assert updated is not None
    assert updated.status == "inventory_running"


def test_migration_becomes_ready_for_confirmation_once_all_folders_finish(
    db_session: Session,
) -> None:
    user_id = _seed_user(db_session)
    migration = _create_draft(
        db_session, user_id, {"drive-folder-1": "Japan", "drive-folder-2": "Brazil"}
    )
    folders = SqlAlchemyMigrationFolderRepository(db_session).list_by_migration_id(migration.id)

    drive = FakeGoogleDriveAdapter()
    drive.add_file(id="file-1", name="a.jpg", parent_id="drive-folder-1", size_bytes=1000)
    drive.add_file(id="file-2", name="b.jpg", parent_id="drive-folder-2", size_bytes=2000)

    _run_inventory(db_session, drive, folders[0].id)
    _run_inventory(db_session, drive, folders[1].id)

    updated = SqlAlchemyMigrationRepository(db_session).get_by_id(migration.id)
    assert updated is not None
    assert updated.status == "ready_for_confirmation"
    assert updated.total_folder_count == 2
    assert updated.total_file_count == 2
    assert updated.supported_file_count == 2
    assert updated.total_bytes == 3000


def test_a_migration_cancelled_mid_inventory_is_not_overwritten_once_the_last_folder_finishes(
    db_session: Session,
) -> None:
    """Regression test (found while building Phase 4's cancellation): if the
    user cancels a migration while one of its folders is still being
    inventoried, that folder finishing later must not flip the migration
    back to `ready_for_confirmation`."""
    user_id = _seed_user(db_session)
    migration = _create_draft(
        db_session, user_id, {"drive-folder-1": "Japan", "drive-folder-2": "Brazil"}
    )
    folders = SqlAlchemyMigrationFolderRepository(db_session).list_by_migration_id(migration.id)
    migration_repository = SqlAlchemyMigrationRepository(db_session)

    drive = FakeGoogleDriveAdapter()
    _run_inventory(db_session, drive, folders[0].id)

    # The user cancels while folder 2's inventory job has not run yet.
    still_running = migration_repository.get_by_id(migration.id)
    assert still_running is not None
    still_running.cancel(NOW)
    migration_repository.update(still_running)
    db_session.commit()

    # Folder 2's inventory job finally runs and finishes.
    _run_inventory(db_session, drive, folders[1].id)

    updated = migration_repository.get_by_id(migration.id)
    assert updated is not None
    assert updated.status == "cancelled"
