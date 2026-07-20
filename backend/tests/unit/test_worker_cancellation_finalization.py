import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy.orm import Session

from app.domain.entities import Job, Migration, User
from app.infrastructure.database.repositories.job_repository import SqlAlchemyJobRepository
from app.infrastructure.database.repositories.migration_repository import (
    SqlAlchemyMigrationRepository,
)
from app.infrastructure.database.repositories.user_repository import SqlAlchemyUserRepository
from app.worker.main import _finalize_cancellation_if_idle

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


def _seed_migration(db_session: Session, user_id: str, *, status: str) -> str:
    migration = Migration(
        id=str(uuid.uuid4()),
        user_id=user_id,
        status=status,
        requested_folder_count=1,
        total_folder_count=1,
        total_file_count=0,
        supported_file_count=0,
        unsupported_file_count=0,
        completed_file_count=0,
        failed_file_count=0,
        cleanup_failed_count=0,
        total_bytes=0,
        processed_bytes=0,
        is_cleanup_enabled=True,
        created_at=NOW,
        updated_at=NOW,
    )
    SqlAlchemyMigrationRepository(db_session).create(migration)
    db_session.commit()
    return migration.id


def test_finalizes_once_nothing_is_in_flight(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    migration_id = _seed_migration(db_session, user_id, status="cancellation_requested")

    _finalize_cancellation_if_idle(db_session, migration_id=migration_id)
    db_session.commit()

    stored = SqlAlchemyMigrationRepository(db_session).get_by_id(migration_id)
    assert stored is not None
    assert stored.status == "cancelled"
    assert stored.cancelled_at is not None


def test_does_nothing_while_a_job_is_still_in_flight(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    migration_id = _seed_migration(db_session, user_id, status="cancellation_requested")
    job_repository = SqlAlchemyJobRepository(db_session)
    job_repository.create(
        Job(
            id=str(uuid.uuid4()),
            user_id=user_id,
            migration_id=migration_id,
            job_type="process_media_item",
            status="running",
            priority=0,
            attempt_count=1,
            max_attempts=5,
            available_at=NOW,
            created_at=NOW,
            updated_at=NOW,
        )
    )
    db_session.commit()

    _finalize_cancellation_if_idle(db_session, migration_id=migration_id)
    db_session.commit()

    stored = SqlAlchemyMigrationRepository(db_session).get_by_id(migration_id)
    assert stored is not None
    assert stored.status == "cancellation_requested"


def test_is_a_no_op_for_a_migration_not_requesting_cancellation(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    migration_id = _seed_migration(db_session, user_id, status="running")

    _finalize_cancellation_if_idle(db_session, migration_id=migration_id)
    db_session.commit()

    stored = SqlAlchemyMigrationRepository(db_session).get_by_id(migration_id)
    assert stored is not None
    assert stored.status == "running"


def test_is_a_no_op_for_an_unknown_migration_id(db_session: Session) -> None:
    _finalize_cancellation_if_idle(db_session, migration_id=str(uuid.uuid4()))  # must not raise
