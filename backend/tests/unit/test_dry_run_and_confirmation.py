import asyncio
import json
import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.use_cases.cancel_migration import CancelMigrationUseCase
from app.application.use_cases.confirm_migration import ConfirmMigrationUseCase
from app.application.use_cases.create_migration_draft import (
    CreateMigrationDraftUseCase,
    SelectedFolder,
)
from app.application.use_cases.generate_dry_run import GenerateDryRunUseCase
from app.application.use_cases.inventory_folder import InventoryFolderUseCase
from app.domain.entities import AppAlbum, ApplicationSettings, Migration, User
from app.domain.errors import ConflictError, NotFoundError
from app.infrastructure.database.models.audit_event import AuditEventModel
from app.infrastructure.database.models.job import JobModel
from app.infrastructure.database.repositories.album_repository import SqlAlchemyAlbumRepository
from app.infrastructure.database.repositories.application_settings_repository import (
    SqlAlchemyApplicationSettingsRepository,
)
from app.infrastructure.database.repositories.audit_event_repository import (
    SqlAlchemyAuditEventRepository,
)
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
from app.integrations.google.fake_drive_adapter import FakeGoogleDriveAdapter
from tests.support import FakeClock

pytestmark = pytest.mark.unit

NOW = datetime(2026, 1, 1, tzinfo=UTC)


class _FakeTokenService:
    async def get_valid_access_token(self, user_id: str) -> str:
        return "fake-access-token"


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
    SqlAlchemyApplicationSettingsRepository(db_session).create(
        ApplicationSettings(
            id=str(uuid.uuid4()),
            user_id=user_id,
            delete_after_upload=True,
            upload_concurrency=2,
            max_retry_attempts=5,
            language="pt",
            timezone=None,
            created_at=NOW,
            updated_at=NOW,
        )
    )
    db_session.commit()
    return user_id


