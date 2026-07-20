import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.application.use_cases.create_migration_draft import (
    CreateMigrationDraftUseCase,
    SelectedFolder,
)
from app.application.use_cases.inventory_folder import InventoryFolderUseCase
from app.application.use_cases.process_inventory_job import ProcessInventoryJobUseCase
from app.domain.entities import ApplicationSettings, Job, Migration, User
from app.domain.errors import AuthorizationError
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
from app.integrations.google.drive_models import DriveFilePage
from app.integrations.google.drive_port import GoogleDrivePort
from app.integrations.google.fake_drive_adapter import FakeGoogleDriveAdapter
from tests.support import FakeClock

pytestmark = pytest.mark.unit

NOW = datetime(2026, 1, 1, tzinfo=UTC)


class _FakeTokenService:
    async def get_valid_access_token(self, user_id: str) -> str:
        return "fake-access-token"


class _AlwaysDeniedDriveAdapter:
    """Fails every call, to exercise the retry/failure path deterministically."""

    async def list_folders(
        self, *, access_token: str, parent_id: str, page_token: str | None = None
    ):
        raise NotImplementedError

    async def search_folders(self, *, access_token: str, query: str, page_token: str | None = None):
        raise NotImplementedError

    async def list_files(
        self, *, access_token: str, parent_id: str, page_token: str | None = None
    ) -> DriveFilePage:
        raise AuthorizationError("Denied.", code="DRIVE_PERMISSION_DENIED")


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
            max_retry_attempts=2,
            language="pt",
            timezone=None,
            created_at=NOW,
            updated_at=NOW,
        )
    )
    db_session.commit()
    return user_id


