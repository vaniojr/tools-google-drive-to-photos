import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy.orm import Session

from app.application.use_cases.create_migration_draft import (
    CreateMigrationDraftUseCase,
    SelectedFolder,
)
from app.domain.entities import ApplicationSettings, User
from app.domain.errors import ConflictError, ValidationError
from app.infrastructure.database.repositories.application_settings_repository import (
    SqlAlchemyApplicationSettingsRepository,
)
from app.infrastructure.database.repositories.job_repository import SqlAlchemyJobRepository
from app.infrastructure.database.repositories.migration_folder_repository import (
    SqlAlchemyMigrationFolderRepository,
)
from app.infrastructure.database.repositories.migration_repository import (
    SqlAlchemyMigrationRepository,
)
from app.infrastructure.database.repositories.user_repository import SqlAlchemyUserRepository
from tests.support import FakeClock

pytestmark = pytest.mark.unit

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def _seed_user(db_session: Session, *, max_retry_attempts: int = 5) -> str:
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
            max_retry_attempts=max_retry_attempts,
            language="pt",
            timezone=None,
            created_at=NOW,
            updated_at=NOW,
        )
    )
    # Mirrors reality: login (which creates the user + settings) and
    # creating a migration draft are always separate requests/transactions —
    # commit here so this helper never depends on same-transaction,
    # unflushed visibility.
    db_session.commit()
    return user_id


def _make_use_case(db_session: Session) -> CreateMigrationDraftUseCase:
    return CreateMigrationDraftUseCase(
        migration_repository=SqlAlchemyMigrationRepository(db_session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(db_session),
        job_repository=SqlAlchemyJobRepository(db_session),
        application_settings_repository=SqlAlchemyApplicationSettingsRepository(db_session),
        clock=FakeClock(NOW),
        default_max_attempts=5,
    )


def test_creates_a_migration_with_one_folder_and_one_job_per_selection(
    db_session: Session,
) -> None:
    user_id = _seed_user(db_session)
    use_case = _make_use_case(db_session)

    migration = use_case.execute(
        user_id=user_id,
        selected_folders=[
            SelectedFolder(drive_folder_id="folder-1", name="Japan"),
            SelectedFolder(drive_folder_id="folder-2", name="Brazil"),
        ],
    )
    db_session.commit()

    assert migration.status == "inventory_queued"
    assert migration.requested_folder_count == 2

    folders = SqlAlchemyMigrationFolderRepository(db_session).list_by_migration_id(migration.id)
    assert {folder.source_name for folder in folders} == {"Japan", "Brazil"}
    assert all(folder.status == "pending_inventory" for folder in folders)


def test_queues_one_inventory_job_per_folder(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    use_case = _make_use_case(db_session)

    migration = use_case.execute(
        user_id=user_id,
        selected_folders=[
            SelectedFolder(drive_folder_id="folder-1", name="Japan"),
            SelectedFolder(drive_folder_id="folder-2", name="Brazil"),
        ],
    )
    db_session.commit()

    folders = SqlAlchemyMigrationFolderRepository(db_session).list_by_migration_id(migration.id)
    job_repository = SqlAlchemyJobRepository(db_session)
    for _folder in folders:
        job = job_repository.claim_next(worker_id="probe", now=NOW, lease_seconds=1)
        assert job is not None
        assert job.job_type == "inventory_migration"
        assert job.migration_folder_id in {f.id for f in folders}


def test_rejects_an_empty_folder_selection(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    use_case = _make_use_case(db_session)

    with pytest.raises(ValidationError) as exc_info:
        use_case.execute(user_id=user_id, selected_folders=[])

    assert exc_info.value.code == "MIGRATION_NO_FOLDERS_SELECTED"


def test_rejects_the_same_folder_selected_twice_in_one_request(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    use_case = _make_use_case(db_session)

    with pytest.raises(ConflictError) as exc_info:
        use_case.execute(
            user_id=user_id,
            selected_folders=[
                SelectedFolder(drive_folder_id="folder-1", name="Japan"),
                SelectedFolder(drive_folder_id="folder-1", name="Japan (again)"),
            ],
        )

    assert exc_info.value.code == "MIGRATION_FOLDER_ALREADY_SELECTED"


def test_uses_the_users_configured_max_retry_attempts_for_new_jobs(db_session: Session) -> None:
    user_id = _seed_user(db_session, max_retry_attempts=7)
    use_case = _make_use_case(db_session)

    migration = use_case.execute(
        user_id=user_id, selected_folders=[SelectedFolder(drive_folder_id="folder-1", name="Japan")]
    )
    db_session.commit()

    job = SqlAlchemyJobRepository(db_session).claim_next(
        worker_id="probe", now=NOW, lease_seconds=1
    )
    assert job is not None
    assert job.max_attempts == 7
    assert job.migration_id == migration.id
