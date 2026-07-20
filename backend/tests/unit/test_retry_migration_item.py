import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.use_cases.retry_migration_item import RetryMigrationItemUseCase
from app.domain.entities import Migration, MigrationFolder, MigrationItem, User
from app.domain.errors import ConflictError, NotFoundError
from app.infrastructure.database.models.audit_event import AuditEventModel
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


def _seed_item(
    db_session: Session,
    user_id: str,
    *,
    item_status: str,
    folder_status: str = "partially_completed",
    migration_status: str = "partially_completed",
) -> tuple[Migration, MigrationFolder, MigrationItem]:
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
        total_bytes=1024,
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
        total_file_count=1,
        supported_file_count=1,
        unsupported_file_count=0,
        completed_file_count=0,
        failed_file_count=1,
        total_bytes=1024,
        created_at=NOW,
        updated_at=NOW,
    )
    SqlAlchemyMigrationFolderRepository(db_session).create(folder)

    item = MigrationItem(
        id=str(uuid.uuid4()),
        migration_folder_id=folder.id,
        google_drive_file_id="file-1",
        file_name="a.jpg",
        compatibility_status="supported_photo"
        if item_status != "unsupported"
        else "file_too_large",
        status=item_status,
        attempt_count=5,
        cleanup_attempt_count=0,
        is_retryable=item_status in {"failed", "uploaded_cleanup_failed"},
        size_bytes=1024,
        last_error_code="DRIVE_DOWNLOAD_FAILED",
        last_error_message="boom",
        created_at=NOW,
        updated_at=NOW,
    )
    SqlAlchemyMigrationItemRepository(db_session).create(item)
    db_session.commit()
    return migration, folder, item


def _make_use_case(db_session: Session) -> RetryMigrationItemUseCase:
    return RetryMigrationItemUseCase(
        migration_repository=SqlAlchemyMigrationRepository(db_session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(db_session),
        migration_item_repository=SqlAlchemyMigrationItemRepository(db_session),
        job_repository=SqlAlchemyJobRepository(db_session),
        audit_event_repository=SqlAlchemyAuditEventRepository(db_session),
        application_settings_repository=SqlAlchemyApplicationSettingsRepository(db_session),
        default_max_attempts=5,
        clock=FakeClock(NOW),
    )


def test_retries_a_failed_item_by_resetting_to_ready_and_queuing_a_process_media_item_job(
    db_session: Session,
) -> None:
    user_id = _seed_user(db_session)
    migration, folder, item = _seed_item(db_session, user_id, item_status="failed")
    use_case = _make_use_case(db_session)

    use_case.execute(migration_id=migration.id, migration_item_id=item.id, user_id=user_id)
    db_session.commit()

    stored_item = SqlAlchemyMigrationItemRepository(db_session).get_by_id(item.id)
    assert stored_item is not None
    assert stored_item.status == "ready"

    job = SqlAlchemyJobRepository(db_session).claim_next(
        worker_id="test", now=NOW, lease_seconds=120
    )
    assert job is not None
    assert job.job_type == "process_media_item"
    assert job.migration_item_id == item.id

    stored_folder = SqlAlchemyMigrationFolderRepository(db_session).get_by_id(folder.id)
    assert stored_folder is not None
    assert stored_folder.status == "processing"  # reopened
    stored_migration = SqlAlchemyMigrationRepository(db_session).get_by_id(migration.id)
    assert stored_migration is not None
    assert stored_migration.status == "running"  # reopened


def test_retries_a_manual_action_required_item_the_same_way_as_failed(
    db_session: Session,
) -> None:
    user_id = _seed_user(db_session)
    migration, _folder, item = _seed_item(db_session, user_id, item_status="manual_action_required")
    use_case = _make_use_case(db_session)

    use_case.execute(migration_id=migration.id, migration_item_id=item.id, user_id=user_id)
    db_session.commit()

    stored_item = SqlAlchemyMigrationItemRepository(db_session).get_by_id(item.id)
    assert stored_item is not None
    assert stored_item.status == "ready"
    job = SqlAlchemyJobRepository(db_session).claim_next(
        worker_id="test", now=NOW, lease_seconds=120
    )
    assert job is not None
    assert job.job_type == "process_media_item"


def test_retries_an_uploaded_cleanup_failed_item_without_resetting_its_status(
    db_session: Session,
) -> None:
    user_id = _seed_user(db_session)
    migration, _folder, item = _seed_item(
        db_session, user_id, item_status="uploaded_cleanup_failed"
    )
    use_case = _make_use_case(db_session)

    use_case.execute(migration_id=migration.id, migration_item_id=item.id, user_id=user_id)
    db_session.commit()

    stored_item = SqlAlchemyMigrationItemRepository(db_session).get_by_id(item.id)
    assert stored_item is not None
    # 05-modelo-dados.md SS15: cleanup-only retry never touches upload state.
    assert stored_item.status == "uploaded_cleanup_failed"

    job = SqlAlchemyJobRepository(db_session).claim_next(
        worker_id="test", now=NOW, lease_seconds=120
    )
    assert job is not None
    assert job.job_type == "cleanup_drive_item"


@pytest.mark.parametrize("ineligible_status", ["unsupported", "completed", "downloading"])
def test_rejects_retry_for_an_ineligible_item(db_session: Session, ineligible_status: str) -> None:
    user_id = _seed_user(db_session)
    migration, _folder, item = _seed_item(db_session, user_id, item_status=ineligible_status)
    use_case = _make_use_case(db_session)

    with pytest.raises(ConflictError) as exc_info:
        use_case.execute(migration_id=migration.id, migration_item_id=item.id, user_id=user_id)

    assert exc_info.value.code == "MIGRATION_ITEM_NOT_RETRYABLE"


def test_rejects_retry_once_the_migration_was_cancelled(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    migration, _folder, item = _seed_item(
        db_session, user_id, item_status="failed", migration_status="cancelled"
    )
    use_case = _make_use_case(db_session)

    with pytest.raises(ConflictError) as exc_info:
        use_case.execute(migration_id=migration.id, migration_item_id=item.id, user_id=user_id)

    assert exc_info.value.code == "MIGRATION_NOT_RETRYABLE"


def test_raises_not_found_when_the_item_belongs_to_a_different_migration(
    db_session: Session,
) -> None:
    user_id = _seed_user(db_session)
    _migration, _folder, item = _seed_item(db_session, user_id, item_status="failed")
    other_user_id = _seed_user(db_session)
    other_migration = Migration(
        id=str(uuid.uuid4()),
        user_id=other_user_id,
        status="partially_completed",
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
    SqlAlchemyMigrationRepository(db_session).create(other_migration)
    db_session.commit()
    use_case = _make_use_case(db_session)

    with pytest.raises(NotFoundError) as exc_info:
        use_case.execute(
            migration_id=other_migration.id, migration_item_id=item.id, user_id=other_user_id
        )

    assert exc_info.value.code == "MIGRATION_ITEM_NOT_FOUND"


def test_appends_an_item_retry_requested_audit_event(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    migration, folder, item = _seed_item(db_session, user_id, item_status="failed")
    use_case = _make_use_case(db_session)

    use_case.execute(migration_id=migration.id, migration_item_id=item.id, user_id=user_id)
    db_session.commit()

    event = db_session.execute(
        select(AuditEventModel).where(
            AuditEventModel.migration_item_id == item.id,
            AuditEventModel.event_type == "item_retry_requested",
        )
    ).scalar_one_or_none()
    assert event is not None
    assert event.migration_folder_id == folder.id
