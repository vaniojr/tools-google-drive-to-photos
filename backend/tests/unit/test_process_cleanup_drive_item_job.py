import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.application.use_cases.cleanup_drive_item import CleanupDriveItemUseCase
from app.application.use_cases.process_cleanup_drive_item_job import (
    ProcessCleanupDriveItemJobUseCase,
)
from app.application.use_cases.recalculate_upload_progress import RecalculateUploadProgressUseCase
from app.domain.entities import AuditEvent, Job, Migration, MigrationFolder, MigrationItem, User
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
from app.integrations.google.fake_drive_adapter import FakeGoogleDriveAdapter
from tests.support import FakeClock

pytestmark = pytest.mark.unit

NOW = datetime(2026, 1, 1, tzinfo=UTC)
CONFIRMATION_EVENT_TYPE = "item_confirmation_persisted"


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
    db_session.commit()
    return user_id


def _seed_uploaded_item_with_job(
    db_session: Session, user_id: str, *, max_attempts: int = 5
) -> tuple[MigrationItem, Job]:
    migration = Migration(
        id=str(uuid.uuid4()),
        user_id=user_id,
        status="running",
        requested_folder_count=1,
        total_folder_count=1,
        total_file_count=1,
        supported_file_count=1,
        unsupported_file_count=0,
        completed_file_count=0,
        failed_file_count=0,
        cleanup_failed_count=0,
        total_bytes=1024,
        processed_bytes=1024,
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
        status="processing",
        total_file_count=1,
        supported_file_count=1,
        unsupported_file_count=0,
        completed_file_count=1,
        failed_file_count=0,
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
        compatibility_status="supported_photo",
        status="uploaded",
        attempt_count=1,
        cleanup_attempt_count=0,
        is_retryable=False,
        size_bytes=1024,
        google_photos_media_item_id="google-photos-media-1",
        uploaded_at=NOW,
        persisted_at=NOW,
        created_at=NOW,
        updated_at=NOW,
    )
    SqlAlchemyMigrationItemRepository(db_session).create(item)
    db_session.flush()

    SqlAlchemyAuditEventRepository(db_session).append(
        AuditEvent(
            id=str(uuid.uuid4()),
            event_type=CONFIRMATION_EVENT_TYPE,
            created_at=NOW,
            user_id=user_id,
            migration_id=migration.id,
            migration_folder_id=folder.id,
            migration_item_id=item.id,
        )
    )

    job = Job(
        id=str(uuid.uuid4()),
        user_id=user_id,
        migration_id=migration.id,
        migration_folder_id=folder.id,
        migration_item_id=item.id,
        job_type="cleanup_drive_item",
        status="pending",
        priority=0,
        attempt_count=0,
        max_attempts=max_attempts,
        available_at=NOW,
        created_at=NOW,
        updated_at=NOW,
    )
    SqlAlchemyJobRepository(db_session).create(job)
    db_session.commit()
    return item, job


def _claim_cleanup_job(db_session: Session, *, worker_id: str = "worker-1") -> Job:
    job = SqlAlchemyJobRepository(db_session).claim_next(
        worker_id=worker_id, now=NOW, lease_seconds=120
    )
    assert job is not None
    assert job.job_type == "cleanup_drive_item"
    db_session.commit()
    return job


