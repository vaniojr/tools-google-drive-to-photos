import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from app.application.use_cases.expire_export import ExpireExportUseCase
from app.domain.entities import Export, Migration, User
from app.domain.errors import NotFoundError
from app.infrastructure.database.repositories.export_repository import SqlAlchemyExportRepository
from app.infrastructure.database.repositories.migration_repository import (
    SqlAlchemyMigrationRepository,
)
from app.infrastructure.database.repositories.user_repository import SqlAlchemyUserRepository
from app.infrastructure.storage.export_storage import ExportStorageManager
from tests.support import FakeClock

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


def _seed_ready_export(db_session: Session, tmp_path: Path) -> tuple[str, Path]:
    file_path = tmp_path / "export.csv"
    file_path.write_text("header\nrow\n")
    user_id, migration_id = _seed_user_and_migration(db_session)
    export = Export(
        id=str(uuid.uuid4()),
        user_id=user_id,
        migration_id=migration_id,
        export_type="failed_items_csv",
        status="ready",
        created_at=NOW,
        file_name="failed_items_csv.csv",
        storage_path=str(file_path),
        mime_type="text/csv",
        size_bytes=file_path.stat().st_size,
        expires_at=NOW,
    )
    SqlAlchemyExportRepository(db_session).create(export)
    db_session.commit()
    return export.id, file_path


def _make_use_case(db_session: Session, tmp_path: Path) -> ExpireExportUseCase:
    return ExpireExportUseCase(
        export_repository=SqlAlchemyExportRepository(db_session),
        export_storage=ExportStorageManager(base_dir=str(tmp_path)),
        clock=FakeClock(NOW),
    )


def test_expires_a_ready_export_and_deletes_its_file(db_session: Session, tmp_path: Path) -> None:
    export_id, file_path = _seed_ready_export(db_session, tmp_path)
    use_case = _make_use_case(db_session, tmp_path)

    use_case.execute(export_id=export_id)
    db_session.commit()

    export = SqlAlchemyExportRepository(db_session).get_by_id(export_id)
    assert export is not None
    assert export.status == "expired"
    assert export.storage_path is None
    assert not file_path.exists()


def test_is_idempotent_for_an_export_that_is_no_longer_ready(
    db_session: Session, tmp_path: Path
) -> None:
    export_id, _file_path = _seed_ready_export(db_session, tmp_path)
    use_case = _make_use_case(db_session, tmp_path)
    use_case.execute(export_id=export_id)
    db_session.commit()

    use_case.execute(export_id=export_id)  # second call must not raise
    db_session.commit()

    export = SqlAlchemyExportRepository(db_session).get_by_id(export_id)
    assert export is not None
    assert export.status == "expired"


def test_raises_not_found_for_a_missing_export(db_session: Session, tmp_path: Path) -> None:
    use_case = _make_use_case(db_session, tmp_path)

    with pytest.raises(NotFoundError) as exc_info:
        use_case.execute(export_id="does-not-exist")

    assert exc_info.value.code == "EXPORT_NOT_FOUND"
