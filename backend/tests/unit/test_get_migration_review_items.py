import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy.orm import Session

from app.application.use_cases.get_migration_review_items import (
    GetMigrationReviewItemsUseCase,
)
from app.domain.entities import Migration, MigrationFolder, MigrationItem, User
from app.domain.errors import NotFoundError, ValidationError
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


def _seed_migration_with_folders(db_session: Session, user_id: str) -> tuple[Migration, list[str]]:
    migration = Migration(
        id=str(uuid.uuid4()),
        user_id=user_id,
        status="partially_completed",
        requested_folder_count=2,
        total_folder_count=2,
        total_file_count=2,
        supported_file_count=1,
        unsupported_file_count=1,
        completed_file_count=0,
        failed_file_count=1,
        cleanup_failed_count=0,
        total_bytes=2048,
        processed_bytes=0,
        is_cleanup_enabled=True,
        created_at=NOW,
        updated_at=NOW,
    )
    SqlAlchemyMigrationRepository(db_session).create(migration)

    folder_ids = []
    for name in ("Japan", "Brazil"):
        folder = MigrationFolder(
            id=str(uuid.uuid4()),
            migration_id=migration.id,
            google_drive_folder_id=f"drive-{name}",
            source_name=name,
            status="partially_completed",
            total_file_count=1,
            supported_file_count=1,
            unsupported_file_count=0,
            completed_file_count=0,
            failed_file_count=1,
            total_bytes=1024,
            created_at=NOW,
            updated_at=NOW,
        )
        SqlAlchemyMigrationFolderRepository(db_session).create(folder)
        folder_ids.append(folder.id)
    db_session.commit()
    return migration, folder_ids


def _seed_item(
    db_session: Session, folder_id: str, *, file_name: str, status: str, compatibility: str
) -> MigrationItem:
    item = MigrationItem(
        id=str(uuid.uuid4()),
        migration_folder_id=folder_id,
        google_drive_file_id=f"file-{file_name}",
        file_name=file_name,
        compatibility_status=compatibility,
        status=status,
        attempt_count=1,
        cleanup_attempt_count=0,
        is_retryable=status in {"failed", "uploaded_cleanup_failed"},
        size_bytes=1024,
        created_at=NOW,
        updated_at=NOW,
    )
    SqlAlchemyMigrationItemRepository(db_session).create(item)
    db_session.commit()
    return item


def _make_use_case(db_session: Session) -> GetMigrationReviewItemsUseCase:
    return GetMigrationReviewItemsUseCase(
        migration_repository=SqlAlchemyMigrationRepository(db_session),
        migration_item_repository=SqlAlchemyMigrationItemRepository(db_session),
    )


def test_lists_error_items_across_every_folder(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    migration, (japan_folder_id, brazil_folder_id) = _seed_migration_with_folders(
        db_session, user_id
    )
    _seed_item(
        db_session,
        japan_folder_id,
        file_name="a.jpg",
        status="failed",
        compatibility="supported_photo",
    )
    _seed_item(
        db_session,
        brazil_folder_id,
        file_name="b.jpg",
        status="manual_action_required",
        compatibility="supported_photo",
    )
    _seed_item(
        db_session,
        japan_folder_id,
        file_name="c.jpg",
        status="completed",
        compatibility="supported_photo",
    )
    use_case = _make_use_case(db_session)

    page = use_case.execute(
        migration_id=migration.id, user_id=user_id, kind="errors", limit=20, offset=0
    )

    assert page.total_count == 2
    assert {entry.item.file_name for entry in page.items} == {"a.jpg", "b.jpg"}
    entry_for_a = next(entry for entry in page.items if entry.item.file_name == "a.jpg")
    assert entry_for_a.migration_folder_id == japan_folder_id
    assert entry_for_a.folder_source_name == "Japan"


def test_lists_unsupported_items(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    migration, (japan_folder_id, _brazil_folder_id) = _seed_migration_with_folders(
        db_session, user_id
    )
    _seed_item(
        db_session,
        japan_folder_id,
        file_name="video.mkv",
        status="unsupported",
        compatibility="unsupported_extension",
    )
    _seed_item(
        db_session,
        japan_folder_id,
        file_name="a.jpg",
        status="failed",
        compatibility="supported_photo",
    )
    use_case = _make_use_case(db_session)

    page = use_case.execute(
        migration_id=migration.id, user_id=user_id, kind="unsupported", limit=20, offset=0
    )

    assert page.total_count == 1
    assert page.items[0].item.file_name == "video.mkv"


def test_rejects_an_unknown_kind(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    migration, _folder_ids = _seed_migration_with_folders(db_session, user_id)
    use_case = _make_use_case(db_session)

    with pytest.raises(ValidationError) as exc_info:
        use_case.execute(
            migration_id=migration.id, user_id=user_id, kind="bogus", limit=20, offset=0
        )

    assert exc_info.value.code == "INVALID_REVIEW_ITEM_KIND"


def test_raises_not_found_for_another_users_migration(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    migration, _folder_ids = _seed_migration_with_folders(db_session, user_id)
    other_user_id = _seed_user(db_session)
    use_case = _make_use_case(db_session)

    with pytest.raises(NotFoundError) as exc_info:
        use_case.execute(
            migration_id=migration.id, user_id=other_user_id, kind="errors", limit=20, offset=0
        )

    assert exc_info.value.code == "MIGRATION_NOT_FOUND"
