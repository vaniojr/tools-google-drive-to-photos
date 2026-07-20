import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy.orm import Session

from app.application.use_cases.list_exports import ListExportsUseCase
from app.domain.entities import Export, Migration, User
from app.domain.errors import NotFoundError
from app.infrastructure.database.repositories.export_repository import SqlAlchemyExportRepository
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


def _seed_export(db_session: Session, migration_id: str, user_id: str, export_type: str) -> Export:
    export = Export(
        id=str(uuid.uuid4()),
        user_id=user_id,
        migration_id=migration_id,
        export_type=export_type,
        status="pending",
        created_at=NOW,
    )
    SqlAlchemyExportRepository(db_session).create(export)
    db_session.commit()
    return export


def test_lists_exports_for_a_migration(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    migration = _seed_migration(db_session, user_id)
    _seed_export(db_session, migration.id, user_id, "failed_items_csv")
    _seed_export(db_session, migration.id, user_id, "unsupported_files_csv")
    use_case = ListExportsUseCase(
        migration_repository=SqlAlchemyMigrationRepository(db_session),
        export_repository=SqlAlchemyExportRepository(db_session),
    )

    exports = use_case.execute(migration_id=migration.id, user_id=user_id)

    assert {export.export_type for export in exports} == {
        "failed_items_csv",
        "unsupported_files_csv",
    }


def test_raises_not_found_for_another_users_migration(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    migration = _seed_migration(db_session, user_id)
    other_user_id = _seed_user(db_session)
    use_case = ListExportsUseCase(
        migration_repository=SqlAlchemyMigrationRepository(db_session),
        export_repository=SqlAlchemyExportRepository(db_session),
    )

    with pytest.raises(NotFoundError) as exc_info:
        use_case.execute(migration_id=migration.id, user_id=other_user_id)

    assert exc_info.value.code == "MIGRATION_NOT_FOUND"
