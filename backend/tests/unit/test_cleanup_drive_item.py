import asyncio
import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy.orm import Session

from app.application.use_cases.cleanup_drive_item import CleanupDriveItemUseCase
from app.application.use_cases.recalculate_upload_progress import RecalculateUploadProgressUseCase
from app.domain.entities import AuditEvent, Migration, MigrationFolder, MigrationItem, User
from app.domain.errors import (
    AuthorizationError,
    ConflictError,
    NotFoundError,
    TemporaryProviderError,
)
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


def _seed_uploaded_item(
    db_session: Session,
    user_id: str,
    *,
    cleanup_enabled: bool = True,
    with_confirmation_event: bool = True,
    item_status: str = "uploaded",
) -> tuple[Migration, MigrationFolder, MigrationItem]:
    """Builds a migration/folder/item tree that starts directly at
    `uploaded` — `CleanupDriveItemUseCase` only reads `migration.user_id`/
    `is_cleanup_enabled` and the item's own fields, so it doesn't need the
    full Phase 3-6 pipeline `test_process_media_item.py` drives through."""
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
        is_cleanup_enabled=cleanup_enabled,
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
        status=item_status,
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
    db_session.flush()  # MigrationItemRepository.create() doesn't flush itself

    if with_confirmation_event:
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
    db_session.commit()
    return migration, folder, item


def _make_use_case(
    db_session: Session, *, drive: FakeGoogleDriveAdapter
) -> CleanupDriveItemUseCase:
    recalculate_progress = RecalculateUploadProgressUseCase(
        migration_repository=SqlAlchemyMigrationRepository(db_session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(db_session),
        migration_item_repository=SqlAlchemyMigrationItemRepository(db_session),
        job_repository=SqlAlchemyJobRepository(db_session),
        application_settings_repository=SqlAlchemyApplicationSettingsRepository(db_session),
        default_max_attempts=5,
        clock=FakeClock(NOW),
    )
    return CleanupDriveItemUseCase(
        migration_repository=SqlAlchemyMigrationRepository(db_session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(db_session),
        migration_item_repository=SqlAlchemyMigrationItemRepository(db_session),
        audit_event_repository=SqlAlchemyAuditEventRepository(db_session),
        drive_port=drive,
        token_service=_FakeTokenService(),
        recalculate_progress_use_case=recalculate_progress,
        clock=FakeClock(NOW),
    )


def _add_drive_file(drive: FakeGoogleDriveAdapter, item: MigrationItem) -> None:
    drive.add_file(id=item.google_drive_file_id, name=item.file_name, parent_id="drive-folder-1")


def test_moves_the_drive_file_to_trash_and_marks_the_item_completed(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    _migration, folder, item = _seed_uploaded_item(db_session, user_id)
    drive = FakeGoogleDriveAdapter()
    _add_drive_file(drive, item)
    use_case = _make_use_case(db_session, drive=drive)

    asyncio.run(use_case.execute(migration_item_id=item.id))
    db_session.commit()

    stored = SqlAlchemyMigrationItemRepository(db_session).get_by_id(item.id)
    assert stored is not None
    assert stored.status == "completed"
    assert stored.trashed_at is not None
    assert stored.completed_at is not None
    assert drive._files[item.google_drive_file_id].trashed is True  # noqa: SLF001

    refreshed_folder = SqlAlchemyMigrationFolderRepository(db_session).get_by_id(folder.id)
    assert refreshed_folder is not None
    assert refreshed_folder.status == "completed"


def test_is_idempotent_when_the_item_is_already_completed(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    _migration, _folder, item = _seed_uploaded_item(db_session, user_id, item_status="completed")
    drive = FakeGoogleDriveAdapter()
    use_case = _make_use_case(db_session, drive=drive)

    asyncio.run(use_case.execute(migration_item_id=item.id))  # must not raise or call Drive

    assert drive.last_access_token is None


def test_reconciles_an_ambiguous_result_that_actually_succeeded(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    _migration, _folder, item = _seed_uploaded_item(db_session, user_id)
    drive = FakeGoogleDriveAdapter()
    _add_drive_file(drive, item)
    drive.simulate_trash_ambiguous_failure = True
    drive.mark_trashed_externally(item.google_drive_file_id)
    use_case = _make_use_case(db_session, drive=drive)

    asyncio.run(use_case.execute(migration_item_id=item.id))
    db_session.commit()

    stored = SqlAlchemyMigrationItemRepository(db_session).get_by_id(item.id)
    assert stored is not None
    assert stored.status == "completed"


def test_reconciles_an_ambiguous_result_that_did_not_happen_and_reraises(
    db_session: Session,
) -> None:
    user_id = _seed_user(db_session)
    _migration, _folder, item = _seed_uploaded_item(db_session, user_id)
    drive = FakeGoogleDriveAdapter()
    _add_drive_file(drive, item)
    drive.simulate_trash_ambiguous_failure = True
    use_case = _make_use_case(db_session, drive=drive)

    with pytest.raises(TemporaryProviderError):
        asyncio.run(use_case.execute(migration_item_id=item.id))
    db_session.commit()

    stored = SqlAlchemyMigrationItemRepository(db_session).get_by_id(item.id)
    assert stored is not None
    assert stored.status == "trashing_source"  # left retryable, upload untouched


def test_permission_denied_propagates_for_the_job_wrapper_to_handle(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    _migration, _folder, item = _seed_uploaded_item(db_session, user_id)
    drive = FakeGoogleDriveAdapter()
    _add_drive_file(drive, item)
    drive.deny_permission = True
    use_case = _make_use_case(db_session, drive=drive)

    with pytest.raises(AuthorizationError):
        asyncio.run(use_case.execute(migration_item_id=item.id))


def test_source_not_found_propagates_for_the_job_wrapper_to_handle(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    _migration, _folder, item = _seed_uploaded_item(db_session, user_id)
    drive = FakeGoogleDriveAdapter()
    _add_drive_file(drive, item)
    drive.simulate_trash_not_found = True
    use_case = _make_use_case(db_session, drive=drive)

    with pytest.raises(NotFoundError):
        asyncio.run(use_case.execute(migration_item_id=item.id))


def test_rejects_cleanup_when_it_was_not_approved_for_the_migration(db_session: Session) -> None:
    """Rule 1 (08-testes.md SS7): a Drive trash operation must never
    execute when cleanup was not explicitly approved."""
    user_id = _seed_user(db_session)
    _migration, _folder, item = _seed_uploaded_item(db_session, user_id, cleanup_enabled=False)
    drive = FakeGoogleDriveAdapter()
    _add_drive_file(drive, item)
    use_case = _make_use_case(db_session, drive=drive)

    with pytest.raises(ConflictError):
        asyncio.run(use_case.execute(migration_item_id=item.id))
    assert drive.last_access_token is None  # never even attempted the Drive call


def test_rejects_cleanup_when_no_confirmation_audit_event_exists(db_session: Session) -> None:
    """Rule 1 (08-testes.md SS7): a Drive trash operation must never
    execute when the upload confirmation audit event was not committed."""
    user_id = _seed_user(db_session)
    _migration, _folder, item = _seed_uploaded_item(
        db_session, user_id, with_confirmation_event=False
    )
    drive = FakeGoogleDriveAdapter()
    _add_drive_file(drive, item)
    use_case = _make_use_case(db_session, drive=drive)

    with pytest.raises(ConflictError):
        asyncio.run(use_case.execute(migration_item_id=item.id))
    assert drive.last_access_token is None
