import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy.orm import Session

from app.application.use_cases.retry_migration import RetryMigrationUseCase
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


def _seed_album(db_session: Session, user_id: str, *, suffix: str) -> str:
    album = AppAlbum(
        id=str(uuid.uuid4()),
        user_id=user_id,
        google_photos_album_id=f"google-photos-album-{suffix}",
        title=f"Folder {suffix}",
        media_item_count=0,
        status="active",
        created_at=NOW,
        updated_at=NOW,
    )
    SqlAlchemyAlbumRepository(db_session).create(album)
    db_session.commit()
    return album.id


def _seed_migration(db_session: Session, user_id: str, *, status: str) -> Migration:
    migration = Migration(
        id=str(uuid.uuid4()),
        user_id=user_id,
        status=status,
        requested_folder_count=2,
        total_folder_count=2,
        total_file_count=2,
        supported_file_count=2,
        unsupported_file_count=0,
        completed_file_count=1,
        failed_file_count=1,
        cleanup_failed_count=0,
        total_bytes=0,
        processed_bytes=0,
        is_cleanup_enabled=True,
        created_at=NOW,
        updated_at=NOW,
    )
    SqlAlchemyMigrationRepository(db_session).create(migration)
    db_session.commit()
    return migration


def _add_folder(
    db_session: Session, migration_id: str, *, status: str, target_album_id: str | None, suffix: str
) -> MigrationFolder:
    folder = MigrationFolder(
        id=str(uuid.uuid4()),
        migration_id=migration_id,
        google_drive_folder_id=f"drive-folder-{suffix}",
        source_name=f"Folder {suffix}",
        status=status,
        target_album_id=target_album_id,
        target_album_title=f"Folder {suffix}",
        total_file_count=1,
        supported_file_count=1,
        unsupported_file_count=0,
        completed_file_count=0 if status != "completed" else 1,
        failed_file_count=1 if status != "completed" else 0,
        total_bytes=0,
        created_at=NOW,
        updated_at=NOW,
    )
    SqlAlchemyMigrationFolderRepository(db_session).create(folder)
    db_session.commit()
    return folder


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


def _make_use_case(db_session: Session) -> RetryMigrationUseCase:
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
    retry_folder = RetryMigrationFolderUseCase(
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
    return RetryMigrationUseCase(
        migration_repository=SqlAlchemyMigrationRepository(db_session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(db_session),
        audit_event_repository=SqlAlchemyAuditEventRepository(db_session),
        retry_migration_folder_use_case=retry_folder,
        clock=FakeClock(NOW),
    )


def test_retries_every_eligible_folder_and_skips_completed_ones(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    migration = _seed_migration(db_session, user_id, status="partially_completed")
    album_a = _seed_album(db_session, user_id, suffix="a")
    failed_folder = _add_folder(
        db_session, migration.id, status="partially_completed", target_album_id=album_a, suffix="a"
    )
    completed_folder = _add_folder(
        db_session, migration.id, status="completed", target_album_id=None, suffix="b"
    )
    failed_item = _add_item(db_session, failed_folder.id, status="failed")
    completed_item = _add_item(db_session, completed_folder.id, status="completed")
    use_case = _make_use_case(db_session)

    use_case.execute(migration_id=migration.id, user_id=user_id)
    db_session.commit()

    stored_failed_item = SqlAlchemyMigrationItemRepository(db_session).get_by_id(failed_item.id)
    assert stored_failed_item is not None
    assert stored_failed_item.status == "ready"
    stored_completed_item = SqlAlchemyMigrationItemRepository(db_session).get_by_id(
        completed_item.id
    )
    assert stored_completed_item is not None
    assert stored_completed_item.status == "completed"  # untouched, folder was skipped

    stored_migration = SqlAlchemyMigrationRepository(db_session).get_by_id(migration.id)
    assert stored_migration is not None
    assert stored_migration.status == "running"


def test_rejects_retry_for_a_migration_not_in_a_retryable_status(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    migration = _seed_migration(db_session, user_id, status="running")
    use_case = _make_use_case(db_session)

    with pytest.raises(ConflictError) as exc_info:
        use_case.execute(migration_id=migration.id, user_id=user_id)

    assert exc_info.value.code == "MIGRATION_NOT_RETRYABLE"


def test_rejects_retry_when_no_folder_is_eligible(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    migration = _seed_migration(db_session, user_id, status="partially_completed")
    _add_folder(db_session, migration.id, status="completed", target_album_id=None, suffix="a")
    use_case = _make_use_case(db_session)

    with pytest.raises(ConflictError) as exc_info:
        use_case.execute(migration_id=migration.id, user_id=user_id)

    assert exc_info.value.code == "MIGRATION_NOT_RETRYABLE"
