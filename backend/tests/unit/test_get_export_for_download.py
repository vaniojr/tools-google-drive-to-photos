import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy.orm import Session

from app.application.use_cases.get_export_for_download import GetExportForDownloadUseCase
from app.domain.entities import Export, Migration, User
from app.domain.errors import ConflictError, NotFoundError
from app.infrastructure.database.repositories.export_repository import SqlAlchemyExportRepository
from app.infrastructure.database.repositories.migration_repository import (
    SqlAlchemyMigrationRepository,
)
from app.infrastructure.database.repositories.user_repository import SqlAlchemyUserRepository

pytestmark = pytest.mark.unit

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def _seed_user_and_migration(db_session: Session) -> tuple[str, str]:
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
    return user_id, migration.id


def _seed_export(db_session: Session, user_id: str, migration_id: str, *, status: str) -> str:
    export = Export(
        id=str(uuid.uuid4()),
        user_id=user_id,
        migration_id=migration_id,
        export_type="failed_items_csv",
        status=status,
        created_at=NOW,
        file_name="failed_items_csv.csv" if status == "ready" else None,
        storage_path="/var/app/exports/some-id.csv" if status == "ready" else None,
        mime_type="text/csv" if status == "ready" else None,
    )
    SqlAlchemyExportRepository(db_session).create(export)
    db_session.commit()
    return export.id


def test_returns_a_ready_export(db_session: Session) -> None:
    user_id, migration_id = _seed_user_and_migration(db_session)
    export_id = _seed_export(db_session, user_id, migration_id, status="ready")
    use_case = GetExportForDownloadUseCase(export_repository=SqlAlchemyExportRepository(db_session))

    export = use_case.execute(export_id=export_id, user_id=user_id)

    assert export.status == "ready"
    assert export.storage_path is not None


def test_rejects_a_download_for_an_export_that_is_not_ready(db_session: Session) -> None:
    user_id, migration_id = _seed_user_and_migration(db_session)
    export_id = _seed_export(db_session, user_id, migration_id, status="generating")
    use_case = GetExportForDownloadUseCase(export_repository=SqlAlchemyExportRepository(db_session))

    with pytest.raises(ConflictError) as exc_info:
        use_case.execute(export_id=export_id, user_id=user_id)

    assert exc_info.value.code == "EXPORT_NOT_READY"


def test_raises_not_found_for_another_users_export(db_session: Session) -> None:
    user_id, migration_id = _seed_user_and_migration(db_session)
    export_id = _seed_export(db_session, user_id, migration_id, status="ready")
    other_user_id, _other_migration_id = _seed_user_and_migration(db_session)
    use_case = GetExportForDownloadUseCase(export_repository=SqlAlchemyExportRepository(db_session))

    with pytest.raises(NotFoundError) as exc_info:
        use_case.execute(export_id=export_id, user_id=other_user_id)

    assert exc_info.value.code == "EXPORT_NOT_FOUND"
