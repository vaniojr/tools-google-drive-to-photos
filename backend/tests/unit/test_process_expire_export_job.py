import asyncio
import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from app.application.use_cases.expire_export import ExpireExportUseCase
from app.application.use_cases.process_expire_export_job import ProcessExpireExportJobUseCase
from app.domain.entities import Export, Job, Migration, User
from app.infrastructure.database.repositories.export_repository import SqlAlchemyExportRepository
from app.infrastructure.database.repositories.job_repository import SqlAlchemyJobRepository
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


def _seed_ready_export_with_job(
    db_session: Session, user_id: str, migration_id: str, tmp_path: Path
) -> tuple[str, Job, Path]:
    file_path = tmp_path / "export.csv"
    file_path.write_text("header\nrow\n")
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

    job = Job(
        id=str(uuid.uuid4()),
        user_id=user_id,
        migration_id=migration_id,
        job_type="expire_export",
        status="pending",
        priority=0,
        attempt_count=0,
        max_attempts=3,
        available_at=NOW,
        created_at=NOW,
        updated_at=NOW,
        payload={"export_id": export.id},
    )
    SqlAlchemyJobRepository(db_session).create(job)
    db_session.commit()
    return export.id, job, file_path


def _claim_expire_export_job(db_session: Session) -> Job:
    job = SqlAlchemyJobRepository(db_session).claim_next(
        worker_id="worker-1", now=NOW, lease_seconds=120
    )
    assert job is not None
    assert job.job_type == "expire_export"
    db_session.commit()
    return job


def test_a_successful_job_expires_the_export_and_deletes_its_file(
    db_session: Session, tmp_path: Path
) -> None:
    user_id, migration_id = _seed_user_and_migration(db_session)
    export_id, _job, file_path = _seed_ready_export_with_job(
        db_session, user_id, migration_id, tmp_path
    )
    job = _claim_expire_export_job(db_session)
    use_case = ProcessExpireExportJobUseCase(
        job_repository=SqlAlchemyJobRepository(db_session),
        expire_export_use_case=ExpireExportUseCase(
            export_repository=SqlAlchemyExportRepository(db_session),
            export_storage=ExportStorageManager(base_dir=str(tmp_path)),
            clock=FakeClock(NOW),
        ),
        clock=FakeClock(NOW),
    )

    asyncio.run(use_case.execute(job, worker_id="worker-1"))
    db_session.commit()

    stored_job = SqlAlchemyJobRepository(db_session).get_by_id(job.id)
    assert stored_job is not None
    assert stored_job.status == "completed"
    export = SqlAlchemyExportRepository(db_session).get_by_id(export_id)
    assert export is not None
    assert export.status == "expired"
    assert not file_path.exists()


def test_a_job_missing_its_export_id_fails_permanently_without_retrying(
    db_session: Session, tmp_path: Path
) -> None:
    user_id, migration_id = _seed_user_and_migration(db_session)
    job = Job(
        id=str(uuid.uuid4()),
        user_id=user_id,
        migration_id=migration_id,
        job_type="expire_export",
        status="pending",
        priority=0,
        attempt_count=0,
        max_attempts=3,
        available_at=NOW,
        created_at=NOW,
        updated_at=NOW,
    )
    SqlAlchemyJobRepository(db_session).create(job)
    db_session.commit()
    claimed = _claim_expire_export_job(db_session)
    use_case = ProcessExpireExportJobUseCase(
        job_repository=SqlAlchemyJobRepository(db_session),
        expire_export_use_case=ExpireExportUseCase(
            export_repository=SqlAlchemyExportRepository(db_session),
            export_storage=ExportStorageManager(base_dir=str(tmp_path)),
            clock=FakeClock(NOW),
        ),
        clock=FakeClock(NOW),
    )

    asyncio.run(use_case.execute(claimed, worker_id="worker-1"))
    db_session.commit()

    stored_job = SqlAlchemyJobRepository(db_session).get_by_id(claimed.id)
    assert stored_job is not None
    assert stored_job.status == "failed"
    assert stored_job.last_error_code == "EXPORT_ID_MISSING"
