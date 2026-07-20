import asyncio
import hashlib
import uuid
from datetime import UTC, datetime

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
from app.application.use_cases.recalculate_upload_progress import RecalculateUploadProgressUseCase
from app.domain.entities import ApplicationSettings, MigrationItem, User
from app.domain.errors import NotFoundError, PermanentProviderError, TemporaryProviderError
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
FILE_CONTENT = b"fake-jpeg-bytes-" * 200  # 3200 bytes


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
            max_retry_attempts=5,
            language="pt",
            timezone=None,
            created_at=NOW,
            updated_at=NOW,
        )
    )
    db_session.commit()
    return user_id


def _prepare_ready_item(
    db_session: Session,
    user_id: str,
    *,
    photos: FakeGooglePhotosAdapter,
    content: bytes = FILE_CONTENT,
    cleanup_enabled: bool = True,
) -> MigrationItem:
    """Drives a migration all the way through album creation, reusing the
    real Phase 3/4/5/6 use cases, leaving exactly one item in `ready` with
    its folder's album already persisted. `photos` must be the same fake
    instance the caller later uses to process the item — a real Google
    Photos account has one consistent set of albums, and using two
    separate fakes would hide bugs like passing the wrong album id (a real
    regression this project hit during Phase 6 manual validation)."""
    return _prepare_ready_items(
        db_session, user_id, photos=photos, contents=[content], cleanup_enabled=cleanup_enabled
    )[0]


def _prepare_ready_items(
    db_session: Session,
    user_id: str,
    *,
    photos: FakeGooglePhotosAdapter,
    contents: list[bytes],
    cleanup_enabled: bool = True,
) -> list[MigrationItem]:
    """Same as `_prepare_ready_item`, but seeds one file per entry in
    `contents`, all inside the same folder/album — used to assert the
    album's `media_item_count` is recomputed correctly across multiple
    items rather than incremented in place (see
    `AppAlbum.apply_media_item_count`)."""
    drive = FakeGoogleDriveAdapter()
    for index, content in enumerate(contents):
        drive.add_file(
            id=f"file-{index}",
            name=f"{index}.jpg",
            parent_id="drive-folder-1",
            mime_type="image/jpeg",
            size_bytes=len(content),
            md5_checksum=hashlib.md5(content).hexdigest(),
            content=content,
        )

    create_use_case = CreateMigrationDraftUseCase(
        migration_repository=SqlAlchemyMigrationRepository(db_session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(db_session),
        job_repository=SqlAlchemyJobRepository(db_session),
        application_settings_repository=SqlAlchemyApplicationSettingsRepository(db_session),
        clock=FakeClock(NOW),
        default_max_attempts=5,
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
        default_max_attempts=5,
    ).execute(
        migration_id=migration.id,
        user_id=user_id,
        confirmation_version=1,
        cleanup_enabled=cleanup_enabled,
    )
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
            default_max_attempts=5,
        ).execute(migration_folder_id=folder.id)
    )
    db_session.commit()

    # `CreateAlbumUseCase` was driven directly above (not through its job
    # wrapper), leaving both the `create_album` job `ConfirmMigrationUseCase`
    # queued and the `process_media_item` jobs it just queued itself still
    # pending — drained here so they don't sit ahead of the
    # `cleanup_drive_item` job a later `ProcessMediaItemUseCase.execute()`
    # call queues (`claim_next` orders by `available_at`, oldest first).
    while True:
        stale_job = job_repository.claim_next(worker_id="setup", now=NOW, lease_seconds=120)
        if stale_job is None:
            break
        stale_job.mark_completed(NOW)
        job_repository.persist_result(stale_job, worker_id="setup")
    db_session.commit()

    items = SqlAlchemyMigrationItemRepository(db_session).list_by_folder_id(folder.id)
    assert all(item.status == "ready" for item in items)
    return items


