import csv
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.use_cases.generate_export import GenerateExportUseCase
from app.domain.entities import AuditEvent, Export, Migration, MigrationFolder, MigrationItem, User
from app.domain.errors import NotFoundError
from app.infrastructure.database.models.job import JobModel
from app.infrastructure.database.repositories.audit_event_repository import (
    SqlAlchemyAuditEventRepository,
)
from app.infrastructure.database.repositories.export_repository import SqlAlchemyExportRepository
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
from app.infrastructure.storage.export_storage import ExportStorageManager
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


def _seed_migration_with_folder(db_session: Session, user_id: str) -> tuple[Migration, str]:
    migration = Migration(
        id=str(uuid.uuid4()),
        user_id=user_id,
        status="partially_completed",
        requested_folder_count=1,
        total_folder_count=1,
        total_file_count=1,
        supported_file_count=1,
        unsupported_file_count=0,
        completed_file_count=0,
        failed_file_count=1,
        cleanup_failed_count=0,
        total_bytes=1024,
        processed_bytes=0,
        is_cleanup_enabled=True,
        created_at=NOW,
        updated_at=NOW,
    )
    SqlAlchemyMigrationRepository(db_session).create(migration)

    folder = MigrationFolder(
        id=str(uuid.uuid4()),
        migration_id=migration.id,
        google_drive_folder_id="drive-folder-1",
        source_name="Japan",
        status="partially_completed",
        total_file_count=1,
        supported_file_count=1,
        unsupported_file_count=0,
        completed_file_count=0,
        failed_file_count=1,
        total_bytes=1024,
        target_album_title="Japan",
        created_at=NOW,
        updated_at=NOW,
    )
    SqlAlchemyMigrationFolderRepository(db_session).create(folder)
    db_session.commit()
    return migration, folder.id


def _seed_item(
    db_session: Session,
    folder_id: str,
    *,
    file_name: str,
    status: str,
    compatibility: str = "supported_photo",
    last_error_code: str | None = None,
    last_error_message: str | None = None,
) -> MigrationItem:
    item = MigrationItem(
        id=str(uuid.uuid4()),
        migration_folder_id=folder_id,
        google_drive_file_id=f"file-{uuid.uuid4()}",
        file_name=file_name,
        compatibility_status=compatibility,
        status=status,
        attempt_count=1,
        cleanup_attempt_count=0,
        is_retryable=status in {"failed", "uploaded_cleanup_failed"},
        size_bytes=2048,
        last_error_code=last_error_code,
        last_error_message=last_error_message,
        created_at=NOW,
        updated_at=NOW,
    )
    SqlAlchemyMigrationItemRepository(db_session).create(item)
    db_session.commit()
    return item


def _make_use_case(db_session: Session, tmp_path: Path) -> GenerateExportUseCase:
    return GenerateExportUseCase(
        export_repository=SqlAlchemyExportRepository(db_session),
        migration_repository=SqlAlchemyMigrationRepository(db_session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(db_session),
        migration_item_repository=SqlAlchemyMigrationItemRepository(db_session),
        audit_event_repository=SqlAlchemyAuditEventRepository(db_session),
        job_repository=SqlAlchemyJobRepository(db_session),
        export_storage=ExportStorageManager(base_dir=str(tmp_path)),
        clock=FakeClock(NOW),
        export_ttl_hours=24,
    )


def _create_pending_export(
    db_session: Session, migration_id: str, user_id: str, export_type: str
) -> str:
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
    return export.id


def _read_csv(path: str) -> list[list[str]]:
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.reader(handle))


def test_generates_failed_items_csv_and_queues_its_own_expiry(
    db_session: Session, tmp_path: Path
) -> None:
    user_id = _seed_user(db_session)
    migration, folder_id = _seed_migration_with_folder(db_session, user_id)
    _seed_item(
        db_session,
        folder_id,
        file_name="a.jpg",
        status="failed",
        last_error_code="DRIVE_DOWNLOAD_FAILED",
        last_error_message="boom",
    )
    export_id = _create_pending_export(db_session, migration.id, user_id, "failed_items_csv")
    use_case = _make_use_case(db_session, tmp_path)

    use_case.execute(export_id=export_id)
    db_session.commit()

    export = SqlAlchemyExportRepository(db_session).get_by_id(export_id)
    assert export is not None
    assert export.status == "ready"
    assert export.storage_path is not None
    assert export.expires_at == NOW + timedelta(hours=24)

    rows = _read_csv(export.storage_path)
    assert rows[0] == [
        "folder_name",
        "file_name",
        "status",
        "last_error_code",
        "last_error_message",
    ]
    assert rows[1] == ["Japan", "a.jpg", "failed", "DRIVE_DOWNLOAD_FAILED", "boom"]

    job = db_session.execute(
        select(JobModel).where(JobModel.job_type == "expire_export")
    ).scalar_one()
    assert job.payload == {"export_id": export_id}
    assert job.available_at == export.expires_at