def _create_draft(db_session: Session, user_id: str) -> Migration:
    use_case = CreateMigrationDraftUseCase(
        migration_repository=SqlAlchemyMigrationRepository(db_session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(db_session),
        job_repository=SqlAlchemyJobRepository(db_session),
        application_settings_repository=SqlAlchemyApplicationSettingsRepository(db_session),
        clock=FakeClock(NOW),
        default_max_attempts=2,
    )
    migration = use_case.execute(
        user_id=user_id,
        selected_folders=[SelectedFolder(drive_folder_id="drive-folder-1", name="Japan")],
    )
    db_session.commit()
    return migration


def _claim_job(db_session: Session, *, worker_id: str = "worker-1") -> Job:
    job = SqlAlchemyJobRepository(db_session).claim_next(
        worker_id=worker_id, now=NOW, lease_seconds=120
    )
    assert job is not None
    db_session.commit()
    return job


def _make_process_use_case(
    db_session: Session, drive: GoogleDrivePort, lease_seconds: int = 120
) -> ProcessInventoryJobUseCase:
    inventory_use_case = InventoryFolderUseCase(
        migration_repository=SqlAlchemyMigrationRepository(db_session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(db_session),
        migration_item_repository=SqlAlchemyMigrationItemRepository(db_session),
        drive_port=drive,
        token_service=_FakeTokenService(),
        clock=FakeClock(NOW),
    )
    return ProcessInventoryJobUseCase(
        job_repository=SqlAlchemyJobRepository(db_session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(db_session),
        inventory_folder_use_case=inventory_use_case,
        clock=FakeClock(NOW),
        lease_seconds=lease_seconds,
    )


def test_a_successful_job_is_marked_completed(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    _create_draft(db_session, user_id)
    job = _claim_job(db_session)

    process_use_case = _make_process_use_case(db_session, FakeGoogleDriveAdapter())
    asyncio.run(process_use_case.execute(job, worker_id="worker-1"))
    db_session.commit()

    stored = SqlAlchemyJobRepository(db_session).get_by_id(job.id)
    assert stored is not None
    assert stored.status == "completed"


def test_a_failing_job_with_attempts_remaining_is_scheduled_for_retry(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    _create_draft(db_session, user_id)
    job = _claim_job(db_session)
    assert job.attempt_count == 1  # claim already counts as attempt 1 of max_attempts=2

    process_use_case = _make_process_use_case(db_session, _AlwaysDeniedDriveAdapter())
    asyncio.run(process_use_case.execute(job, worker_id="worker-1"))
    db_session.commit()

    stored = SqlAlchemyJobRepository(db_session).get_by_id(job.id)
    assert stored is not None
    assert stored.status == "retry_scheduled"
    assert stored.last_error_code == "DRIVE_PERMISSION_DENIED"
    assert stored.available_at > NOW
    assert stored.locked_by is None  # lease released so it can be reclaimed


def test_a_failing_job_with_no_attempts_left_is_marked_failed_and_fails_its_folder(
    db_session: Session,
) -> None:
    user_id = _seed_user(db_session)
    migration = _create_draft(db_session, user_id)
    folder = SqlAlchemyMigrationFolderRepository(db_session).list_by_migration_id(migration.id)[0]
    job = _claim_job(db_session)

    process_use_case = _make_process_use_case(db_session, _AlwaysDeniedDriveAdapter())
    # First failure: schedules a retry (attempt 1 of 2).
    asyncio.run(process_use_case.execute(job, worker_id="worker-1"))
    db_session.commit()

    # Simulate the retry becoming available and being claimed again.
    reclaimed = SqlAlchemyJobRepository(db_session).claim_next(
        worker_id="worker-1", now=NOW + timedelta(minutes=10), lease_seconds=120
    )
    assert reclaimed is not None
    db_session.commit()
    assert reclaimed.attempt_count == 2  # now exhausted

    asyncio.run(process_use_case.execute(reclaimed, worker_id="worker-1"))
    db_session.commit()

    stored_job = SqlAlchemyJobRepository(db_session).get_by_id(reclaimed.id)
    assert stored_job is not None
    assert stored_job.status == "failed"

    stored_folder = SqlAlchemyMigrationFolderRepository(db_session).get_by_id(folder.id)
    assert stored_folder is not None
    assert stored_folder.status == "failed"


def test_a_lease_lost_to_another_worker_is_not_overwritten(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    _create_draft(db_session, user_id)
    job = _claim_job(db_session, worker_id="worker-1")

    # Simulate worker-1's lease being reclaimed by worker-2 mid-processing
    # (e.g. worker-1 stalled long enough for the lease to expire).
    stolen = SqlAlchemyJobRepository(db_session).claim_next(
        worker_id="worker-2", now=NOW + timedelta(seconds=121), lease_seconds=120
    )
    db_session.commit()
    assert stolen is not None
    assert stolen.locked_by == "worker-2"

    # worker-1 (unaware its lease is gone) finishes processing and tries to
    # persist its own result.
    process_use_case = _make_process_use_case(db_session, FakeGoogleDriveAdapter())
    asyncio.run(process_use_case.execute(job, worker_id="worker-1"))
    db_session.commit()

    stored = SqlAlchemyJobRepository(db_session).get_by_id(job.id)
    assert stored is not None
    assert stored.locked_by == "worker-2"  # worker-1's write was rejected, worker-2's claim stands


def test_a_job_missing_its_folder_reference_fails_permanently_without_retrying(
    db_session: Session,
) -> None:
    """Structurally impossible for `CreateMigrationDraftUseCase` to produce,
    but defended anyway — a retry could never fix a missing reference."""
    user_id = _seed_user(db_session)
    SqlAlchemyJobRepository(db_session).create(
        Job(
            id=str(uuid.uuid4()),
            user_id=user_id,
            job_type="inventory_migration",
            status="pending",
            priority=0,
            attempt_count=0,
            max_attempts=2,
            available_at=NOW,
            migration_folder_id=None,
            created_at=NOW,
            updated_at=NOW,
        )
    )
    db_session.commit()
    job = _claim_job(db_session)

    process_use_case = _make_process_use_case(db_session, FakeGoogleDriveAdapter())
    asyncio.run(process_use_case.execute(job, worker_id="worker-1"))
    db_session.commit()

    stored = SqlAlchemyJobRepository(db_session).get_by_id(job.id)
    assert stored is not None
    assert stored.status == "failed"
    assert stored.last_error_code == "MIGRATION_FOLDER_NOT_FOUND"


def test_on_progress_hook_fires_once_per_drive_page(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    _create_draft(db_session, user_id)
    job = _claim_job(db_session)

    drive = FakeGoogleDriveAdapter()
    drive.page_size = 1
    drive.add_file(id="file-1", name="a.jpg", parent_id="drive-folder-1")
    drive.add_file(id="file-2", name="b.jpg", parent_id="drive-folder-1")
    progress_calls = []

    process_use_case = _make_process_use_case(db_session, drive)
    asyncio.run(
        process_use_case.execute(
            job, worker_id="worker-1", on_progress=lambda: progress_calls.append(1)
        )
    )
    db_session.commit()

    assert len(progress_calls) == 2  # one per page


def test_lease_lost_right_after_a_successful_completion_is_logged_not_raised(
    db_session: Session,
) -> None:
    """The lease can be lost between the running-heartbeat and the final
    completed write — e.g. another worker reclaims it during the Drive call
    itself. That final write must be rejected, not silently overwrite the
    new owner's claim."""
    user_id = _seed_user(db_session)
    _create_draft(db_session, user_id)
    job = _claim_job(db_session, worker_id="worker-1")

    class _LeaseStealingDriveAdapter:
        async def list_folders(self, **_kwargs):
            raise NotImplementedError

        async def search_folders(self, **_kwargs):
            raise NotImplementedError

        async def list_files(self, *, access_token: str, parent_id: str, page_token=None):
            # Simulate another worker reclaiming the lease while this
            # request to Drive is still in flight.
            SqlAlchemyJobRepository(db_session).claim_next(
                worker_id="worker-2", now=NOW + timedelta(seconds=121), lease_seconds=120
            )
            db_session.commit()
            from app.integrations.google.drive_models import DriveFilePage

            return DriveFilePage(files=[], next_page_token=None)

    process_use_case = _make_process_use_case(db_session, _LeaseStealingDriveAdapter())
    asyncio.run(process_use_case.execute(job, worker_id="worker-1"))
    db_session.commit()

    stored = SqlAlchemyJobRepository(db_session).get_by_id(job.id)
    assert stored is not None
    assert stored.locked_by == "worker-2"


def test_lease_lost_while_recording_a_failure_is_logged_not_raised(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    _create_draft(db_session, user_id)
    job = _claim_job(db_session, worker_id="worker-1")

    class _LeaseStealingThenFailingDriveAdapter:
        async def list_folders(self, **_kwargs):
            raise NotImplementedError

        async def search_folders(self, **_kwargs):
            raise NotImplementedError

        async def list_files(self, *, access_token: str, parent_id: str, page_token=None):
            SqlAlchemyJobRepository(db_session).claim_next(
                worker_id="worker-2", now=NOW + timedelta(seconds=121), lease_seconds=120
            )
            db_session.commit()
            raise AuthorizationError("Denied.", code="DRIVE_PERMISSION_DENIED")

    process_use_case = _make_process_use_case(db_session, _LeaseStealingThenFailingDriveAdapter())
    asyncio.run(process_use_case.execute(job, worker_id="worker-1"))
    db_session.commit()

    stored = SqlAlchemyJobRepository(db_session).get_by_id(job.id)
    assert stored is not None
    assert stored.locked_by == "worker-2"
