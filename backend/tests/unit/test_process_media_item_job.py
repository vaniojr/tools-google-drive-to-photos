import asyncio
import hashlib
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
from app.application.use_cases.process_media_item import ProcessMediaItemUseCase
from app.application.use_cases.process_media_item_job import ProcessMediaItemJobUseCase
from app.application.use_cases.recalculate_upload_progress import RecalculateUploadProgressUseCase
from app.domain.entities import ApplicationSettings, Job, MigrationItem, User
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
from app.infrastructure.storage.temporary_storage import TemporaryStorageManager
from app.integrations.google.fake_drive_adapter import FakeGoogleDriveAdapter
from app.integrations.google.fake_photos_adapter import FakeGooglePhotosAdapter
from tests.support import FakeClock

pytestmark = pytest.mark.unit

NOW = datetime(2026, 1, 1, tzinfo=UTC)
FILE_CONTENT = b"fake-jpeg-bytes-" * 200


class _FakeTokenService:
    async def get_valid_access_token(self, user_id: str) -> str:
        return "fake-access-token"


def _no_op_lock(_user_id: str) -> asyncio.Lock:
    return asyncio.Lock()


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


def _prepare_ready_item(
    db_session: Session, user_id: str, *, photos: FakeGooglePhotosAdapter
) -> MigrationItem:
    """`photos` must be the same fake instance the caller later uses to
    process the item — see the identical note on this helper in
    test_process_media_item.py."""
    drive = FakeGoogleDriveAdapter()
    md5 = hashlib.md5(FILE_CONTENT).hexdigest()
    drive.add_file(
        id="file-1",
        name="a.jpg",
        parent_id="drive-folder-1",
        mime_type="image/jpeg",
        size_bytes=len(FILE_CONTENT),
        md5_checksum=md5,
        content=FILE_CONTENT,
    )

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

    create_album_job = job_repository.claim_next(worker_id="setup", now=NOW, lease_seconds=120)
    assert create_album_job is not None
    assert create_album_job.job_type == "create_album"
    db_session.commit()

    asyncio.run(
        CreateAlbumUseCase(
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
        ).execute(migration_folder_id=folder.id)
    )
    create_album_job.mark_completed(NOW)
    job_repository.persist_result(create_album_job, worker_id="setup")
    db_session.commit()

    return SqlAlchemyMigrationItemRepository(db_session).list_by_folder_id(folder.id)[0]


def _claim_process_media_item_job(db_session: Session, *, worker_id: str = "worker-1") -> Job:
    job = SqlAlchemyJobRepository(db_session).claim_next(
        worker_id=worker_id, now=NOW, lease_seconds=120
    )
    assert job is not None
    assert job.job_type == "process_media_item"
    db_session.commit()
    return job


