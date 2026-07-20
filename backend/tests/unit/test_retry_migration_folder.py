import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy.orm import Session

from app.application.use_cases.retry_migration_folder import RetryMigrationFolderUseCase
from app.application.use_cases.retry_migration_item import RetryMigrationItemUseCase
from app.domain.entities import AppAlbum, Migration, MigrationFolder, MigrationItem, User
from app.domain.errors import ConflictError
from app.infrastructure.database.repositories.album_repository import SqlAlchemyAlbumRepository
from app.infrastructure.database.repositories.application_settings_repository import (
    SqlAlchemyApplicationSettingsRepository,
)
from app.infrastructure.database.repositories.audit_event_repository import (
    SqlAlchemyAuditEventRepository,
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


def _seed_album(db_session: Session, user_id: str) -> str:
    album = AppAlbum(
        id=str(uuid.uuid4()),
        user_id=user_id,
        google_photos_album_id="google-photos-album-1",
        title="Japan",
        media_item_count=0,
        status="active",
        created_at=NOW,
        updated_at=NOW,
    )
    SqlAlchemyAlbumRepository(db_session).create(album)
    db_session.commit()
    return album.id


def _seed_migration_and_folder(
    db_session: Session,
    user_id: str,
    *,
    folder_status: str,
    target_album_id: str | None,
    target_album_title: str | None = "Japan",
    migration_status: str = "partially_completed",
) -> tuple[Migration, MigrationFolder]:
    migration = Migration(
        id=str(uuid.uuid4()),
        user_id=user_id,
        status=migration_status,
        requested_folder_count=1,
        total_folder_count=1,
        total_file_count=1,
        supported_file_count=1,
        unsupported_file_count=0,
        completed_file_count=0,
        failed_file_count=1,
        cleanup_failed_count=0,
        total_bytes=0,
        processed_bytes=0,
        is_cleanup_enabled=True,
        created_at=NOW,
        updated_at=NOW,
    )
    SqlAlchemyMigrationRepository(db_session).create(migration)

    folder = MigrationFolder(
        id=str(uuid.uuid4()),
        migration_id=migration.id,
        google_drive_folder_id="drive-folder-1",
        source_name="Japan",
        status=folder_status,
        target_album_id=target_album_id,
        target_album_title=target_album_title,
        total_file_count=1,
        supported_file_count=1,
        unsupported_file_count=0,
        completed_file_count=0,
        failed_file_count=1,
        total_bytes=0,
        created_at=NOW,
        updated_at=NOW,
    )
    SqlAlchemyMigrationFolderRepository(db_session).create(folder)
    db_session.commit()
    return migration, folder


def _add_item(db_session: Session, folder_id: str, *, status: str) -> MigrationItem:
    item = MigrationItem(
        id=str(uuid.uuid4()),
        migration_folder_id=folder_id,
        google_drive_file_id=str(uuid.uuid4()),
        file_name="a.jpg",
        compatibility_status="supported_photo",
        status=status,
        attempt_count=5,
        cleanup_attempt_count=0,
        is_retryable=status in {"failed", "uploaded_cleanup_failed"},
        size_bytes=100,
        created_at=NOW,
        updated_at=NOW,
    )
    SqlAlchemyMigrationItemRepository(db_session).create(item)
    db_session.commit()
    return item


def _make_use_case(db_session: Session) -> RetryMigrationFolderUseCase:
    retry_item = RetryMigrationItemUseCase(
        migration_repository=SqlAlchemyMigrationRepository(db_session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(db_session),
        migration_item_repository=SqlAlchemyMigrationItemRepository(db_session),
        job_repository=SqlAlchemyJobRepository(db_session),
        audit_event_repository=SqlAlchemyAuditEventRepository(db_session),
        application_settings_repository=SqlAlchemyApplicationSettingsRepository(db_session),
        default_max_attempts=5,
        clock=FakeClock(NOW),
    )
    return RetryMigrationFolderUseCase(
        migration_repository=SqlAlchemyMigrationRepository(db_session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(db_session),
        migration_item_repository=SqlAlchemyMigrationItemRepository(db_session),
        job_repository=SqlAlchemyJobRepository(db_session),
        audit_event_repository=SqlAlchemyAuditEventRepository(db_session),
        application_settings_repository=SqlAlchemyApplicationSettingsRepository(db_session),
        retry_migration_item_use_case=retry_item,
        default_max_attempts=5,
        clock=FakeClock(NOW),
    )


def test_retries_all_eligible_items_and_leaves_completed_ones_untouched(
    db_session: Session,
) -> None:
    user_id = _seed_user(db_session)
    album_id = _seed_album(db_session, user_id)
    migration, folder = _seed_migration_and_folder(
        db_session, user_id, folder_status="partially_completed", target_album_id=album_id
    )
    failed_item = _add_item(db_session, folder.id, status="failed")
    completed_item = _add_item(db_session, folder.id, status="completed")
    use_case = _make_use_case(db_session)

    use_case.execute(migration_id=migration.id, migration_folder_id=folder.id, user_id=user_id)
    db_session.commit()

    stored_failed = SqlAlchemyMigrationItemRepository(db_session).get_by_id(failed_item.id)
    assert stored_failed is not None
    assert stored_failed.status == "ready"
    stored_completed = SqlAlchemyMigrationItemRepository(db_session).get_by_id(completed_item.id)
    assert stored_completed is not None
    assert stored_completed.status == "completed"  # untouched

    job = SqlAlchemyJobRepository(db_session).claim_next(
        worker_id="test", now=NOW, lease_seconds=120
    )
    assert job is not None
    assert job.migration_item_id == failed_item.id


def test_retries_album_creation_when_the_album_itself_failed(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    migration, folder = _seed_migration_and_folder(
        db_session,
        user_id,
        folder_status="failed",
        target_album_id=None,
        target_album_title="Japan",
    )
    use_case = _make_use_case(db_session)

    use_case.execute(migration_id=migration.id, migration_folder_id=folder.id, user_id=user_id)
    db_session.commit()

    stored_folder = SqlAlchemyMigrationFolderRepository(db_session).get_by_id(folder.id)
    assert stored_folder is not None
    assert stored_folder.status == "album_pending"
    assert stored_folder.target_album_title == "Japan"

    job = SqlAlchemyJobRepository(db_session).claim_next(
        worker_id="test", now=NOW, lease_seconds=120
    )
    assert job is not None
    assert job.job_type == "create_album"
    assert job.migration_folder_id == folder.id


def test_rejects_retry_when_the_folder_has_no_album_and_is_not_failed(
    db_session: Session,
) -> None:
    user_id = _seed_user(db_session)
    migration, folder = _seed_migration_and_folder(
        db_session, user_id, folder_status="album_pending", target_album_id=None
    )
    use_case = _make_use_case(db_session)

    with pytest.raises(ConflictError) as exc_info:
        use_case.execute(migration_id=migration.id, migration_folder_id=folder.id, user_id=user_id)

    assert exc_info.value.code == "MIGRATION_FOLDER_NOT_RETRYABLE"


def test_rejects_retry_when_the_folder_has_no_eligible_items(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    album_id = _seed_album(db_session, user_id)
    migration, folder = _seed_migration_and_folder(
        db_session, user_id, folder_status="completed", target_album_id=album_id
    )
    _add_item(db_session, folder.id, status="completed")
    use_case = _make_use_case(db_session)

    with pytest.raises(ConflictError) as exc_info:
        use_case.execute(migration_id=migration.id, migration_folder_id=folder.id, user_id=user_id)

    assert exc_info.value.code == "MIGRATION_FOLDER_NOT_RETRYABLE"
