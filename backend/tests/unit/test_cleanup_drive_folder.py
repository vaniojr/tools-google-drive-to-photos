import asyncio
import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.use_cases.cleanup_drive_folder import CleanupDriveFolderUseCase
from app.domain.entities import Migration, MigrationFolder, User
from app.domain.errors import (
    AuthorizationError,
    ConflictError,
    TemporaryProviderError,
)
from app.infrastructure.database.models.audit_event import AuditEventModel
from app.infrastructure.database.repositories.audit_event_repository import (
    SqlAlchemyAuditEventRepository,
)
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


def _seed_completed_folder(
    db_session: Session,
    user_id: str,
    *,
    cleanup_enabled: bool = True,
    folder_status: str = "completed",
) -> tuple[Migration, MigrationFolder]:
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
        is_cleanup_enabled=cleanup_enabled,
        created_at=NOW,
        updated_at=NOW,
    )
    SqlAlchemyMigrationRepository(db_session).create(migration)

    folder = MigrationFolder(
        id=str(uuid.uuid4()),
        migration_id=migration.id,
        google_drive_folder_id=FOLDER_DRIVE_ID,
        source_name="Japan",
        status=folder_status,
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
    db_session.commit()
    return migration, folder


def _make_use_case(
    db_session: Session, *, drive: FakeGoogleDriveAdapter
) -> CleanupDriveFolderUseCase:
    return CleanupDriveFolderUseCase(
        migration_repository=SqlAlchemyMigrationRepository(db_session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(db_session),
        audit_event_repository=SqlAlchemyAuditEventRepository(db_session),
        drive_port=drive,
        token_service=_FakeTokenService(),
        clock=FakeClock(NOW),
    )


def test_moves_the_empty_folder_to_trash_and_marks_it(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    _migration, folder = _seed_completed_folder(db_session, user_id)
    drive = FakeGoogleDriveAdapter()
    drive.add_folder(id=FOLDER_DRIVE_ID, name="Japan", parent_id="root")
    use_case = _make_use_case(db_session, drive=drive)

    asyncio.run(use_case.execute(migration_folder_id=folder.id))
    db_session.commit()

    stored = SqlAlchemyMigrationFolderRepository(db_session).get_by_id(folder.id)
    assert stored is not None
    assert stored.trashed_at is not None
    assert drive._folders[FOLDER_DRIVE_ID].trashed is True  # noqa: SLF001

    event = db_session.execute(
        select(AuditEventModel).where(
            AuditEventModel.migration_folder_id == folder.id,
            AuditEventModel.event_type == "source_folder_trashed",
        )
    ).scalar_one_or_none()
    assert event is not None


def test_is_idempotent_when_already_trashed(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    _migration, folder = _seed_completed_folder(db_session, user_id)
    folder.mark_source_trashed(NOW)
    SqlAlchemyMigrationFolderRepository(db_session).update(folder)
    db_session.commit()
    drive = FakeGoogleDriveAdapter()
    use_case = _make_use_case(db_session, drive=drive)

    asyncio.run(use_case.execute(migration_folder_id=folder.id))

    assert drive.last_access_token is None  # never even called Drive


def test_skips_trashing_when_a_file_still_exists_on_a_fresh_listing(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    _migration, folder = _seed_completed_folder(db_session, user_id)
    drive = FakeGoogleDriveAdapter()
    drive.add_folder(id=FOLDER_DRIVE_ID, name="Japan", parent_id="root")
    # A file appeared in the Drive folder that this migration's own records
    # never knew about (added after confirmation, or simply un-inventoried).
    drive.add_file(id="surprise-file", name="surprise.jpg", parent_id=FOLDER_DRIVE_ID)
    use_case = _make_use_case(db_session, drive=drive)

    asyncio.run(use_case.execute(migration_folder_id=folder.id))
    db_session.commit()

    stored = SqlAlchemyMigrationFolderRepository(db_session).get_by_id(folder.id)
    assert stored is not None
    assert stored.trashed_at is None  # left alone, not trashed


def test_skips_trashing_when_a_subfolder_still_exists_on_a_fresh_listing(
    db_session: Session,
) -> None:
    user_id = _seed_user(db_session)
    _migration, folder = _seed_completed_folder(db_session, user_id)
    drive = FakeGoogleDriveAdapter()
    drive.add_folder(id=FOLDER_DRIVE_ID, name="Japan", parent_id="root")
    # Subfolders are never inventoried (07-roadmap.md Phase 3) — this one
    # was always invisible to the migration, and must never be dragged
    # into Trash by trashing its parent.
    drive.add_folder(id="surprise-subfolder", name="Osaka", parent_id=FOLDER_DRIVE_ID)
    use_case = _make_use_case(db_session, drive=drive)

    asyncio.run(use_case.execute(migration_folder_id=folder.id))
    db_session.commit()

    stored = SqlAlchemyMigrationFolderRepository(db_session).get_by_id(folder.id)
    assert stored is not None
    assert stored.trashed_at is None


def test_reconciles_an_ambiguous_result_that_actually_succeeded(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    _migration, folder = _seed_completed_folder(db_session, user_id)
    drive = FakeGoogleDriveAdapter()
    drive.add_folder(id=FOLDER_DRIVE_ID, name="Japan", parent_id="root")
    drive.simulate_trash_ambiguous_failure = True
    drive.mark_trashed_externally(FOLDER_DRIVE_ID)
    use_case = _make_use_case(db_session, drive=drive)

    asyncio.run(use_case.execute(migration_folder_id=folder.id))
    db_session.commit()

    stored = SqlAlchemyMigrationFolderRepository(db_session).get_by_id(folder.id)
    assert stored is not None
    assert stored.trashed_at is not None


def test_reconciles_an_ambiguous_result_that_did_not_happen_and_reraises(
    db_session: Session,
) -> None:
    user_id = _seed_user(db_session)
    _migration, folder = _seed_completed_folder(db_session, user_id)
    drive = FakeGoogleDriveAdapter()
    drive.add_folder(id=FOLDER_DRIVE_ID, name="Japan", parent_id="root")
    drive.simulate_trash_ambiguous_failure = True
    use_case = _make_use_case(db_session, drive=drive)

    with pytest.raises(TemporaryProviderError):
        asyncio.run(use_case.execute(migration_folder_id=folder.id))


def test_permission_denied_propagates_for_the_job_wrapper_to_handle(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    _migration, folder = _seed_completed_folder(db_session, user_id)
    drive = FakeGoogleDriveAdapter()
    drive.add_folder(id=FOLDER_DRIVE_ID, name="Japan", parent_id="root")
    drive.deny_permission = True
    use_case = _make_use_case(db_session, drive=drive)

    with pytest.raises(AuthorizationError):
        asyncio.run(use_case.execute(migration_folder_id=folder.id))


def test_rejects_when_the_folder_did_not_complete_cleanly(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    _migration, folder = _seed_completed_folder(
        db_session, user_id, folder_status="partially_completed"
    )
    drive = FakeGoogleDriveAdapter()
    use_case = _make_use_case(db_session, drive=drive)

    with pytest.raises(ConflictError):
        asyncio.run(use_case.execute(migration_folder_id=folder.id))
    assert drive.last_access_token is None


def test_rejects_when_cleanup_was_not_approved(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    _migration, folder = _seed_completed_folder(db_session, user_id, cleanup_enabled=False)
    drive = FakeGoogleDriveAdapter()
    use_case = _make_use_case(db_session, drive=drive)

    with pytest.raises(ConflictError):
        asyncio.run(use_case.execute(migration_folder_id=folder.id))
    assert drive.last_access_token is None
