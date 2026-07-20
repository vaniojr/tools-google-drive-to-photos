import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.use_cases.request_export import RequestExportUseCase
from app.domain.entities import Migration, User
from app.domain.errors import NotFoundError, ValidationError
from app.infrastructure.database.models.job import JobModel
from app.infrastructure.database.repositories.application_settings_repository import (
    SqlAlchemyApplicationSettingsRepository,
)
from app.infrastructure.database.repositories.export_repository import SqlAlchemyExportRepository
from app.infrastructure.database.repositories.job_repository import SqlAlchemyJobRepository
from app.infrastructure.database.repositories.migration_repository import (
    SqlAlchemyMigrationRepository,
)
from app.infrastructure.database.repositories.user_repository import SqlAlchemyUserRepository
from tests.support import FakeClock

pytestmark = pytest.mark.unit

NOW = datetime(2026, 1, 1, tzinfo=UTC)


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


def _seed_migration(db_session: Session, user_id: str) -> Migration:
    migration = Migration(
        id=str(uuid.uuid4()),
        user_id=user_id,
        status="completed",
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
    db_session.commit()
    return migration


def _make_use_case(db_session: Session) -> RequestExportUseCase:
    return RequestExportUseCase(
        migration_repository=SqlAlchemyMigrationRepository(db_session),
        export_repository=SqlAlchemyExportRepository(db_session),
        job_repository=SqlAlchemyJobRepository(db_session),
        application_settings_repository=SqlAlchemyApplicationSettingsRepository(db_session),
        clock=FakeClock(NOW),
        default_max_attempts=5,
    )


def test_creates_a_pending_export_and_queues_a_generate_export_job(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    migration = _seed_migration(db_session, user_id)
    use_case = _make_use_case(db_session)

    export = use_case.execute(
        migration_id=migration.id, user_id=user_id, export_type="failed_items_csv"
    )
    db_session.commit()

    assert export.status == "pending"
    stored = SqlAlchemyExportRepository(db_session).get_by_id(export.id)
    assert stored is not None
    assert stored.export_type == "failed_items_csv"

    job = db_session.execute(
        select(JobModel).where(JobModel.job_type == "generate_export")
    ).scalar_one()
    assert job.payload == {"export_id": export.id}


def test_rejects_an_unknown_export_type(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    migration = _seed_migration(db_session, user_id)
    use_case = _make_use_case(db_session)

    with pytest.raises(ValidationError) as exc_info:
        use_case.execute(migration_id=migration.id, user_id=user_id, export_type="bogus_csv")

    assert exc_info.value.code == "INVALID_EXPORT_TYPE"


def test_raises_not_found_for_another_users_migration(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    migration = _seed_migration(db_session, user_id)
    other_user_id = _seed_user(db_session)
    use_case = _make_use_case(db_session)

    with pytest.raises(NotFoundError) as exc_info:
        use_case.execute(
            migration_id=migration.id, user_id=other_user_id, export_type="failed_items_csv"
        )

    assert exc_info.value.code == "MIGRATION_NOT_FOUND"
