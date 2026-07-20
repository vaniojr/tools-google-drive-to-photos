import asyncio
import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.use_cases.confirm_migration import ConfirmMigrationUseCase
from app.application.use_cases.create_album import CreateAlbumUseCase
from app.application.use_cases.create_migration_draft import (
    CreateMigrationDraftUseCase,
    SelectedFolder,
)
from app.application.use_cases.generate_dry_run import GenerateDryRunUseCase
from app.application.use_cases.inventory_folder import InventoryFolderUseCase
from app.domain.entities import AppAlbum, ApplicationSettings, MigrationFolder, User
from app.domain.errors import NotFoundError, TemporaryProviderError
from app.infrastructure.database.models.job import JobModel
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
            max_retry_attempts=5,
            language="pt",
            timezone=None,
            created_at=NOW,
            updated_at=NOW,
        )
    )
    db_session.commit()
    return user_id


def _confirm_a_migration_with_one_folder(
    db_session: Session,
    user_id: str,
    *,
    drive_folder_id: str = "drive-folder-1",
    name: str = "Japan",
) -> MigrationFolder:
    """Drives a migration all the way through confirmation, reusing the real
    Phase 3/4/5 use cases, so this folder's `create_album` job is queued
    exactly like it would be in production."""
    drive = FakeGoogleDriveAdapter()
    drive.add_file(id="file-1", name="a.jpg", parent_id=drive_folder_id)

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
        selected_folders=[SelectedFolder(drive_folder_id=drive_folder_id, name=name)],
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

    # The helper drove inventory directly rather than through the job
    # queue, so its `inventory_migration` job row is still `pending` and
    # would otherwise be the next thing `claim_next` returns — mark it
    # completed, exactly as `ProcessInventoryJobUseCase` would have.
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
        migration_id=migration.id, user_id=user_id, confirmation_version=1, cleanup_enabled=True
    )
    db_session.commit()

    return SqlAlchemyMigrationFolderRepository(db_session).get_by_id(folder.id)


def _make_use_case(db_session: Session, photos: FakeGooglePhotosAdapter) -> CreateAlbumUseCase:
    return CreateAlbumUseCase(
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
    )


