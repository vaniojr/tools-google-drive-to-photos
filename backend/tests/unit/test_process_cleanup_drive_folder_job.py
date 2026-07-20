import asyncio
import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.use_cases.cleanup_drive_folder import CleanupDriveFolderUseCase
from app.application.use_cases.process_cleanup_drive_folder_job import (
    ProcessCleanupDriveFolderJobUseCase,
)
from app.domain.entities import Job, Migration, MigrationFolder, User
from app.infrastructure.database.models.audit_event import AuditEventModel
from app.infrastructure.database.repositories.audit_event_repository import (
    SqlAlchemyAuditEventRepository,
)
from app.infrastructure.database.repositories.job_repository import SqlAlchemyJobRepository
from app.infrastructure.database.repositories.migration_folder_repository import (
    SqlAlchemyMigrationFolderRepository,
)
from app.infrastructure.database.repositories.migration_repository import (
    SqlAlchemyMigrationRepository,
)
from app.infrastructure.database.repositories.user_repository import SqlAlchemyUserRepository
from app.integrations.google.fake_drive_adapter import FakeGoogleDriveAdapter
from tests.support import FakeClock

pytestmark = pytest.mark.unit

NOW = datetime(2026, 1, 1, tzinfo=UTC)
FOLDER_DRIVE_ID = "drive-folder-1"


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


def _seed_completed_folder_with_job(
    db_session: Session, user_id: str, *, max_attempts: int = 5
) -> tuple[MigrationFolder, Job]:
    migration = Migration(
        id=str(uuid.uuid4()),
        user_id=user_id,
        status="running",
        requested_folder_count=1,
        total_folder_count=1,
        total_file_count=1,
        supported_file_count=1,
        unsupported_file_count=0,
        completed_file_count=1,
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
        google_drive_folder_id=FOLDER_DRIVE_ID,
        source_name="Japan",
        status="completed",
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
    db_session.flush()

    job = Job(
        id=str(uuid.uuid4()),
        user_id=user_id,
        migration_id=migration.id,
        migration_folder_id=folder.id,
        job_type="cleanup_drive_folder",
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
    return folder, job


def _claim_folder_cleanup_job(db_session: Session, *, worker_id: str = "worker-1") -> Job:
    job = SqlAlchemyJobRepository(db_session).claim_next(
        worker_id=worker_id, now=NOW, lease_seconds=120
    )
    assert job is not None
    assert job.job_type == "cleanup_drive_folder"
    db_session.commit()
    return job


def _make_process_use_case(
    db_session: Session, *, drive: FakeGoogleDriveAdapter
) -> ProcessCleanupDriveFolderJobUseCase:
    cleanup_drive_folder_use_case = CleanupDriveFolderUseCase(
        migration_repository=SqlAlchemyMigrationRepository(db_session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(db_session),
        audit_event_repository=SqlAlchemyAuditEventRepository(db_session),
        drive_port=drive,
        token_service=_FakeTokenService(),
        clock=FakeClock(NOW),
    )
    return ProcessCleanupDriveFolderJobUseCase(
        job_repository=SqlAlchemyJobRepository(db_session),
        audit_event_repository=SqlAlchemyAuditEventRepository(db_session),
        cleanup_drive_folder_use_case=cleanup_drive_folder_use_case,
        clock=FakeClock(NOW),
    )


def test_a_successful_job_is_marked_completed(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    folder, _job = _seed_completed_folder_with_job(db_session, user_id)
    job = _claim_folder_cleanup_job(db_session)
    drive = FakeGoogleDriveAdapter()
    drive.add_folder(id=FOLDER_DRIVE_ID, name="Japan", parent_id="root")
    use_case = _make_process_use_case(db_session, drive=drive)

    asyncio.run(use_case.execute(job, worker_id="worker-1"))
    db_session.commit()

    stored_job = SqlAlchemyJobRepository(db_session).get_by_id(job.id)
    assert stored_job is not None
    assert stored_job.status == "completed"
    stored_folder = SqlAlchemyMigrationFolderRepository(db_session).get_by_id(folder.id)
    assert stored_folder is not None
    assert stored_folder.trashed_at is not None


def test_a_failing_job_with_no_attempts_left_appends_an_audit_event(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    folder, _job = _seed_completed_folder_with_job(db_session, user_id, max_attempts=1)
    job = _claim_folder_cleanup_job(db_session)
    drive = FakeGoogleDriveAdapter()
    drive.add_folder(id=FOLDER_DRIVE_ID, name="Japan", parent_id="root")
    drive.deny_permission = True
    use_case = _make_process_use_case(db_session, drive=drive)

    asyncio.run(use_case.execute(job, worker_id="worker-1"))
    db_session.commit()

    stored_job = SqlAlchemyJobRepository(db_session).get_by_id(job.id)
    assert stored_job is not None
    assert stored_job.status == "failed"

    # The folder itself is left untouched — no terminal "failed" state
    # exists for folder-level cleanup, unlike items.
    stored_folder = SqlAlchemyMigrationFolderRepository(db_session).get_by_id(folder.id)
    assert stored_folder is not None
    assert stored_folder.trashed_at is None
    assert stored_folder.status == "completed"

    event = db_session.execute(
        select(AuditEventModel).where(
            AuditEventModel.migration_folder_id == folder.id,
            AuditEventModel.event_type == "source_folder_cleanup_failed",
        )
    ).scalar_one_or_none()
    assert event is not None


def test_a_job_missing_its_folder_reference_fails_permanently_without_retrying(
    db_session: Session,
) -> None:
    user_id = _seed_user(db_session)
    job = Job(
        id=str(uuid.uuid4()),
        user_id=user_id,
        job_type="cleanup_drive_folder",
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
    claimed = _claim_folder_cleanup_job(db_session)
    use_case = _make_process_use_case(db_session, drive=FakeGoogleDriveAdapter())

    asyncio.run(use_case.execute(claimed, worker_id="worker-1"))
    db_session.commit()

    stored_job = SqlAlchemyJobRepository(db_session).get_by_id(claimed.id)
    assert stored_job is not None
    assert stored_job.status == "failed"
    assert stored_job.last_error_code == "MIGRATION_FOLDER_NOT_FOUND"
