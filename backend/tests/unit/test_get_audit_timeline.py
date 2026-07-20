import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.application.use_cases.get_audit_timeline import GetAuditTimelineUseCase
from app.domain.entities import AuditEvent, Migration, User
from app.domain.errors import NotFoundError
from app.infrastructure.database.repositories.audit_event_repository import (
    SqlAlchemyAuditEventRepository,
)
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


def _append_event(
    db_session: Session, migration_id: str, user_id: str, *, event_type: str, created_at: datetime
) -> None:
    SqlAlchemyAuditEventRepository(db_session).append(
        AuditEvent(
            id=str(uuid.uuid4()),
            event_type=event_type,
            created_at=created_at,
            user_id=user_id,
            migration_id=migration_id,
        )
    )
    db_session.commit()


def _make_use_case(db_session: Session) -> GetAuditTimelineUseCase:
    return GetAuditTimelineUseCase(
        migration_repository=SqlAlchemyMigrationRepository(db_session),
        audit_event_repository=SqlAlchemyAuditEventRepository(db_session),
    )


def test_returns_a_migrations_audit_trail_newest_first(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    migration = _seed_migration(db_session, user_id)
    _append_event(db_session, migration.id, user_id, event_type="migration_created", created_at=NOW)
    _append_event(
        db_session,
        migration.id,
        user_id,
        event_type="migration_confirmed",
        created_at=NOW + timedelta(minutes=5),
    )
    use_case = _make_use_case(db_session)

    page = use_case.execute(migration_id=migration.id, user_id=user_id, limit=20, offset=0)

    assert page.total_count == 2
    assert [event.event_type for event in page.events] == [
        "migration_confirmed",
        "migration_created",
    ]


def test_paginates_using_limit_and_offset(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    migration = _seed_migration(db_session, user_id)
    for minute in range(3):
        _append_event(
            db_session,
            migration.id,
            user_id,
            event_type=f"event_{minute}",
            created_at=NOW + timedelta(minutes=minute),
        )
    use_case = _make_use_case(db_session)

    page = use_case.execute(migration_id=migration.id, user_id=user_id, limit=1, offset=1)

    assert page.total_count == 3
    assert len(page.events) == 1


def test_raises_not_found_for_another_users_migration(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    migration = _seed_migration(db_session, user_id)
    other_user_id = _seed_user(db_session)
    use_case = _make_use_case(db_session)

    with pytest.raises(NotFoundError) as exc_info:
        use_case.execute(migration_id=migration.id, user_id=other_user_id, limit=20, offset=0)

    assert exc_info.value.code == "MIGRATION_NOT_FOUND"