def test_creates_an_album_and_persists_it(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    folder = _confirm_a_migration_with_one_folder(db_session, user_id)
    assert folder is not None

    photos = FakeGooglePhotosAdapter()
    asyncio.run(_make_use_case(db_session, photos).execute(migration_folder_id=folder.id))
    db_session.commit()

    stored_folder = SqlAlchemyMigrationFolderRepository(db_session).get_by_id(folder.id)
    assert stored_folder is not None
    # "processing", not "album_created" — Phase 6 immediately queues item
    # jobs once the album exists (07-roadmap.md).
    assert stored_folder.status == "processing"
    assert stored_folder.target_album_id is not None

    album = SqlAlchemyAlbumRepository(db_session).get_by_id(stored_folder.target_album_id)
    assert album is not None
    assert album.title == "Japan"
    assert album.user_id == user_id
    assert album.source_drive_folder_name == "Japan"

    item_jobs = (
        db_session.execute(select(JobModel).where(JobModel.job_type == "process_media_item"))
        .scalars()
        .all()
    )
    assert len(item_jobs) == 1
    assert item_jobs[0].migration_folder_id == folder.id
    assert album.status == "active"


def test_is_idempotent_when_the_folder_already_has_an_album(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    folder = _confirm_a_migration_with_one_folder(db_session, user_id)
    photos = FakeGooglePhotosAdapter()
    use_case = _make_use_case(db_session, photos)
    asyncio.run(use_case.execute(migration_folder_id=folder.id))
    db_session.commit()

    # Re-executing (e.g. a re-delivered job) must not create a second album.
    asyncio.run(use_case.execute(migration_folder_id=folder.id))
    db_session.commit()

    albums = SqlAlchemyAlbumRepository(db_session).list_by_user_id(user_id)
    assert len(albums) == 1


def test_reconciles_an_album_created_despite_a_timed_out_response(db_session: Session) -> None:
    """09-google-api.md SS72: the create request may have reached Google
    even though the local call raised — the use case must find and reuse
    that album instead of creating a duplicate."""
    user_id = _seed_user(db_session)
    folder = _confirm_a_migration_with_one_folder(db_session, user_id)
    photos = FakeGooglePhotosAdapter()
    photos.simulate_timeout_after_creating("Japan")

    asyncio.run(_make_use_case(db_session, photos).execute(migration_folder_id=folder.id))
    db_session.commit()

    stored_folder = SqlAlchemyMigrationFolderRepository(db_session).get_by_id(folder.id)
    assert stored_folder is not None
    assert stored_folder.status == "processing"

    albums = SqlAlchemyAlbumRepository(db_session).list_by_user_id(user_id)
    assert len(albums) == 1  # reconciled, not duplicated
    assert albums[0].title == "Japan"


def test_reconciliation_skips_a_same_titled_album_already_linked_elsewhere(
    db_session: Session,
) -> None:
    """Two folders across different migrations can legitimately plan the
    same title ("Japan") after DEC-051 seeding fails to prevent a collision
    (e.g. a race between two migrations). When reconciling a timed-out
    request, an already-locally-claimed candidate with a matching title must
    never be stolen — reconciliation must keep looking and link the correct,
    still-unclaimed remote album instead."""
    user_id = _seed_user(db_session)
    folder = _confirm_a_migration_with_one_folder(db_session, user_id)
    photos = FakeGooglePhotosAdapter()
    photos.seed_existing_album(id="already-claimed", title="Japan")
    SqlAlchemyAlbumRepository(db_session).create(
        AppAlbum(
            id=str(uuid.uuid4()),
            user_id=user_id,
            google_photos_album_id="already-claimed",
            title="Japan",
            media_item_count=0,
            status="active",
            created_at=NOW,
            updated_at=NOW,
        )
    )
    db_session.commit()
    # Simulates *this* folder's own request timing out, which still creates
    # a genuinely unclaimed remote album with the same title.
    photos.simulate_timeout_after_creating("Japan")

    asyncio.run(_make_use_case(db_session, photos).execute(migration_folder_id=folder.id))
    db_session.commit()

    stored_folder = SqlAlchemyMigrationFolderRepository(db_session).get_by_id(folder.id)
    assert stored_folder is not None
    assert stored_folder.status == "processing"
    assert stored_folder.target_album_id is not None
    reconciled_album = SqlAlchemyAlbumRepository(db_session).get_by_id(
        stored_folder.target_album_id
    )
    assert reconciled_album is not None
    assert reconciled_album.google_photos_album_id != "already-claimed"


def test_propagates_the_failure_when_no_unclaimed_candidate_reconciles(
    db_session: Session,
) -> None:
    """If every same-titled remote album is already claimed locally, the
    ambiguous timeout cannot be resolved — the original failure must
    propagate so the job scheduler retries it."""
    user_id = _seed_user(db_session)
    folder = _confirm_a_migration_with_one_folder(db_session, user_id)
    SqlAlchemyAlbumRepository(db_session).create(
        AppAlbum(
            id=str(uuid.uuid4()),
            user_id=user_id,
            google_photos_album_id="already-claimed",
            title="Japan",
            media_item_count=0,
            status="active",
            created_at=NOW,
            updated_at=NOW,
        )
    )
    db_session.commit()

    class _AlwaysAmbiguousPhotosAdapter(FakeGooglePhotosAdapter):
        async def create_album(self, *, access_token: str, title: str):
            raise TemporaryProviderError(
                "Simulated ambiguous failure.", code="PHOTOS_ALBUM_CREATE_FAILED"
            )

    ambiguous_photos = _AlwaysAmbiguousPhotosAdapter()
    ambiguous_photos.seed_existing_album(id="already-claimed", title="Japan")

    with pytest.raises(TemporaryProviderError):
        asyncio.run(
            _make_use_case(db_session, ambiguous_photos).execute(migration_folder_id=folder.id)
        )


def test_raises_not_found_for_an_unknown_folder(db_session: Session) -> None:
    photos = FakeGooglePhotosAdapter()
    with pytest.raises(NotFoundError):
        asyncio.run(
            _make_use_case(db_session, photos).execute(migration_folder_id="does-not-exist")
        )