def _make_process_use_case(
    db_session: Session, *, drive: FakeGoogleDriveAdapter
) -> ProcessCleanupDriveItemJobUseCase:
    recalculate_progress = RecalculateUploadProgressUseCase(
        migration_repository=SqlAlchemyMigrationRepository(db_session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(db_session),
        migration_item_repository=SqlAlchemyMigrationItemRepository(db_session),
        job_repository=SqlAlchemyJobRepository(db_session),
        application_settings_repository=SqlAlchemyApplicationSettingsRepository(db_session),
        default_max_attempts=5,
        clock=FakeClock(NOW),
    )
    cleanup_drive_item_use_case = CleanupDriveItemUseCase(
        migration_repository=SqlAlchemyMigrationRepository(db_session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(db_session),
        migration_item_repository=SqlAlchemyMigrationItemRepository(db_session),
        audit_event_repository=SqlAlchemyAuditEventRepository(db_session),
        drive_port=drive,
        token_service=_FakeTokenService(),
        recalculate_progress_use_case=recalculate_progress,
        clock=FakeClock(NOW),
    )
    return ProcessCleanupDriveItemJobUseCase(
        job_repository=SqlAlchemyJobRepository(db_session),
        migration_item_repository=SqlAlchemyMigrationItemRepository(db_session),
        audit_event_repository=SqlAlchemyAuditEventRepository(db_session),
        cleanup_drive_item_use_case=cleanup_drive_item_use_case,
        recalculate_progress_use_case=recalculate_progress,
        clock=FakeClock(NOW),
    )


def test_a_successful_job_is_marked_completed(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    item, _job = _seed_uploaded_item_with_job(db_session, user_id)
    job = _claim_cleanup_job(db_session)
    drive = FakeGoogleDriveAdapter()
    drive.add_file(id=item.google_drive_file_id, name=item.file_name, parent_id="drive-folder-1")
    use_case = _make_process_use_case(db_session, drive=drive)

    asyncio.run(use_case.execute(job, worker_id="worker-1"))
    db_session.commit()

    stored_job = SqlAlchemyJobRepository(db_session).get_by_id(job.id)
    assert stored_job is not None
    assert stored_job.status == "completed"
    stored_item = SqlAlchemyMigrationItemRepository(db_session).get_by_id(item.id)
    assert stored_item is not None
    assert stored_item.status == "completed"


def test_a_failing_job_with_attempts_remaining_is_scheduled_for_retry(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    item, _job = _seed_uploaded_item_with_job(db_session, user_id, max_attempts=5)
    job = _claim_cleanup_job(db_session)
    drive = FakeGoogleDriveAdapter()
    drive.add_file(id=item.google_drive_file_id, name=item.file_name, parent_id="drive-folder-1")
    drive.deny_permission = True
    use_case = _make_process_use_case(db_session, drive=drive)

    asyncio.run(use_case.execute(job, worker_id="worker-1"))
    db_session.commit()

    stored_job = SqlAlchemyJobRepository(db_session).get_by_id(job.id)
    assert stored_job is not None
    assert stored_job.status == "retry_scheduled"
    assert stored_job.available_at > NOW

    # The item is left mid-flight, not yet flipped to the terminal
    # `uploaded_cleanup_failed` state — a real retry, not a fresh upload.
    stored_item = SqlAlchemyMigrationItemRepository(db_session).get_by_id(item.id)
    assert stored_item is not None
    assert stored_item.status == "trashing_source"


def test_a_failing_job_with_no_attempts_left_marks_the_item_cleanup_failed(
    db_session: Session,
) -> None:
    user_id = _seed_user(db_session)
    item, _job = _seed_uploaded_item_with_job(db_session, user_id, max_attempts=1)
    job = _claim_cleanup_job(db_session)
    drive = FakeGoogleDriveAdapter()
    drive.add_file(id=item.google_drive_file_id, name=item.file_name, parent_id="drive-folder-1")
    drive.deny_permission = True
    use_case = _make_process_use_case(db_session, drive=drive)

    asyncio.run(use_case.execute(job, worker_id="worker-1"))
    db_session.commit()

    stored_job = SqlAlchemyJobRepository(db_session).get_by_id(job.id)
    assert stored_job is not None
    assert stored_job.status == "failed"

    stored_item = SqlAlchemyMigrationItemRepository(db_session).get_by_id(item.id)
    assert stored_item is not None
    assert stored_item.status == "uploaded_cleanup_failed"
    assert stored_item.is_retryable is True
    assert stored_item.last_error_code == "DRIVE_PERMISSION_DENIED"

    assert SqlAlchemyAuditEventRepository(db_session).exists_for_item(
        migration_item_id=item.id, event_type="source_cleanup_failed"
    )

    migration = SqlAlchemyMigrationRepository(db_session).get_by_id_for_user(
        _job.migration_id, user_id
    )
    assert migration is not None
    assert migration.cleanup_failed_count == 1


def test_a_job_missing_its_item_reference_fails_permanently_without_retrying(
    db_session: Session,
) -> None:
    user_id = _seed_user(db_session)
    job = Job(
        id=str(uuid.uuid4()),
        user_id=user_id,
        job_type="cleanup_drive_item",
        status="pending",
        priority=0,
        attempt_count=0,
        max_attempts=5,
        available_at=NOW,
        created_at=NOW,
        updated_at=NOW,
    )
    SqlAlchemyJobRepository(db_session).create(job)
    db_session.commit()
    claimed = _claim_cleanup_job(db_session)
    use_case = _make_process_use_case(db_session, drive=FakeGoogleDriveAdapter())

    asyncio.run(use_case.execute(claimed, worker_id="worker-1"))
    db_session.commit()

    stored_job = SqlAlchemyJobRepository(db_session).get_by_id(claimed.id)
    assert stored_job is not None
    assert stored_job.status == "failed"
    assert stored_job.last_error_code == "MIGRATION_ITEM_NOT_FOUND"


def test_on_checkpoint_fires_after_marking_running_and_before_the_drive_call(
    db_session: Session,
) -> None:
    user_id = _seed_user(db_session)
    item, _job = _seed_uploaded_item_with_job(db_session, user_id)
    job = _claim_cleanup_job(db_session)
    drive = FakeGoogleDriveAdapter()
    drive.add_file(id=item.google_drive_file_id, name=item.file_name, parent_id="drive-folder-1")
    use_case = _make_process_use_case(db_session, drive=drive)

    checkpoint_calls = 0

    def _on_checkpoint() -> None:
        nonlocal checkpoint_calls
        checkpoint_calls += 1
        db_session.commit()

    asyncio.run(use_case.execute(job, worker_id="worker-1", on_checkpoint=_on_checkpoint))

    # mark_running, start_trashing_source, mark_completed = 3 checkpoints.
    assert checkpoint_calls == 3


def test_backoff_uses_a_future_available_at(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    item, _job = _seed_uploaded_item_with_job(db_session, user_id, max_attempts=5)
    job = _claim_cleanup_job(db_session)
    drive = FakeGoogleDriveAdapter()
    drive.add_file(id=item.google_drive_file_id, name=item.file_name, parent_id="drive-folder-1")
    drive.simulate_trash_not_found = True
    use_case = _make_process_use_case(db_session, drive=drive)

    asyncio.run(use_case.execute(job, worker_id="worker-1"))
    db_session.commit()

    stored_job = SqlAlchemyJobRepository(db_session).get_by_id(job.id)
    assert stored_job is not None
    assert stored_job.available_at > NOW + timedelta(seconds=0)
