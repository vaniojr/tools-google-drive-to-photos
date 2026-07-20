import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy.orm import Session

from app.application.use_cases.recalculate_upload_progress import RecalculateUploadProgressUseCase
from app.domain.entities import Migration, MigrationFolder, MigrationItem, User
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
from tests.support import FakeClock

CLEANUP_DRIVE_FOLDER_JOB_TYPE = "cleanup_drive_folder"

pytestmark = pytest.mark.unit

NOW = datetime(2026, 1, 1, tzinfo=UTC)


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
    db_session.commit()
    return user_id


def _seed_migration_with_folders(
    db_session: Session,
    user_id: str,
    *,
    folder_count: int = 1,
    cleanup_enabled: bool = True,
) -> tuple[Migration, list[MigrationFolder]]:
    migration = Migration(
        id=str(uuid.uuid4()),
        user_id=user_id,
        status="running",
        requested_folder_count=folder_count,
        total_folder_count=folder_count,
        total_file_count=0,
        supported_file_count=0,
        unsupported_file_count=0,
        completed_file_count=0,
        failed_file_count=0,
        cleanup_failed_count=0,
        total_bytes=0,
        processed_bytes=0,
        is_cleanup_enabled=cleanup_enabled,
        created_at=NOW,
        updated_at=NOW,
    )
    SqlAlchemyMigrationRepository(db_session).create(migration)

    folders = []
    for index in range(folder_count):
        folder = MigrationFolder(
            id=str(uuid.uuid4()),
            migration_id=migration.id,
            google_drive_folder_id=f"drive-folder-{index}",
            source_name=f"Folder {index}",
            status="processing",
            total_file_count=0,
            supported_file_count=0,
            unsupported_file_count=0,
            completed_file_count=0,
            failed_file_count=0,
            total_bytes=0,
            created_at=NOW,
            updated_at=NOW,
        )
        SqlAlchemyMigrationFolderRepository(db_session).create(folder)
        folders.append(folder)
    db_session.commit()
    return migration, folders


def _add_item(db_session: Session, folder_id: str, *, status: str) -> MigrationItem:
    item = MigrationItem(
        id=str(uuid.uuid4()),
        migration_folder_id=folder_id,
        google_drive_file_id=str(uuid.uuid4()),
        file_name="a.jpg",
        compatibility_status="supported_photo" if status != "unsupported" else "file_too_large",
        status=status,
        attempt_count=1,
        cleanup_attempt_count=0,
        is_retryable=False,
        size_bytes=100,
        created_at=NOW,
        updated_at=NOW,
    )
    SqlAlchemyMigrationItemRepository(db_session).create(item)
    db_session.commit()
    return item


