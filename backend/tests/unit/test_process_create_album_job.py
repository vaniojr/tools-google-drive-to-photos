import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.application.use_cases.confirm_migration import ConfirmMigrationUseCase
from app.application.use_cases.create_album import CreateAlbumUseCase
from app.application.use_cases.create_migration_draft import (
    CreateMigrationDraftUseCase,
    SelectedFolder,
)
from app.application.use_cases.generate_dry_run import GenerateDryRunUseCase
from app.application.use_cases.inventory_folder import InventoryFolderUseCase
from app.application.use_cases.process_create_album_job import ProcessCreateAlbumJobUseCase
from app.domain.entities import ApplicationSettings, Job, MigrationFolder, User
from app.infrastructure.database.repositories.album_repository import SqlAlchemyAlbumRepository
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
from app.integrations.google.fake_photos_adapter import FakeGooglePhotosAdapter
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
            max_retry_attempts=2,
            language="pt",
            timezone=None,
            created_at=NOW,
            updated_at=NOW,
        )
    )
    db_session.commit()
    return user_id


def _confirm_a_migration_with_one_folder(db_session: Session, user_id: str) -> MigrationFolder:
    drive = FakeGoogleDriveAdapter()
    drive.add_file(id="file-1", name="a.jpg", parent_id="drive-folder-1")

    create_use_case = CreateMigrationDraftUseCase(
        migration_repository=SqlAlchemyMigrationRepository(db_session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(db_session),
        job_repository=SqlAlchemyJobRepository(db_session),
        application_settings_repository=SqlAlchemyApplicationSettingsRepository(db_session),
        clock=FakeClock(NOW),
        default_max_attempts=2,
    )
    migration = create_use_case.execute(
        user_id=user_id,
        selected_folders=[SelectedFolder(drive_folder_id="drive-folder-1", name="Japan")],
    )
    db_session.commit()

    inventory_use_case = InventoryFolderUseCase(
        migration_repository=SqlAlchemyMigrationRepository(db_session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(db_session),
        migration_item_repository=SqlAlchemyMigrationItemRepository(db_session),
        drive_port=drive,
        token_service=_FakeTokenService(),
        clock=FakeClock(NOW),
    )
    folder = SqlAlchemyMigrationFolderRepository(db_session).list_by_migration_id(migration.id)[0]
    asyncio.run(inventory_use_case.execute(migration_folder_id=folder.id))
    db_session.commit()

    # The helper drove inventory directly rather than through the job queue,
    # so its `inventory_migration` job row is still `pending` and would
    # otherwise be the next thing `claim_next` returns — mark it completed,
    # exactly as `ProcessInventoryJobUseCase` would have.
    job_repository = SqlAlchemyJobRepository(db_session)
    inventory_job = job_repository.claim_next(worker_id="setup", now=NOW, lease_seconds=120)
    assert inventory_job is not None
    inventory_job.mark_completed(NOW)
    job_repository.persist_result(inventory_job, worker_id="setup")
    db_session.commit()

    GenerateDryRunUseCase(
        migration_repository=SqlAlchemyMigrationRepository(db_session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(db_session),
        migration_item_repository=SqlAlchemyMigrationItemRepository(db_session),
        album_repository=SqlAlchemyAlbumRepository(db_session),
        clock=FakeClock(NOW),
    ).execute(migration_id=migration.id, user_id=user_id)
    db_session.commit()

    ConfirmMigrationUseCase(
        migration_repository=SqlAlchemyMigrationRepository(db_session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(db_session),
        job_repository=SqlAlchemyJobRepository(db_session),
        application_settings_repository=SqlAlchemyApplicationSettingsRepository(db_session),
        clock=FakeClock(NOW),
        default_max_attempts=2,
    ).execute(
        migration_id=migration.id, user_id=user_id, confirmation_version=1, cleanup_enabled=True
    )
    db_session.commit()

    return SqlAlchemyMigrationFolderRepository(db_session).get_by_id(folder.id)


def _claim_create_album_job(db_session: Session, *, worker_id: str = "worker-1") -> Job:
    job = SqlAlchemyJobRepository(db_session).claim_next(
        worker_id=worker_id, now=NOW, lease_seconds=120
    )
    assert job is not None
    assert job.job_type == "create_album"
    db_session.commit()
    return job


def _make_process_use_case(
    db_session: Session, photos: FakeGooglePhotosAdapter
) -> ProcessCreateAlbumJobUseCase:
    create_album_use_case = CreateAlbumUseCase(
        migration_repository=SqlAlchemyMigrationRepository(db_session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(db_session),
        migration_item_repository=SqlAlchemyMigrationItemRepository(db_session),
        album_repository=SqlAlchemyAlbumRepository(db_session),
        job_repository=SqlAlchemyJobRepository(db_session),
        application_settings_repository=SqlAlchemyApplicationSettingsRepository(db_session),
        photos_port=photos,
        token_service=_FakeTokenService(),
        clock=FakeClock(NOW),
        default_max_attempts=2,
    )
    return ProcessCreateAlbumJobUseCase(
        job_repository=SqlAlchemyJobRepository(db_session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(db_session),
        create_album_use_case=create_album_use_case,
        clock=FakeClock(NOW),
    )


def test_a_successful_job_is_marked_completed_and_the_migration_starts_running(
    db_session: Session,
) -> None:
    user_id = _seed_user(db_session)
    _confirm_a_migration_with_one_folder(db_session, user_id)
    job = _claim_create_album_job(db_session)

    process_use_case = _make_process_use_case(db_session, FakeGooglePhotosAdapter())
    asyncio.run(process_use_case.execute(job, worker_id="worker-1"))
    db_session.commit()

    stored_job = SqlAlchemyJobRepository(db_session).get_by_id(job.id)
    assert stored_job is not None
    assert stored_job.status == "completed"

    migration = SqlAlchemyMigrationRepository(db_session).get_by_id(job.migration_id)
    assert migration is not None
    assert migration.status == "running"


def test_on_checkpoint_fires_after_marking_running_and_before_the_photos_call(
    db_session: Session,
) -> None:
    """Regression test: without this checkpoint, the job's whole transaction
    (including the initial mark-running write) would stay open across the
    Photos network call and block unrelated writes elsewhere
    (10-coding-standards.md SS12)."""
    user_id = _seed_user(db_session)
    _confirm_a_migration_with_one_folder(db_session, user_id)
    job = _claim_create_album_job(db_session)

    process_use_case = _make_process_use_case(db_session, FakeGooglePhotosAdapter())
    checkpoint_calls: list[None] = []

    asyncio.run(
        process_use_case.execute(
            job, worker_id="worker-1", on_checkpoint=lambda: checkpoint_calls.append(None)
        )
    )

    # mark_running, folder.start_album_creation, folder.complete_album_creation
    assert len(checkpoint_calls) == 3


def test_a_failing_job_with_attempts_remaining_is_scheduled_for_retry(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    _confirm_a_migration_with_one_folder(db_session, user_id)
    job = _claim_create_album_job(db_session)
    assert job.attempt_count == 1

    photos = FakeGooglePhotosAdapter()
    photos.simulate_reauthentication_required = True
    process_use_case = _make_process_use_case(db_session, photos)
    asyncio.run(process_use_case.execute(job, worker_id="worker-1"))
    db_session.commit()

    stored = SqlAlchemyJobRepository(db_session).get_by_id(job.id)
    assert stored is not None
    assert stored.status == "retry_scheduled"
    assert stored.last_error_code == "AUTH_REAUTHENTICATION_REQUIRED"
    assert stored.locked_by is None


def test_a_failing_job_with_no_attempts_left_fails_the_folder(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    folder = _confirm_a_migration_with_one_folder(db_session, user_id)
    job = _claim_create_album_job(db_session)

    photos = FakeGooglePhotosAdapter()
    photos.simulate_reauthentication_required = True
    process_use_case = _make_process_use_case(db_session, photos)
    asyncio.run(process_use_case.execute(job, worker_id="worker-1"))
    db_session.commit()

    reclaimed = SqlAlchemyJobRepository(db_session).claim_next(
        worker_id="worker-1", now=NOW + timedelta(minutes=10), lease_seconds=120
    )
    assert reclaimed is not None
    db_session.commit()
    assert reclaimed.attempt_count == 2

    asyncio.run(process_use_case.execute(reclaimed, worker_id="worker-1"))
    db_session.commit()

    stored_job = SqlAlchemyJobRepository(db_session).get_by_id(reclaimed.id)
    assert stored_job is not None
    assert stored_job.status == "failed"

    stored_folder = SqlAlchemyMigrationFolderRepository(db_session).get_by_id(folder.id)
    assert stored_folder is not None
    assert stored_folder.status == "failed"


def test_a_job_missing_its_folder_reference_fails_permanently_without_retrying(
    db_session: Session,
) -> None:
    user_id = _seed_user(db_session)
    SqlAlchemyJobRepository(db_session).create(
        Job(
            id=str(uuid.uuid4()),
            user_id=user_id,
            job_type="create_album",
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
    job = SqlAlchemyJobRepository(db_session).claim_next(
        worker_id="worker-1", now=NOW, lease_seconds=120
    )
    assert job is not None
    db_session.commit()

    process_use_case = _make_process_use_case(db_session, FakeGooglePhotosAdapter())
    asyncio.run(process_use_case.execute(job, worker_id="worker-1"))
    db_session.commit()

    stored = SqlAlchemyJobRepository(db_session).get_by_id(job.id)
    assert stored is not None
    assert stored.status == "failed"
    assert stored.last_error_code == "MIGRATION_FOLDER_NOT_FOUND"
