import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy.orm import Session

from app.application.use_cases.get_dashboard_summary import GetDashboardSummaryUseCase
from app.domain.entities import AppAlbum, Migration, User
from app.infrastructure.database.repositories.album_repository import SqlAlchemyAlbumRepository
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


def _seed_migration(
    db_session: Session,
    user_id: str,
    *,
    status: str,
    completed_file_count: int = 0,
    processed_bytes: int = 0,
    failed_file_count: int = 0,
    cleanup_failed_count: int = 0,
) -> Migration:
    migration = Migration(
        id=str(uuid.uuid4()),
        user_id=user_id,
        status=status,
        requested_folder_count=1,
        total_folder_count=1,
        total_file_count=1,
        supported_file_count=1,
        unsupported_file_count=0,
        completed_file_count=completed_file_count,
        failed_file_count=failed_file_count,
        cleanup_failed_count=cleanup_failed_count,
        total_bytes=1024,
        processed_bytes=processed_bytes,
        is_cleanup_enabled=True,
        created_at=NOW,
        updated_at=NOW,
    )
    SqlAlchemyMigrationRepository(db_session).create(migration)
    db_session.commit()
    return migration


def _seed_album(db_session: Session, user_id: str) -> AppAlbum:
    album = AppAlbum(
        id=str(uuid.uuid4()),
        user_id=user_id,
        google_photos_album_id=f"gp-{uuid.uuid4()}",
        title="Japan",
        media_item_count=10,
        status="active",
        created_at=NOW,
        updated_at=NOW,
    )
    SqlAlchemyAlbumRepository(db_session).create(album)
    db_session.commit()
    return album


def test_aggregates_migration_and_album_totals(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    _seed_migration(
        db_session,
        user_id,
        status="completed",
        completed_file_count=10,
        processed_bytes=2048,
    )
    _seed_migration(
        db_session,
        user_id,
        status="partially_completed",
        completed_file_count=3,
        processed_bytes=512,
        failed_file_count=2,
        cleanup_failed_count=1,
    )
    _seed_migration(db_session, user_id, status="running")
    _seed_album(db_session, user_id)
    _seed_album(db_session, user_id)
    use_case = GetDashboardSummaryUseCase(
        migration_repository=SqlAlchemyMigrationRepository(db_session),
        album_repository=SqlAlchemyAlbumRepository(db_session),
    )

    summary = use_case.execute(user_id=user_id)

    assert summary.total_migrations == 3
    assert summary.active_migrations == 1  # only the "running" one
    assert summary.total_albums == 2
    assert summary.completed_file_count == 13
    assert summary.processed_bytes == 2560
    assert summary.failed_items_count == 3


def test_returns_zeros_for_a_user_with_no_migrations(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    use_case = GetDashboardSummaryUseCase(
        migration_repository=SqlAlchemyMigrationRepository(db_session),
        album_repository=SqlAlchemyAlbumRepository(db_session),
    )

    summary = use_case.execute(user_id=user_id)

    assert summary.total_migrations == 0
    assert summary.active_migrations == 0
    assert summary.total_albums == 0
    assert summary.completed_file_count == 0
    assert summary.processed_bytes == 0
    assert summary.failed_items_count == 0


def test_never_counts_another_users_migrations(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    other_user_id = _seed_user(db_session)
    _seed_migration(db_session, other_user_id, status="completed", completed_file_count=99)
    use_case = GetDashboardSummaryUseCase(
        migration_repository=SqlAlchemyMigrationRepository(db_session),
        album_repository=SqlAlchemyAlbumRepository(db_session),
    )

    summary = use_case.execute(user_id=user_id)

    assert summary.total_migrations == 0
    assert summary.completed_file_count == 0