def _make_use_case(db_session: Session) -> RecalculateUploadProgressUseCase:
    return RecalculateUploadProgressUseCase(
        migration_repository=SqlAlchemyMigrationRepository(db_session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(db_session),
        migration_item_repository=SqlAlchemyMigrationItemRepository(db_session),
        job_repository=SqlAlchemyJobRepository(db_session),
        application_settings_repository=SqlAlchemyApplicationSettingsRepository(db_session),
        default_max_attempts=5,
        clock=FakeClock(NOW),
    )


def test_folder_stays_processing_while_an_item_is_still_in_flight(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    _migration, (folder,) = _seed_migration_with_folders(db_session, user_id)
    _add_item(db_session, folder.id, status="completed")
    _add_item(db_session, folder.id, status="downloading")

    _make_use_case(db_session).execute(migration_folder_id=folder.id)

    stored = SqlAlchemyMigrationFolderRepository(db_session).get_by_id(folder.id)
    assert stored is not None
    assert stored.status == "processing"


def test_folder_becomes_completed_when_every_item_reaches_completed(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    _migration, (folder,) = _seed_migration_with_folders(db_session, user_id)
    _add_item(db_session, folder.id, status="completed")
    _add_item(db_session, folder.id, status="completed")

    _make_use_case(db_session).execute(migration_folder_id=folder.id)

    stored = SqlAlchemyMigrationFolderRepository(db_session).get_by_id(folder.id)
    assert stored is not None
    assert stored.status == "completed"
    assert stored.completed_file_count == 2


@pytest.mark.parametrize(
    "extra_item_status", ["unsupported", "failed", "uploaded_cleanup_failed", "cancelled"]
)
def test_folder_becomes_partially_completed_with_any_non_clean_terminal_item(
    db_session: Session, extra_item_status: str
) -> None:
    user_id = _seed_user(db_session)
    _migration, (folder,) = _seed_migration_with_folders(db_session, user_id)
    _add_item(db_session, folder.id, status="completed")
    _add_item(db_session, folder.id, status=extra_item_status)

    _make_use_case(db_session).execute(migration_folder_id=folder.id)

    stored = SqlAlchemyMigrationFolderRepository(db_session).get_by_id(folder.id)
    assert stored is not None
    assert stored.status == "partially_completed"


def test_migration_becomes_completed_once_every_folder_completes(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    migration, (folder_a, folder_b) = _seed_migration_with_folders(
        db_session, user_id, folder_count=2
    )
    _add_item(db_session, folder_a.id, status="completed")
    _add_item(db_session, folder_b.id, status="completed")

    use_case = _make_use_case(db_session)
    use_case.execute(migration_folder_id=folder_a.id)
    use_case.execute(migration_folder_id=folder_b.id)

    stored = SqlAlchemyMigrationRepository(db_session).get_by_id(migration.id)
    assert stored is not None
    assert stored.status == "completed"
    assert stored.completed_at is not None


def test_migration_becomes_partially_completed_if_any_folder_is(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    migration, (folder_a, folder_b) = _seed_migration_with_folders(
        db_session, user_id, folder_count=2
    )
    _add_item(db_session, folder_a.id, status="completed")
    _add_item(db_session, folder_b.id, status="failed")

    use_case = _make_use_case(db_session)
    use_case.execute(migration_folder_id=folder_a.id)
    use_case.execute(migration_folder_id=folder_b.id)

    stored = SqlAlchemyMigrationRepository(db_session).get_by_id(migration.id)
    assert stored is not None
    assert stored.status == "partially_completed"


def test_cleanup_failed_count_is_summed_across_all_folders(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    migration, (folder_a, folder_b) = _seed_migration_with_folders(
        db_session, user_id, folder_count=2
    )
    _add_item(db_session, folder_a.id, status="uploaded_cleanup_failed")
    _add_item(db_session, folder_b.id, status="uploaded_cleanup_failed")

    use_case = _make_use_case(db_session)
    use_case.execute(migration_folder_id=folder_a.id)
    use_case.execute(migration_folder_id=folder_b.id)

    stored = SqlAlchemyMigrationRepository(db_session).get_by_id(migration.id)
    assert stored is not None
    assert stored.cleanup_failed_count == 2


def test_completed_file_count_does_not_regress_as_an_item_moves_into_cleanup(
    db_session: Session,
) -> None:
    """`completed_file_count` must count every item whose media is safely
    in Google Photos, not just `status == "uploaded"` — otherwise it would
    visibly drop as items progress into the Phase 7 cleanup steps."""
    user_id = _seed_user(db_session)
    _migration, (folder,) = _seed_migration_with_folders(db_session, user_id)
    _add_item(db_session, folder.id, status="uploaded")
    _add_item(db_session, folder.id, status="trashing_source")
    _add_item(db_session, folder.id, status="completed")
    _add_item(db_session, folder.id, status="uploaded_cleanup_failed")

    _make_use_case(db_session).execute(migration_folder_id=folder.id)

    stored = SqlAlchemyMigrationFolderRepository(db_session).get_by_id(folder.id)
    assert stored is not None
    assert stored.completed_file_count == 4


def test_queues_a_folder_cleanup_job_when_the_folder_completes_cleanly(
    db_session: Session,
) -> None:
    user_id = _seed_user(db_session)
    _migration, (folder,) = _seed_migration_with_folders(db_session, user_id, cleanup_enabled=True)
    _add_item(db_session, folder.id, status="completed")

    _make_use_case(db_session).execute(migration_folder_id=folder.id)

    job = SqlAlchemyJobRepository(db_session).claim_next(
        worker_id="test", now=NOW, lease_seconds=120
    )
    assert job is not None
    assert job.job_type == CLEANUP_DRIVE_FOLDER_JOB_TYPE
    assert job.migration_folder_id == folder.id


def test_does_not_queue_a_folder_cleanup_job_when_partially_completed(
    db_session: Session,
) -> None:
    user_id = _seed_user(db_session)
    _migration, (folder,) = _seed_migration_with_folders(db_session, user_id, cleanup_enabled=True)
    _add_item(db_session, folder.id, status="completed")
    _add_item(db_session, folder.id, status="unsupported")

    _make_use_case(db_session).execute(migration_folder_id=folder.id)

    job = SqlAlchemyJobRepository(db_session).claim_next(
        worker_id="test", now=NOW, lease_seconds=120
    )
    assert job is None


def test_does_not_queue_a_folder_cleanup_job_when_cleanup_is_disabled(
    db_session: Session,
) -> None:
    user_id = _seed_user(db_session)
    _migration, (folder,) = _seed_migration_with_folders(db_session, user_id, cleanup_enabled=False)
    _add_item(db_session, folder.id, status="completed")

    _make_use_case(db_session).execute(migration_folder_id=folder.id)

    job = SqlAlchemyJobRepository(db_session).claim_next(
        worker_id="test", now=NOW, lease_seconds=120
    )
    assert job is None
