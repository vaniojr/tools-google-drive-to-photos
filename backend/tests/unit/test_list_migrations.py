import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.application.use_cases.list_migrations import ListMigrationsUseCase
from app.domain.entities import Migration, User
from app.infrastructure.database.repositories.migration_repository import (
    SqlAlchemyMigrationRepository,
)
from app.infrastructure.database.repositories.user_repository import SqlAlchemyUserRepository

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


def _seed_migration(db_session: Session, user_id: str, *, created_at: datetime) -> Migration:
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
        created_at=created_at,
        updated_at=created_at,
    )
    SqlAlchemyMigrationRepository(db_session).create(migration)
    db_session.commit()
    return migration


def test_lists_a_users_migrations_newest_first(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    older = _seed_migration(db_session, user_id, created_at=NOW - timedelta(days=1))
    newer = _seed_migration(db_session, user_id, created_at=NOW)
    use_case = ListMigrationsUseCase(migration_repository=SqlAlchemyMigrationRepository(db_session))

    page = use_case.execute(user_id=user_id, limit=20, offset=0)

    assert [migration.id for migration in page.migrations] == [newer.id, older.id]
    assert page.total_count == 2


def test_paginates_using_limit_and_offset(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    for day in range(3):
        _seed_migration(db_session, user_id, created_at=NOW - timedelta(days=day))
    use_case = ListMigrationsUseCase(migration_repository=SqlAlchemyMigrationRepository(db_session))

    page = use_case.execute(user_id=user_id, limit=1, offset=1)

    assert len(page.migrations) == 1
    assert page.total_count == 3


def test_never_returns_another_users_migrations(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    _seed_migration(db_session, user_id, created_at=NOW)
    other_user_id = _seed_user(db_session)
    use_case = ListMigrationsUseCase(migration_repository=SqlAlchemyMigrationRepository(db_session))

    page = use_case.execute(user_id=other_user_id, limit=20, offset=0)

    assert page.migrations == []
    assert page.total_count == 0