def test_generates_unsupported_files_csv(db_session: Session, tmp_path: Path) -> None:
    user_id = _seed_user(db_session)
    migration, folder_id = _seed_migration_with_folder(db_session, user_id)
    _seed_item(
        db_session,
        folder_id,
        file_name="video.mkv",
        status="unsupported",
        compatibility="unsupported_extension",
    )
    export_id = _create_pending_export(db_session, migration.id, user_id, "unsupported_files_csv")
    use_case = _make_use_case(db_session, tmp_path)

    use_case.execute(export_id=export_id)
    db_session.commit()

    export = SqlAlchemyExportRepository(db_session).get_by_id(export_id)
    assert export is not None
    rows = _read_csv(export.storage_path)
    assert rows[1] == ["Japan", "video.mkv", "unsupported_extension", "2048"]


def test_generates_manual_actions_csv(db_session: Session, tmp_path: Path) -> None:
    user_id = _seed_user(db_session)
    migration, folder_id = _seed_migration_with_folder(db_session, user_id)
    item = _seed_item(
        db_session,
        folder_id,
        file_name="b.jpg",
        status="manual_action_required",
        last_error_message="Possible duplicate",
    )
    export_id = _create_pending_export(db_session, migration.id, user_id, "manual_actions_csv")
    use_case = _make_use_case(db_session, tmp_path)

    use_case.execute(export_id=export_id)
    db_session.commit()

    export = SqlAlchemyExportRepository(db_session).get_by_id(export_id)
    assert export is not None
    rows = _read_csv(export.storage_path)
    assert rows[1] == ["Japan", "b.jpg", item.google_drive_file_id, "Possible duplicate"]


def test_generates_migration_summary_csv(db_session: Session, tmp_path: Path) -> None:
    user_id = _seed_user(db_session)
    migration, _folder_id = _seed_migration_with_folder(db_session, user_id)
    export_id = _create_pending_export(db_session, migration.id, user_id, "migration_summary_csv")
    use_case = _make_use_case(db_session, tmp_path)

    use_case.execute(export_id=export_id)
    db_session.commit()

    export = SqlAlchemyExportRepository(db_session).get_by_id(export_id)
    assert export is not None
    rows = _read_csv(export.storage_path)
    assert rows[0][0] == "folder_name"
    assert rows[1][0] == "Japan"
    assert rows[1][2] == "Japan"  # target_album_title


def test_generates_audit_summary_csv(db_session: Session, tmp_path: Path) -> None:
    user_id = _seed_user(db_session)
    migration, _folder_id = _seed_migration_with_folder(db_session, user_id)
    SqlAlchemyAuditEventRepository(db_session).append(
        AuditEvent(
            id=str(uuid.uuid4()),
            event_type="migration_confirmed",
            created_at=NOW,
            user_id=user_id,
            migration_id=migration.id,
        )
    )
    db_session.commit()
    export_id = _create_pending_export(db_session, migration.id, user_id, "audit_summary_csv")
    use_case = _make_use_case(db_session, tmp_path)

    use_case.execute(export_id=export_id)
    db_session.commit()

    export = SqlAlchemyExportRepository(db_session).get_by_id(export_id)
    assert export is not None
    rows = _read_csv(export.storage_path)
    assert rows[0] == ["created_at", "event_type", "folder_id", "item_id", "message"]
    assert rows[1][1] == "migration_confirmed"


def test_neutralizes_csv_injection_in_file_names(db_session: Session, tmp_path: Path) -> None:
    """08-testes.md SS28 "CSV Injection Protection": a file name starting
    with =, +, - or @ must never reach the CSV as a live formula."""
    user_id = _seed_user(db_session)
    migration, folder_id = _seed_migration_with_folder(db_session, user_id)
    _seed_item(
        db_session,
        folder_id,
        file_name='=HYPERLINK("http://evil.example")',
        status="failed",
        last_error_code="DRIVE_DOWNLOAD_FAILED",
        last_error_message="boom",
    )
    export_id = _create_pending_export(db_session, migration.id, user_id, "failed_items_csv")
    use_case = _make_use_case(db_session, tmp_path)

    use_case.execute(export_id=export_id)
    db_session.commit()

    export = SqlAlchemyExportRepository(db_session).get_by_id(export_id)
    assert export is not None
    rows = _read_csv(export.storage_path)
    assert rows[1][1] == '\'=HYPERLINK("http://evil.example")'


def test_raises_not_found_for_a_missing_export(db_session: Session, tmp_path: Path) -> None:
    use_case = _make_use_case(db_session, tmp_path)

    with pytest.raises(NotFoundError) as exc_info:
        use_case.execute(export_id="does-not-exist")

    assert exc_info.value.code == "EXPORT_NOT_FOUND"