def _make_use_case(
    db_session: Session,
    *,
    drive: FakeGoogleDriveAdapter,
    photos: FakeGooglePhotosAdapter,
    temp_dir: str,
    resumable_threshold_bytes: int = 50 * 1024 * 1024,
) -> ProcessMediaItemUseCase:
    recalculate_progress = RecalculateUploadProgressUseCase(
        migration_repository=SqlAlchemyMigrationRepository(db_session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(db_session),
        migration_item_repository=SqlAlchemyMigrationItemRepository(db_session),
        job_repository=SqlAlchemyJobRepository(db_session),
        application_settings_repository=SqlAlchemyApplicationSettingsRepository(db_session),
        default_max_attempts=5,
        clock=FakeClock(NOW),
    )
    return ProcessMediaItemUseCase(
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
        resumable_threshold_bytes=resumable_threshold_bytes,
        default_max_attempts=5,
        clock=FakeClock(NOW),
    )


def test_downloads_uploads_and_creates_media_item_then_marks_uploaded(
    db_session: Session, tmp_path
) -> None:
    user_id = _seed_user(db_session)
    photos = FakeGooglePhotosAdapter()
    item = _prepare_ready_item(db_session, user_id, photos=photos)
    drive = FakeGoogleDriveAdapter()
    drive.add_file(
        id=item.google_drive_file_id,
        name=item.file_name,
        parent_id="drive-folder-1",
        mime_type="image/jpeg",
        size_bytes=len(FILE_CONTENT),
        md5_checksum=hashlib.md5(FILE_CONTENT).hexdigest(),
        content=FILE_CONTENT,
    )
    use_case = _make_use_case(db_session, drive=drive, photos=photos, temp_dir=str(tmp_path))

    asyncio.run(use_case.execute(migration_item_id=item.id))
    db_session.commit()

    stored = SqlAlchemyMigrationItemRepository(db_session).get_by_id(item.id)
    assert stored is not None
    assert stored.status == "uploaded"
    assert stored.google_photos_media_item_id is not None
    assert stored.uploaded_at is not None
    assert photos.created_media_items[-1]["file_name"] == item.file_name

    folder = SqlAlchemyMigrationFolderRepository(db_session).get_by_id(item.migration_folder_id)
    assert folder is not None
    assert folder.completed_file_count == 1

    # The Drive Trash precondition (09-google-api.md SS35) this use case
    # is responsible for: the confirmation audit event must exist before
    # cleanup may ever be requested.
    assert SqlAlchemyAuditEventRepository(db_session).exists_for_item(
        migration_item_id=item.id, event_type="item_confirmation_persisted"
    )
    queued_job = SqlAlchemyJobRepository(db_session).claim_next(
        worker_id="test", now=NOW, lease_seconds=120
    )
    assert queued_job is not None
    assert queued_job.job_type == "cleanup_drive_item"
    assert queued_job.migration_item_id == item.id

    migration = SqlAlchemyMigrationRepository(db_session).get_by_id(folder.migration_id)
    assert migration is not None
    assert migration.completed_file_count == 1
    assert migration.processed_bytes == len(FILE_CONTENT)

    assert folder.target_album_id is not None
    album = SqlAlchemyAlbumRepository(db_session).get_by_id(folder.target_album_id)
    assert album is not None
    assert album.media_item_count == 1


def test_marks_the_item_completed_directly_when_cleanup_is_not_enabled(
    db_session: Session, tmp_path
) -> None:
    user_id = _seed_user(db_session)
    photos = FakeGooglePhotosAdapter()
    item = _prepare_ready_item(db_session, user_id, photos=photos, cleanup_enabled=False)
    drive = FakeGoogleDriveAdapter()
    drive.add_file(
        id=item.google_drive_file_id,
        name=item.file_name,
        parent_id="drive-folder-1",
        mime_type="image/jpeg",
        size_bytes=len(FILE_CONTENT),
        md5_checksum=hashlib.md5(FILE_CONTENT).hexdigest(),
        content=FILE_CONTENT,
    )
    use_case = _make_use_case(db_session, drive=drive, photos=photos, temp_dir=str(tmp_path))

    asyncio.run(use_case.execute(migration_item_id=item.id))
    db_session.commit()

    stored = SqlAlchemyMigrationItemRepository(db_session).get_by_id(item.id)
    assert stored is not None
    assert stored.status == "completed"

    # No Drive Trash work was ever requested for this item.
    no_job = SqlAlchemyJobRepository(db_session).claim_next(
        worker_id="test", now=NOW, lease_seconds=120
    )
    assert no_job is None


def test_media_item_count_reflects_all_uploaded_items_in_the_folder(
    db_session: Session, tmp_path
) -> None:
    """Regression test: `AppAlbum.media_item_count` must be recomputed from
    `migration_items`, not incremented in place. An in-place `+= 1`
    (tried first, then reverted) loses updates once two `process_media_item`
    jobs for the same album run in different DB sessions — each reads the
    same starting count and both write back the same `+1`. Processing two
    items here and asserting the count reaches 2 would not by itself catch
    a concurrent lost update, but it does catch a naive recompute mistake
    (e.g. counting only the last-processed item)."""
    user_id = _seed_user(db_session)
    photos = FakeGooglePhotosAdapter()
    other_content = b"fake-jpeg-bytes-2-" * 200
    items = _prepare_ready_items(
        db_session, user_id, photos=photos, contents=[FILE_CONTENT, other_content]
    )
    drive = FakeGoogleDriveAdapter()
    for item, content in zip(items, [FILE_CONTENT, other_content], strict=True):
        drive.add_file(
            id=item.google_drive_file_id,
            name=item.file_name,
            parent_id="drive-folder-1",
            mime_type="image/jpeg",
            size_bytes=len(content),
            md5_checksum=hashlib.md5(content).hexdigest(),
            content=content,
        )
    use_case = _make_use_case(db_session, drive=drive, photos=photos, temp_dir=str(tmp_path))

    for item in items:
        asyncio.run(use_case.execute(migration_item_id=item.id))
        db_session.commit()

    folder = SqlAlchemyMigrationFolderRepository(db_session).get_by_id(items[0].migration_folder_id)
    assert folder is not None
    assert folder.target_album_id is not None
    album = SqlAlchemyAlbumRepository(db_session).get_by_id(folder.target_album_id)
    assert album is not None
    assert album.media_item_count == 2


def test_creates_the_media_item_using_the_real_google_photos_album_id(
    db_session: Session, tmp_path
) -> None:
    """Regression test: `folder.target_album_id` is our own internal
    `app_albums.id` (05-modelo-dados.md SS14), never Google's album id —
    passing it straight through to `create_media_item` is exactly the bug
    that made every real upload fail with `400 Bad Request` during Phase 6
    manual validation. The correct value is `AppAlbum.google_photos_album_id`."""
    user_id = _seed_user(db_session)
    photos = FakeGooglePhotosAdapter()
    item = _prepare_ready_item(db_session, user_id, photos=photos)
    drive = FakeGoogleDriveAdapter()
    drive.add_file(
        id=item.google_drive_file_id,
        name=item.file_name,
        parent_id="drive-folder-1",
        size_bytes=len(FILE_CONTENT),
        md5_checksum=hashlib.md5(FILE_CONTENT).hexdigest(),
        content=FILE_CONTENT,
    )
    use_case = _make_use_case(db_session, drive=drive, photos=photos, temp_dir=str(tmp_path))

    folder = SqlAlchemyMigrationFolderRepository(db_session).get_by_id(item.migration_folder_id)
    assert folder is not None and folder.target_album_id is not None
    album = SqlAlchemyAlbumRepository(db_session).get_by_id(folder.target_album_id)
    assert album is not None

    asyncio.run(use_case.execute(migration_item_id=item.id))

    assert photos.created_media_items[-1]["album_id"] == album.google_photos_album_id
    assert photos.created_media_items[-1]["album_id"] != folder.target_album_id


def test_uses_resumable_upload_for_large_files(db_session: Session, tmp_path) -> None:
    user_id = _seed_user(db_session)
    photos = FakeGooglePhotosAdapter()
    item = _prepare_ready_item(db_session, user_id, photos=photos)
    drive = FakeGoogleDriveAdapter()
    drive.add_file(
        id=item.google_drive_file_id,
        name=item.file_name,
        parent_id="drive-folder-1",
        mime_type="image/jpeg",
        size_bytes=len(FILE_CONTENT),
        md5_checksum=hashlib.md5(FILE_CONTENT).hexdigest(),
        content=FILE_CONTENT,
    )
    # Threshold well below the fixture's content size forces the chunked path.
    use_case = _make_use_case(
        db_session, drive=drive, photos=photos, temp_dir=str(tmp_path), resumable_threshold_bytes=10
    )

    asyncio.run(use_case.execute(migration_item_id=item.id))
    db_session.commit()

    assert photos.last_resumable_offset is not None
    stored = SqlAlchemyMigrationItemRepository(db_session).get_by_id(item.id)
    assert stored is not None
    assert stored.status == "uploaded"


def test_checksum_mismatch_raises_and_leaves_the_item_retryable(
    db_session: Session, tmp_path
) -> None:
    user_id = _seed_user(db_session)
    photos = FakeGooglePhotosAdapter()
    item = _prepare_ready_item(db_session, user_id, photos=photos)
    drive = FakeGoogleDriveAdapter()
    # Drive now serves different bytes than what was recorded during
    # inventory — the checksum on file must catch this.
    drive.add_file(
        id=item.google_drive_file_id,
        name=item.file_name,
        parent_id="drive-folder-1",
        size_bytes=len(FILE_CONTENT),
        md5_checksum=hashlib.md5(FILE_CONTENT).hexdigest(),
        content=b"different-bytes-entirely",
    )
    use_case = _make_use_case(db_session, drive=drive, photos=photos, temp_dir=str(tmp_path))

    with pytest.raises(TemporaryProviderError) as exc_info:
        asyncio.run(use_case.execute(migration_item_id=item.id))

    assert exc_info.value.code == "DRIVE_DOWNLOAD_FAILED"


def test_ambiguous_media_item_creation_failure_requires_manual_action(
    db_session: Session, tmp_path
) -> None:
    """09-google-api.md SS71: unlike albums, there is no way to reconcile a
    media item by correlation — an ambiguous failure must go straight to
    `manual_action_required`, never a blind retry."""
    user_id = _seed_user(db_session)
    photos = FakeGooglePhotosAdapter()
    item = _prepare_ready_item(db_session, user_id, photos=photos)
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
    use_case = _make_use_case(db_session, drive=drive, photos=photos, temp_dir=str(tmp_path))

    asyncio.run(use_case.execute(migration_item_id=item.id))  # must not raise
    db_session.commit()

    stored = SqlAlchemyMigrationItemRepository(db_session).get_by_id(item.id)
    assert stored is not None
    assert stored.status == "manual_action_required"
    assert stored.last_error_code == "PHOTOS_MEDIA_ITEM_CREATE_FAILED"
    assert stored.is_retryable is False


def test_certain_media_item_creation_failure_propagates_for_normal_retry(
    db_session: Session, tmp_path
) -> None:
    user_id = _seed_user(db_session)
    photos = FakeGooglePhotosAdapter()
    item = _prepare_ready_item(db_session, user_id, photos=photos)
    drive = FakeGoogleDriveAdapter()
    drive.add_file(
        id=item.google_drive_file_id,
        name=item.file_name,
        parent_id="drive-folder-1",
        size_bytes=len(FILE_CONTENT),
        md5_checksum=hashlib.md5(FILE_CONTENT).hexdigest(),
        content=FILE_CONTENT,
    )
    photos.simulate_media_item_create_failure = True
    use_case = _make_use_case(db_session, drive=drive, photos=photos, temp_dir=str(tmp_path))

    with pytest.raises(PermanentProviderError):
        asyncio.run(use_case.execute(migration_item_id=item.id))

    # Not silently swallowed into manual_action_required — the job wrapper
    # (tested separately) decides retry vs failure for this class of error.
    stored = SqlAlchemyMigrationItemRepository(db_session).get_by_id(item.id)
    assert stored is not None
    assert stored.status == "creating_media_item"


def test_is_idempotent_when_the_item_is_already_uploaded(db_session: Session, tmp_path) -> None:
    user_id = _seed_user(db_session)
    photos = FakeGooglePhotosAdapter()
    item = _prepare_ready_item(db_session, user_id, photos=photos)
    drive = FakeGoogleDriveAdapter()
    drive.add_file(
        id=item.google_drive_file_id,
        name=item.file_name,
        parent_id="drive-folder-1",
        size_bytes=len(FILE_CONTENT),
        md5_checksum=hashlib.md5(FILE_CONTENT).hexdigest(),
        content=FILE_CONTENT,
    )
    use_case = _make_use_case(db_session, drive=drive, photos=photos, temp_dir=str(tmp_path))
    asyncio.run(use_case.execute(migration_item_id=item.id))
    db_session.commit()

    asyncio.run(use_case.execute(migration_item_id=item.id))  # re-executes without raising

    assert len(photos.created_media_items) == 1  # no second upload/media item


def test_raises_not_found_for_an_unknown_item(db_session: Session, tmp_path) -> None:
    use_case = _make_use_case(
        db_session,
        drive=FakeGoogleDriveAdapter(),
        photos=FakeGooglePhotosAdapter(),
        temp_dir=str(tmp_path),
    )

    with pytest.raises(NotFoundError):
        asyncio.run(use_case.execute(migration_item_id="does-not-exist"))


def test_deletes_the_temp_file_after_a_successful_upload(db_session: Session, tmp_path) -> None:
    user_id = _seed_user(db_session)
    photos = FakeGooglePhotosAdapter()
    item = _prepare_ready_item(db_session, user_id, photos=photos)
    drive = FakeGoogleDriveAdapter()
    drive.add_file(
        id=item.google_drive_file_id,
        name=item.file_name,
        parent_id="drive-folder-1",
        size_bytes=len(FILE_CONTENT),
        md5_checksum=hashlib.md5(FILE_CONTENT).hexdigest(),
        content=FILE_CONTENT,
    )
    use_case = _make_use_case(db_session, drive=drive, photos=photos, temp_dir=str(tmp_path))

    asyncio.run(use_case.execute(migration_item_id=item.id))

    folder = SqlAlchemyMigrationFolderRepository(db_session).get_by_id(item.migration_folder_id)
    assert folder is not None
    temp_path = TemporaryStorageManager(base_dir=str(tmp_path), max_bytes=10**9).path_for(
        migration_id=folder.migration_id, item_id=item.id
    )
    assert not temp_path.exists()


def test_deletes_the_temp_file_after_a_download_failure(db_session: Session, tmp_path) -> None:
    user_id = _seed_user(db_session)
    photos = FakeGooglePhotosAdapter()
    item = _prepare_ready_item(db_session, user_id, photos=photos)
    drive = FakeGoogleDriveAdapter()
    drive.add_file(
        id=item.google_drive_file_id,
        name=item.file_name,
        parent_id="drive-folder-1",
        size_bytes=len(FILE_CONTENT),
        md5_checksum=hashlib.md5(FILE_CONTENT).hexdigest(),
        content=FILE_CONTENT,
    )
    drive.simulate_download_interrupted_after_bytes = 10
    use_case = _make_use_case(db_session, drive=drive, photos=photos, temp_dir=str(tmp_path))

    with pytest.raises(TemporaryProviderError):
        asyncio.run(use_case.execute(migration_item_id=item.id))

    folder = SqlAlchemyMigrationFolderRepository(db_session).get_by_id(item.migration_folder_id)
    assert folder is not None
    temp_file = TemporaryStorageManager(base_dir=str(tmp_path), max_bytes=10**9).path_for(
        migration_id=folder.migration_id, item_id=item.id
    )
    assert not temp_file.exists()