def _create_and_inventory_migration(
    db_session: Session, user_id: str, folder_names: dict[str, str], drive: FakeGoogleDriveAdapter
) -> Migration:
    """Drives a migration all the way to `ready_for_confirmation`, reusing
    the real Phase 3 use cases rather than hand-crafting rows, so Phase 4
    tests exercise the exact same path production code takes."""
    create_use_case = CreateMigrationDraftUseCase(
        migration_repository=SqlAlchemyMigrationRepository(db_session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(db_session),
        job_repository=SqlAlchemyJobRepository(db_session),
        application_settings_repository=SqlAlchemyApplicationSettingsRepository(db_session),
        clock=FakeClock(NOW),
        default_max_attempts=5,
    )
    migration = create_use_case.execute(
        user_id=user_id,
        selected_folders=[
            SelectedFolder(drive_folder_id=drive_id, name=name)
            for drive_id, name in folder_names.items()
        ],
    )
    db_session.commit()

    inventory_use_case = InventoryFolderUseCase(
        migration_repository=SqlAlchemyMigrationRepository(db_session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(db_session),
        migration_item_repository=SqlAlchemyMigrationItemRepository(db_session),
        drive_port=drive,
        token_service=_FakeTokenService(),
        clock=FakeClock(NOW),
    )
    folders = SqlAlchemyMigrationFolderRepository(db_session).list_by_migration_id(migration.id)
    for folder in folders:
        asyncio.run(inventory_use_case.execute(migration_folder_id=folder.id))
    db_session.commit()

    refreshed = SqlAlchemyMigrationRepository(db_session).get_by_id(migration.id)
    assert refreshed is not None
    return refreshed


def _generate_dry_run_use_case(db_session: Session) -> GenerateDryRunUseCase:
    return GenerateDryRunUseCase(
        migration_repository=SqlAlchemyMigrationRepository(db_session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(db_session),
        migration_item_repository=SqlAlchemyMigrationItemRepository(db_session),
        album_repository=SqlAlchemyAlbumRepository(db_session),
        clock=FakeClock(NOW),
    )


def _confirm_migration_use_case(db_session: Session) -> ConfirmMigrationUseCase:
    return ConfirmMigrationUseCase(
        migration_repository=SqlAlchemyMigrationRepository(db_session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(db_session),
        job_repository=SqlAlchemyJobRepository(db_session),
        application_settings_repository=SqlAlchemyApplicationSettingsRepository(db_session),
        clock=FakeClock(NOW),
        default_max_attempts=5,
    )


class TestGenerateDryRun:
    def test_generates_a_snapshot_with_a_planned_album_title(self, db_session: Session) -> None:
        user_id = _seed_user(db_session)
        drive = FakeGoogleDriveAdapter()
        drive.add_file(id="file-1", name="a.jpg", parent_id="drive-folder-1", size_bytes=1000)
        migration = _create_and_inventory_migration(
            db_session, user_id, {"drive-folder-1": "Japan"}, drive
        )

        result = _generate_dry_run_use_case(db_session).execute(
            migration_id=migration.id, user_id=user_id
        )
        db_session.commit()

        assert result.confirmation_version == 1
        snapshot = json.loads(result.dry_run_snapshot)
        assert snapshot["version"] == 1
        assert snapshot["cleanup_enabled"] is True
        assert len(snapshot["folders"]) == 1
        assert snapshot["folders"][0]["target_album_title"] == "Japan"
        assert snapshot["folders"][0]["supported_photos"] == 1
        assert snapshot["folders"][0]["total_bytes"] == 1000

    def test_does_not_plan_an_album_for_a_folder_without_supported_media(
        self, db_session: Session
    ) -> None:
        """Rule 5 (08-testes.md SS7)."""
        user_id = _seed_user(db_session)
        drive = FakeGoogleDriveAdapter()
        drive.add_file(
            id="file-1", name="notes.txt", parent_id="drive-folder-1", mime_type="text/plain"
        )
        migration = _create_and_inventory_migration(
            db_session, user_id, {"drive-folder-1": "Docs"}, drive
        )

        result = _generate_dry_run_use_case(db_session).execute(
            migration_id=migration.id, user_id=user_id
        )

        snapshot = json.loads(result.dry_run_snapshot)
        assert snapshot["folders"][0]["target_album_title"] is None
        assert any("no supported media" in warning for warning in snapshot["warnings"])

    def test_two_folders_with_the_same_name_get_deduplicated_titles(
        self, db_session: Session
    ) -> None:
        user_id = _seed_user(db_session)
        drive = FakeGoogleDriveAdapter()
        drive.add_file(id="file-1", name="a.jpg", parent_id="drive-folder-1")
        drive.add_file(id="file-2", name="b.jpg", parent_id="drive-folder-2")
        migration = _create_and_inventory_migration(
            db_session,
            user_id,
            {"drive-folder-1": "Japan", "drive-folder-2": "Japan"},
            drive,
        )

        result = _generate_dry_run_use_case(db_session).execute(
            migration_id=migration.id, user_id=user_id
        )

        snapshot = json.loads(result.dry_run_snapshot)
        titles = {folder["target_album_title"] for folder in snapshot["folders"]}
        assert titles == {"Japan", "Japan (2)"}

    def test_warns_about_unsupported_files_in_an_otherwise_supported_folder(
        self, db_session: Session
    ) -> None:
        user_id = _seed_user(db_session)
        drive = FakeGoogleDriveAdapter()
        drive.add_file(id="file-1", name="a.jpg", parent_id="drive-folder-1")
        drive.add_file(
            id="file-2", name="notes.txt", parent_id="drive-folder-1", mime_type="text/plain"
        )
        migration = _create_and_inventory_migration(
            db_session, user_id, {"drive-folder-1": "Japan"}, drive
        )

        result = _generate_dry_run_use_case(db_session).execute(
            migration_id=migration.id, user_id=user_id
        )

        snapshot = json.loads(result.dry_run_snapshot)
        assert any("1 unsupported file" in warning for warning in snapshot["warnings"])

    def test_rejects_generation_before_inventory_is_ready(self, db_session: Session) -> None:
        user_id = _seed_user(db_session)
        create_use_case = CreateMigrationDraftUseCase(
            migration_repository=SqlAlchemyMigrationRepository(db_session),
            migration_folder_repository=SqlAlchemyMigrationFolderRepository(db_session),
            job_repository=SqlAlchemyJobRepository(db_session),
            application_settings_repository=SqlAlchemyApplicationSettingsRepository(db_session),
            clock=FakeClock(NOW),
            default_max_attempts=5,
        )
        migration = create_use_case.execute(
            user_id=user_id,
            selected_folders=[SelectedFolder(drive_folder_id="drive-folder-1", name="Japan")],
        )
        db_session.commit()

        with pytest.raises(ConflictError) as exc_info:
            _generate_dry_run_use_case(db_session).execute(
                migration_id=migration.id, user_id=user_id
            )

        assert exc_info.value.code == "MIGRATION_NOT_READY_FOR_DRY_RUN"

    def test_raises_not_found_for_another_users_migration(self, db_session: Session) -> None:
        owner_id = _seed_user(db_session)
        other_user_id = _seed_user(db_session)
        drive = FakeGoogleDriveAdapter()
        drive.add_file(id="file-1", name="a.jpg", parent_id="drive-folder-1")
        migration = _create_and_inventory_migration(
            db_session, owner_id, {"drive-folder-1": "Japan"}, drive
        )

        with pytest.raises(NotFoundError):
            _generate_dry_run_use_case(db_session).execute(
                migration_id=migration.id, user_id=other_user_id
            )

    def test_avoids_a_title_already_used_by_a_past_migrations_album(
        self, db_session: Session
    ) -> None:
        """DEC-051: a *new* migration's plan must not collide with an album
        a *past* migration already created for this user, even though the
        current migration only has one folder named "Japan"."""
        user_id = _seed_user(db_session)
        now = NOW
        SqlAlchemyAlbumRepository(db_session).create(
            AppAlbum(
                id=str(uuid.uuid4()),
                user_id=user_id,
                google_photos_album_id="existing-album",
                title="Japan",
                media_item_count=10,
                status="active",
                source_drive_folder_id="old-drive-folder",
                source_drive_folder_name="Japan",
                created_at=now,
                updated_at=now,
            )
        )
        db_session.commit()

        drive = FakeGoogleDriveAdapter()
        drive.add_file(id="file-1", name="a.jpg", parent_id="drive-folder-1")
        migration = _create_and_inventory_migration(
            db_session, user_id, {"drive-folder-1": "Japan"}, drive
        )

        result = _generate_dry_run_use_case(db_session).execute(
            migration_id=migration.id, user_id=user_id
        )

        snapshot = json.loads(result.dry_run_snapshot)
        assert snapshot["folders"][0]["target_album_title"] == "Japan (2)"


class TestConfirmMigration:
    def _confirm_use_case(self, db_session: Session) -> ConfirmMigrationUseCase:
        return _confirm_migration_use_case(db_session)

    def test_confirms_queues_execution_and_records_the_final_cleanup_choice(
        self, db_session: Session
    ) -> None:
        """Phase 5 (07-roadmap.md SS8): confirming immediately queues
        execution — one `create_album` job per folder with a planned album,
        moving the migration past the `confirmed` snapshot straight to
        `queued`, superseding Phase 4's stub that stopped at `confirmed`."""
        user_id = _seed_user(db_session)
        drive = FakeGoogleDriveAdapter()
        drive.add_file(id="file-1", name="a.jpg", parent_id="drive-folder-1")
        migration = _create_and_inventory_migration(
            db_session, user_id, {"drive-folder-1": "Japan"}, drive
        )
        _generate_dry_run_use_case(db_session).execute(migration_id=migration.id, user_id=user_id)
        db_session.commit()

        result = self._confirm_use_case(db_session).execute(
            migration_id=migration.id,
            user_id=user_id,
            confirmation_version=1,
            cleanup_enabled=False,
        )
        db_session.commit()

        assert result.status == "queued"
        assert result.is_cleanup_enabled is False

        folders = SqlAlchemyMigrationFolderRepository(db_session).list_by_migration_id(migration.id)
        assert folders[0].status == "album_pending"
        assert folders[0].target_album_title == "Japan"

        jobs = (
            db_session.execute(select(JobModel).where(JobModel.migration_id == migration.id))
            .scalars()
            .all()
        )
        create_album_jobs = [job for job in jobs if job.job_type == "create_album"]
        assert len(create_album_jobs) == 1
        assert create_album_jobs[0].migration_folder_id == folders[0].id

    def test_does_not_queue_album_creation_for_a_folder_without_supported_media(
        self, db_session: Session
    ) -> None:
        user_id = _seed_user(db_session)
        drive = FakeGoogleDriveAdapter()
        drive.add_file(
            id="file-1", name="notes.txt", parent_id="drive-folder-1", mime_type="text/plain"
        )
        migration = _create_and_inventory_migration(
            db_session, user_id, {"drive-folder-1": "Docs"}, drive
        )
        _generate_dry_run_use_case(db_session).execute(migration_id=migration.id, user_id=user_id)
        db_session.commit()

        self._confirm_use_case(db_session).execute(
            migration_id=migration.id,
            user_id=user_id,
            confirmation_version=1,
            cleanup_enabled=False,
        )
        db_session.commit()

        folders = SqlAlchemyMigrationFolderRepository(db_session).list_by_migration_id(migration.id)
        assert folders[0].status == "no_supported_media"
        assert folders[0].target_album_id is None

        jobs = (
            db_session.execute(select(JobModel).where(JobModel.migration_id == migration.id))
            .scalars()
            .all()
        )
        assert not any(job.job_type == "create_album" for job in jobs)

    def test_rejects_an_outdated_confirmation_version(self, db_session: Session) -> None:
        """Rule 6 (08-testes.md SS7)."""
        user_id = _seed_user(db_session)
        drive = FakeGoogleDriveAdapter()
        drive.add_file(id="file-1", name="a.jpg", parent_id="drive-folder-1")
        migration = _create_and_inventory_migration(
            db_session, user_id, {"drive-folder-1": "Japan"}, drive
        )
        _generate_dry_run_use_case(db_session).execute(migration_id=migration.id, user_id=user_id)
        db_session.commit()

        with pytest.raises(ConflictError) as exc_info:
            self._confirm_use_case(db_session).execute(
                migration_id=migration.id,
                user_id=user_id,
                confirmation_version=999,
                cleanup_enabled=True,
            )

        assert exc_info.value.code == "MIGRATION_CONFIRMATION_VERSION_OUTDATED"

    def test_rejects_confirmation_before_a_dry_run_exists(self, db_session: Session) -> None:
        user_id = _seed_user(db_session)
        drive = FakeGoogleDriveAdapter()
        drive.add_file(id="file-1", name="a.jpg", parent_id="drive-folder-1")
        migration = _create_and_inventory_migration(
            db_session, user_id, {"drive-folder-1": "Japan"}, drive
        )

        with pytest.raises(ConflictError) as exc_info:
            self._confirm_use_case(db_session).execute(
                migration_id=migration.id,
                user_id=user_id,
                confirmation_version=1,
                cleanup_enabled=True,
            )

        assert exc_info.value.code == "MIGRATION_DRY_RUN_NOT_GENERATED"

    def test_rejects_confirming_an_already_confirmed_migration_again(
        self, db_session: Session
    ) -> None:
        user_id = _seed_user(db_session)
        drive = FakeGoogleDriveAdapter()
        drive.add_file(id="file-1", name="a.jpg", parent_id="drive-folder-1")
        migration = _create_and_inventory_migration(
            db_session, user_id, {"drive-folder-1": "Japan"}, drive
        )
        _generate_dry_run_use_case(db_session).execute(migration_id=migration.id, user_id=user_id)
        db_session.commit()
        self._confirm_use_case(db_session).execute(
            migration_id=migration.id, user_id=user_id, confirmation_version=1, cleanup_enabled=True
        )
        db_session.commit()

        with pytest.raises(ConflictError) as exc_info:
            self._confirm_use_case(db_session).execute(
                migration_id=migration.id,
                user_id=user_id,
                confirmation_version=1,
                cleanup_enabled=True,
            )

        assert exc_info.value.code == "MIGRATION_NOT_READY_FOR_CONFIRMATION"


class TestCancelMigration:
    def _cancel_use_case(self, db_session: Session) -> CancelMigrationUseCase:
        return CancelMigrationUseCase(
            migration_repository=SqlAlchemyMigrationRepository(db_session),
            job_repository=SqlAlchemyJobRepository(db_session),
            audit_event_repository=SqlAlchemyAuditEventRepository(db_session),
            clock=FakeClock(NOW),
        )

    def test_cancels_a_migration_that_is_ready_for_confirmation(self, db_session: Session) -> None:
        user_id = _seed_user(db_session)
        drive = FakeGoogleDriveAdapter()
        drive.add_file(id="file-1", name="a.jpg", parent_id="drive-folder-1")
        migration = _create_and_inventory_migration(
            db_session, user_id, {"drive-folder-1": "Japan"}, drive
        )

        result = self._cancel_use_case(db_session).execute(
            migration_id=migration.id, user_id=user_id
        )
        db_session.commit()

        assert result.status == "cancelled"
        assert result.cancelled_at is not None
        event = db_session.execute(
            select(AuditEventModel).where(
                AuditEventModel.migration_id == migration.id,
                AuditEventModel.event_type == "migration_cancel_requested",
            )
        ).scalar_one_or_none()
        assert event is not None

    def test_cancels_a_draft_before_inventory_starts(self, db_session: Session) -> None:
        user_id = _seed_user(db_session)
        create_use_case = CreateMigrationDraftUseCase(
            migration_repository=SqlAlchemyMigrationRepository(db_session),
            migration_folder_repository=SqlAlchemyMigrationFolderRepository(db_session),
            job_repository=SqlAlchemyJobRepository(db_session),
            application_settings_repository=SqlAlchemyApplicationSettingsRepository(db_session),
            clock=FakeClock(NOW),
            default_max_attempts=5,
        )
        migration = create_use_case.execute(
            user_id=user_id,
            selected_folders=[SelectedFolder(drive_folder_id="drive-folder-1", name="Japan")],
        )
        db_session.commit()

        result = self._cancel_use_case(db_session).execute(
            migration_id=migration.id, user_id=user_id
        )

        assert result.status == "cancelled"

    def test_cancelling_a_confirmed_migration_with_no_active_jobs_finalizes_immediately(
        self, db_session: Session
    ) -> None:
        """07-roadmap.md Phase 8: once execution has started (`queued`),
        cancellation goes through `cancellation_requested` rather than
        being rejected outright — but since nothing has actually been
        claimed by a worker yet at this point (only pending `create_album`
        jobs exist), there is nothing to wait for, so it finalizes to
        `cancelled` in this same call."""
        user_id = _seed_user(db_session)
        drive = FakeGoogleDriveAdapter()
        drive.add_file(id="file-1", name="a.jpg", parent_id="drive-folder-1")
        migration = _create_and_inventory_migration(
            db_session, user_id, {"drive-folder-1": "Japan"}, drive
        )
        _generate_dry_run_use_case(db_session).execute(migration_id=migration.id, user_id=user_id)
        db_session.commit()
        _confirm_migration_use_case(db_session).execute(
            migration_id=migration.id, user_id=user_id, confirmation_version=1, cleanup_enabled=True
        )
        db_session.commit()
        assert (
            SqlAlchemyMigrationRepository(db_session).get_by_id(migration.id).status == "queued"  # type: ignore[union-attr]
        )

        result = self._cancel_use_case(db_session).execute(
            migration_id=migration.id, user_id=user_id
        )

        assert result.status == "cancelled"
        assert result.cancelled_at is not None

    def test_cancelling_a_running_migration_with_an_in_flight_job_only_requests_it(
        self, db_session: Session
    ) -> None:
        user_id = _seed_user(db_session)
        drive = FakeGoogleDriveAdapter()
        drive.add_file(id="file-1", name="a.jpg", parent_id="drive-folder-1")
        migration = _create_and_inventory_migration(
            db_session, user_id, {"drive-folder-1": "Japan"}, drive
        )
        _generate_dry_run_use_case(db_session).execute(migration_id=migration.id, user_id=user_id)
        db_session.commit()
        _confirm_migration_use_case(db_session).execute(
            migration_id=migration.id, user_id=user_id, confirmation_version=1, cleanup_enabled=True
        )
        db_session.commit()
        job_repository = SqlAlchemyJobRepository(db_session)
        claimed = job_repository.claim_next(worker_id="worker-1", now=NOW, lease_seconds=120)
        assert claimed is not None
        db_session.commit()

        result = self._cancel_use_case(db_session).execute(
            migration_id=migration.id, user_id=user_id
        )

        assert result.status == "cancellation_requested"
        assert result.cancellation_requested_at is not None

    def test_rejects_cancelling_a_migration_already_completed(self, db_session: Session) -> None:
        user_id = _seed_user(db_session)
        drive = FakeGoogleDriveAdapter()
        drive.add_file(id="file-1", name="a.jpg", parent_id="drive-folder-1")
        migration = _create_and_inventory_migration(
            db_session, user_id, {"drive-folder-1": "Japan"}, drive
        )
        stored = SqlAlchemyMigrationRepository(db_session).get_by_id(migration.id)
        assert stored is not None
        stored.complete_processing(outcome="completed", now=NOW)
        SqlAlchemyMigrationRepository(db_session).update(stored)
        db_session.commit()

        with pytest.raises(ConflictError) as exc_info:
            self._cancel_use_case(db_session).execute(migration_id=migration.id, user_id=user_id)

        assert exc_info.value.code == "MIGRATION_NOT_CANCELLABLE"

    def test_raises_not_found_for_another_users_migration(self, db_session: Session) -> None:
        owner_id = _seed_user(db_session)
        other_user_id = _seed_user(db_session)
        drive = FakeGoogleDriveAdapter()
        drive.add_file(id="file-1", name="a.jpg", parent_id="drive-folder-1")
        migration = _create_and_inventory_migration(
            db_session, owner_id, {"drive-folder-1": "Japan"}, drive
        )

        with pytest.raises(NotFoundError):
            self._cancel_use_case(db_session).execute(
                migration_id=migration.id, user_id=other_user_id
            )