def _make_process_use_case(
    db_session: Session,
    *,
    drive: FakeGoogleDriveAdapter,
    photos: FakeGooglePhotosAdapter,
    temp_dir: str,
) -> ProcessMediaItemJobUseCase:
    recalculate_progress = RecalculateUploadProgressUseCase(
        migration_repository=SqlAlchemyMigrationRepository(db_session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(db_session),
        migration_item_repository=SqlAlchemyMigrationItemRepository(db_session),
        job_repository=SqlAlchemyJobRepository(db_session),
        application_settings_repository=SqlAlchemyApplicationSettingsRepository(db_session),
        default_max_attempts=5,
        clock=FakeClock(NOW),
    )
    process_media_item_use_case = ProcessMediaItemUseCase(
        migration_repository=SqlAlchemyMigrationRepository(db_session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(db_session),
        migration_item_repository=SqlAlchemyMigrationItemRepository(db_session),
        album_repository=SqlAlchemyAlbumRepository(db_session),
        audit_event_repository=SqlAlchemyAuditEventRepository(db_session),
        job_repository=SqlAlchemyJobRepository(db_session),
        application_settings_repository=SqlAlchemyApplicationSettingsRepository(db_session),
        drive_port=drive,
        photos_port=photos,
        token_service=_FakeTokenService(),
        temporary_storage=TemporaryStorageManager(base_dir=temp_dir, max_bytes=10**9),
        recalculate_progress_use_case=recalculate_progress,
        media_creation_lock_provider=_no_op_lock,
        resumable_threshold_bytes=50 * 1024 * 1024,
        default_max_attempts=5,
        clock=FakeClock(NOW),
    )
    return ProcessMediaItemJobUseCase(
        job_repository=SqlAlchemyJobRepository(db_session),
        migration_item_repository=SqlAlchemyMigrationItemRepository(db_session),
        process_media_item_use_case=process_media_item_use_case,
        recalculate_progress_use_case=recalculate_progress,
        clock=FakeClock(NOW),
    )


def test_a_successful_job_is_marked_completed(db_session: Session, tmp_path) -> None:
    user_id = _seed_user(db_session)
    photos = FakeGooglePhotosAdapter()
    item = _prepare_ready_item(db_session, user_id, photos=photos)
    job = _claim_process_media_item_job(db_session)

    drive = FakeGoogleDriveAdapter()
    drive.add_file(
        id=item.google_drive_file_id,
        name=item.file_name,
        parent_id="drive-folder-1",
        size_bytes=len(FILE_CONTENT),
        md5_checksum=hashlib.md5(FILE_CONTENT).hexdigest(),
        content=FILE_CONTENT,
    )
    process_use_case = _make_process_use_case(
        db_session, drive=drive, photos=photos, temp_dir=str(tmp_path)
    )
    asyncio.run(process_use_case.execute(job, worker_id="worker-1"))
    db_session.commit()

    stored_job = SqlAlchemyJobRepository(db_session).get_by_id(job.id)
    assert stored_job is not None
    assert stored_job.status == "completed"

    stored_item = SqlAlchemyMigrationItemRepository(db_session).get_by_id(item.id)
    assert stored_item is not None
    assert stored_item.status == "uploaded"


def test_on_checkpoint_fires_after_marking_running_and_after_each_state_transition(
    db_session: Session, tmp_path
) -> None:
    """Regression test: without these checkpoints, one item's entire
    download-upload-create sequence runs inside a single uncommitted
    transaction, holding SQLite's write lock long enough to block
    unrelated writes elsewhere — this is exactly what broke real migration
    creation during Phase 6 manual validation (10-coding-standards.md
    SS12)."""
    user_id = _seed_user(db_session)
    photos = FakeGooglePhotosAdapter()
    item = _prepare_ready_item(db_session, user_id, photos=photos)
    job = _claim_process_media_item_job(db_session)

    drive = FakeGoogleDriveAdapter()
    drive.add_file(
        id=item.google_drive_file_id,
        name=item.file_name,
        parent_id="drive-folder-1",
        size_bytes=len(FILE_CONTENT),
        md5_checksum=hashlib.md5(FILE_CONTENT).hexdigest(),
        content=FILE_CONTENT,
    )
    process_use_case = _make_process_use_case(
        db_session, drive=drive, photos=photos, temp_dir=str(tmp_path)
    )
    checkpoint_calls: list[None] = []

    asyncio.run(
        process_use_case.execute(
            job, worker_id="worker-1", on_checkpoint=lambda: checkpoint_calls.append(None)
        )
    )

    # mark_running, start_download, start_upload, start_creating_media_item,
    # record_media_item_created, mark_uploaded — six checkpoints for one
    # fully successful item.
    assert len(checkpoint_calls) == 6


def test_a_failing_job_with_attempts_remaining_is_scheduled_for_retry(
    db_session: Session, tmp_path
) -> None:
    user_id = _seed_user(db_session)
    photos = FakeGooglePhotosAdapter()
    _prepare_ready_item(db_session, user_id, photos=photos)
    job = _claim_process_media_item_job(db_session)
    assert job.attempt_count == 1

    drive = FakeGoogleDriveAdapter()  # no matching file registered -> DRIVE_FILE_NOT_FOUND
    process_use_case = _make_process_use_case(
        db_session, drive=drive, photos=photos, temp_dir=str(tmp_path)
    )
    asyncio.run(process_use_case.execute(job, worker_id="worker-1"))
    db_session.commit()

    stored = SqlAlchemyJobRepository(db_session).get_by_id(job.id)
    assert stored is not None
    assert stored.status == "retry_scheduled"
    assert stored.last_error_code == "DRIVE_FILE_NOT_FOUND"
    assert stored.locked_by is None


def test_a_failing_job_with_no_attempts_left_marks_the_item_failed_and_updates_progress(
    db_session: Session, tmp_path
) -> None:
    user_id = _seed_user(db_session)
    photos = FakeGooglePhotosAdapter()
    item = _prepare_ready_item(db_session, user_id, photos=photos)
    job = _claim_process_media_item_job(db_session)

    drive = FakeGoogleDriveAdapter()  # always DRIVE_FILE_NOT_FOUND
    process_use_case = _make_process_use_case(
        db_session, drive=drive, photos=photos, temp_dir=str(tmp_path)
    )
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

    stored_item = SqlAlchemyMigrationItemRepository(db_session).get_by_id(item.id)
    assert stored_item is not None
    assert stored_item.status == "failed"
    # DEC-066 (Phase 8): an ordinary exhausted upload failure is retryable
    # by the user — unlike `manual_action_required`'s ambiguity risk.
    assert stored_item.is_retryable is True

    folder = SqlAlchemyMigrationFolderRepository(db_session).get_by_id(item.migration_folder_id)
    assert folder is not None
    assert folder.failed_file_count == 1


def test_a_job_missing_its_item_reference_fails_permanently_without_retrying(
    db_session: Session, tmp_path
) -> None:
    user_id = _seed_user(db_session)
    SqlAlchemyJobRepository(db_session).create(
        Job(
            id=str(uuid.uuid4()),
            user_id=user_id,
            job_type="process_media_item",
            status="pending",
            priority=0,
            attempt_count=0,
            max_attempts=2,
            available_at=NOW,
            migration_item_id=None,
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

    process_use_case = _make_process_use_case(
        db_session,
        drive=FakeGoogleDriveAdapter(),
        photos=FakeGooglePhotosAdapter(),
        temp_dir=str(tmp_path),
    )
    asyncio.run(process_use_case.execute(job, worker_id="worker-1"))
    db_session.commit()

    stored = SqlAlchemyJobRepository(db_session).get_by_id(job.id)
    assert stored is not None
    assert stored.status == "failed"
    assert stored.last_error_code == "MIGRATION_ITEM_NOT_FOUND"


def test_an_ambiguous_media_item_failure_completes_the_job_but_flags_manual_action(
    db_session: Session, tmp_path
) -> None:
    """09-google-api.md SS71: this outcome is a resolved business state, not
    a technical job failure — the job succeeds even though the item needs
    manual review."""
    user_id = _seed_user(db_session)
    photos = FakeGooglePhotosAdapter()
    item = _prepare_ready_item(db_session, user_id, photos=photos)
    job = _claim_process_media_item_job(db_session)

    drive = FakeGoogleDriveAdapter()
    drive.add_file(
        id=item.google_drive_file_id,
        name=item.file_name,
        parent_id="drive-folder-1",
        size_bytes=len(FILE_CONTENT),
        md5_checksum=hashlib.md5(FILE_CONTENT).hexdigest(),
        content=FILE_CONTENT,
    )
    photos.simulate_media_item_create_ambiguous_failure = True
    process_use_case = _make_process_use_case(
        db_session, drive=drive, photos=photos, temp_dir=str(tmp_path)
    )
    asyncio.run(process_use_case.execute(job, worker_id="worker-1"))
    db_session.commit()

    stored_job = SqlAlchemyJobRepository(db_session).get_by_id(job.id)
    assert stored_job is not None
    assert stored_job.status == "completed"

    stored_item = SqlAlchemyMigrationItemRepository(db_session).get_by_id(item.id)
    assert stored_item is not None
    assert stored_item.status == "manual_action_required"
