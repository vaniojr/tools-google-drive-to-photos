import asyncio
import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from app.application.use_cases.generate_export import GenerateExportUseCase
from app.application.use_cases.process_generate_export_job import (
    ProcessGenerateExportJobUseCase,
)
from app.domain.entities import Export, Job, Migration, User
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


def _seed_export_with_job(
    db_session: Session, user_id: str, migration_id: str, *, max_attempts: int = 5
) -> tuple[str, Job]:
    export = Export(
        id=str(uuid.uuid4()),
        user_id=user_id,
        migration_id=migration_id,
        export_type="failed_items_csv",
        status="pending",
        created_at=NOW,
    )
    SqlAlchemyExportRepository(db_session).create(export)

    job = Job(
        id=str(uuid.uuid4()),
        user_id=user_id,
        migration_id=migration_id,
        job_type="generate_export",
        status="pending",
        priority=0,
        attempt_count=0,
        max_attempts=max_attempts,
        available_at=NOW,
        created_at=NOW,
        updated_at=NOW,
        payload={"export_id": export.id},
    )
    SqlAlchemyJobRepository(db_session).create(job)
    db_session.commit()
    return export.id, job


def _claim_generate_export_job(db_session: Session) -> Job:
    job = SqlAlchemyJobRepository(db_session).claim_next(
        worker_id="worker-1", now=NOW, lease_seconds=120
    )
    assert job is not None
    assert job.job_type == "generate_export"
    db_session.commit()
    return job


def _make_process_use_case(db_session: Session, tmp_path: Path) -> ProcessGenerateExportJobUseCase:
    generate_export_use_case = GenerateExportUseCase(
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
    return ProcessGenerateExportJobUseCase(
        job_repository=SqlAlchemyJobRepository(db_session),
        export_repository=SqlAlchemyExportRepository(db_session),
        generate_export_use_case=generate_export_use_case,
        clock=FakeClock(NOW),
    )


def test_a_successful_job_marks_the_export_ready(db_session: Session, tmp_path: Path) -> None:
    user_id, migration_id = _seed_user_and_migration(db_session)
    export_id, _job = _seed_export_with_job(db_session, user_id, migration_id)
    job = _claim_generate_export_job(db_session)
    use_case = _make_process_use_case(db_session, tmp_path)

    asyncio.run(use_case.execute(job, worker_id="worker-1"))
    db_session.commit()

    stored_job = SqlAlchemyJobRepository(db_session).get_by_id(job.id)
    assert stored_job is not None
    assert stored_job.status == "completed"
    export = SqlAlchemyExportRepository(db_session).get_by_id(export_id)
    assert export is not None
    assert export.status == "ready"


def test_a_job_missing_its_export_id_fails_permanently_without_retrying(
    db_session: Session, tmp_path: Path
) -> None:
    user_id, migration_id = _seed_user_and_migration(db_session)
    job = Job(
        id=str(uuid.uuid4()),
        user_id=user_id,
        migration_id=migration_id,
        job_type="generate_export",
        status="pending",
        priority=0,
        attempt_count=0,
        max_attempts=5,
        available_at=NOW,
        created_at=NOW,
        updated_at=NOW,
    )
    SqlAlchemyJobRepository(db_session).create(job)
    db_session.commit()
    claimed = _claim_generate_export_job(db_session)
    use_case = _make_process_use_case(db_session, tmp_path)

    asyncio.run(use_case.execute(claimed, worker_id="worker-1"))
    db_session.commit()

    stored_job = SqlAlchemyJobRepository(db_session).get_by_id(claimed.id)
    assert stored_job is not None
    assert stored_job.status == "failed"
    assert stored_job.last_error_code == "EXPORT_ID_MISSING"


def test_a_failing_job_with_no_attempts_left_marks_the_export_failed(
    db_session: Session, tmp_path: Path
) -> None:
    user_id, migration_id = _seed_user_and_migration(db_session)
    export_id, _job = _seed_export_with_job(db_session, user_id, migration_id, max_attempts=1)
    job = _claim_generate_export_job(db_session)
    # Point storage at a path that cannot be created (a file standing
    # where a directory needs to go) to force a genuine write failure.
    blocking_file = tmp_path / "blocked"
    blocking_file.write_text("not a directory")
    use_case = ProcessGenerateExportJobUseCase(
        job_repository=SqlAlchemyJobRepository(db_session),
        export_repository=SqlAlchemyExportRepository(db_session),
        generate_export_use_case=GenerateExportUseCase(
            export_repository=SqlAlchemyExportRepository(db_session),
            migration_repository=SqlAlchemyMigrationRepository(db_session),
            migration_folder_repository=SqlAlchemyMigrationFolderRepository(db_session),
            migration_item_repository=SqlAlchemyMigrationItemRepository(db_session),
            audit_event_repository=SqlAlchemyAuditEventRepository(db_session),
            job_repository=SqlAlchemyJobRepository(db_session),
            export_storage=ExportStorageManager(base_dir=str(blocking_file)),
            clock=FakeClock(NOW),
            export_ttl_hours=24,
        ),
        clock=FakeClock(NOW),
    )

    asyncio.run(use_case.execute(job, worker_id="worker-1"))
    db_session.commit()

    stored_job = SqlAlchemyJobRepository(db_session).get_by_id(job.id)
    assert stored_job is not None
    assert stored_job.status == "failed"
    export = SqlAlchemyExportRepository(db_session).get_by_id(export_id)
    assert export is not None
    assert export.status == "failed"
    assert export.last_error_message is not None
