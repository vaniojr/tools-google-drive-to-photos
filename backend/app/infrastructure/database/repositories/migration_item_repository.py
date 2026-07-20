from collections import defaultdict

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.entities import SUCCESSFULLY_UPLOADED_ITEM_STATUSES, MigrationItem
from app.domain.errors import NotFoundError
from app.infrastructure.database.models.migration_folder import MigrationFolderModel
from app.infrastructure.database.models.migration_item import MigrationItemModel


def _to_entity(model: MigrationItemModel) -> MigrationItem:
    return MigrationItem(
        id=model.id,
        migration_folder_id=model.migration_folder_id,
        google_drive_file_id=model.google_drive_file_id,
        google_drive_version=model.google_drive_version,
        file_name=model.file_name,
        extension=model.extension,
        mime_type=model.mime_type,
        size_bytes=model.size_bytes,
        checksum_md5=model.checksum_md5,
        modified_at_source=model.modified_at_source,
        thumbnail_url=model.thumbnail_url,
        compatibility_status=model.compatibility_status,
        status=model.status,
        google_photos_media_item_id=model.google_photos_media_item_id,
        google_photos_product_url=model.google_photos_product_url,
        upload_token_expires_at=model.upload_token_expires_at,
        attempt_count=model.attempt_count,
        cleanup_attempt_count=model.cleanup_attempt_count,
        last_error_code=model.last_error_code,
        last_error_message=model.last_error_message,
        is_retryable=model.is_retryable,
        uploaded_at=model.uploaded_at,
        persisted_at=model.persisted_at,
        trashed_at=model.trashed_at,
        completed_at=model.completed_at,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


class SqlAlchemyMigrationItemRepository:
    """SQLAlchemy-backed implementation of the MigrationItemRepository protocol."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, item_id: str) -> MigrationItem | None:
        model = self._session.get(MigrationItemModel, item_id)
        return _to_entity(model) if model else None

    def list_by_folder_id(self, migration_folder_id: str) -> list[MigrationItem]:
        models = (
            self._session.execute(
                select(MigrationItemModel).where(
                    MigrationItemModel.migration_folder_id == migration_folder_id
                )
            )
            .scalars()
            .all()
        )
        return [_to_entity(model) for model in models]

    def get_by_folder_and_drive_file(
        self, migration_folder_id: str, google_drive_file_id: str
    ) -> MigrationItem | None:
        model = self._session.execute(
            select(MigrationItemModel).where(
                MigrationItemModel.migration_folder_id == migration_folder_id,
                MigrationItemModel.google_drive_file_id == google_drive_file_id,
            )
        ).scalar_one_or_none()
        return _to_entity(model) if model else None

    def create(self, item: MigrationItem) -> None:
        self._session.add(
            MigrationItemModel(
                id=item.id,
                migration_folder_id=item.migration_folder_id,
                google_drive_file_id=item.google_drive_file_id,
                google_drive_version=item.google_drive_version,
                file_name=item.file_name,
                extension=item.extension,
                mime_type=item.mime_type,
                size_bytes=item.size_bytes,
                checksum_md5=item.checksum_md5,
                modified_at_source=item.modified_at_source,
                thumbnail_url=item.thumbnail_url,
                compatibility_status=item.compatibility_status,
                status=item.status,
                google_photos_media_item_id=item.google_photos_media_item_id,
                google_photos_product_url=item.google_photos_product_url,
                upload_token_expires_at=item.upload_token_expires_at,
                attempt_count=item.attempt_count,
                cleanup_attempt_count=item.cleanup_attempt_count,
                last_error_code=item.last_error_code,
                last_error_message=item.last_error_message,
                is_retryable=item.is_retryable,
                uploaded_at=item.uploaded_at,
                persisted_at=item.persisted_at,
                trashed_at=item.trashed_at,
                completed_at=item.completed_at,
                created_at=item.created_at,
                updated_at=item.updated_at,
            )
        )

    def update(self, item: MigrationItem) -> None:
        model = self._session.get(MigrationItemModel, item.id)
        if model is None:
            raise NotFoundError(
                f"Migration item {item.id} does not exist.", code="MIGRATION_ITEM_NOT_FOUND"
            )
        model.compatibility_status = item.compatibility_status
        model.status = item.status
        model.google_photos_media_item_id = item.google_photos_media_item_id
        model.google_photos_product_url = item.google_photos_product_url
        model.upload_token_expires_at = item.upload_token_expires_at
        model.attempt_count = item.attempt_count
        model.cleanup_attempt_count = item.cleanup_attempt_count
        model.last_error_code = item.last_error_code
        model.last_error_message = item.last_error_message
        model.is_retryable = item.is_retryable
        model.uploaded_at = item.uploaded_at
        model.persisted_at = item.persisted_at
        model.trashed_at = item.trashed_at
        model.completed_at = item.completed_at
        model.updated_at = item.updated_at

    def count_by_status(self, migration_folder_id: str) -> dict[str, int]:
        self._session.flush()
        rows = self._session.execute(
            select(MigrationItemModel.status, func.count())
            .where(MigrationItemModel.migration_folder_id == migration_folder_id)
            .group_by(MigrationItemModel.status)
        ).all()
        counts: dict[str, int] = defaultdict(int)
        for status, count in rows:
            counts[status] = count
        return dict(counts)

    def sum_uploaded_size_bytes(self, migration_folder_id: str) -> int:
        """Bytes of items whose media is safely persisted in Google Photos
        — not gated on `status == "uploaded"` alone, since an item keeps
        that byte count once it moves on into the Phase 7 cleanup steps
        (`SUCCESSFULLY_UPLOADED_ITEM_STATUSES`); otherwise this would
        regress as cleanup progressed."""
        self._session.flush()
        total = self._session.execute(
            select(func.coalesce(func.sum(MigrationItemModel.size_bytes), 0)).where(
                MigrationItemModel.migration_folder_id == migration_folder_id,
                MigrationItemModel.status.in_(SUCCESSFULLY_UPLOADED_ITEM_STATUSES),
            )
        ).scalar_one()
        return int(total) if total is not None else 0

    def list_by_folder_id_page(
        self, migration_folder_id: str, *, limit: int, offset: int
    ) -> list[MigrationItem]:
        models = (
            self._session.execute(
                select(MigrationItemModel)
                .where(MigrationItemModel.migration_folder_id == migration_folder_id)
                .order_by(MigrationItemModel.file_name)
                .limit(limit)
                .offset(offset)
            )
            .scalars()
            .all()
        )
        return [_to_entity(model) for model in models]

    def count_by_compatibility(self, migration_folder_id: str) -> dict[str, int]:
        # Aggregate reads must see this transaction's own pending item
        # creates — autoflush is disabled (SS11.3), so without this a
        # same-transaction count right after inserting would undercount.
        self._session.flush()
        rows = self._session.execute(
            select(MigrationItemModel.compatibility_status, func.count())
            .where(MigrationItemModel.migration_folder_id == migration_folder_id)
            .group_by(MigrationItemModel.compatibility_status)
        ).all()
        counts: dict[str, int] = defaultdict(int)
        for compatibility_status, count in rows:
            counts[compatibility_status] = count
        return dict(counts)

    def sum_size_bytes(self, migration_folder_id: str) -> int:
        self._session.flush()
        total = self._session.execute(
            select(func.coalesce(func.sum(MigrationItemModel.size_bytes), 0)).where(
                MigrationItemModel.migration_folder_id == migration_folder_id
            )
        ).scalar_one()
        return int(total) if total is not None else 0

    def list_by_migration_id_and_statuses(
        self, migration_id: str, *, statuses: frozenset[str], limit: int, offset: int
    ) -> tuple[list[tuple[MigrationItem, str, str]], int]:
        """Items across *every* folder of one migration whose `status` is
        in `statuses`, each paired with its folder's id and display name
        (07-roadmap.md Phase 9 "Error panel"/"Unsupported file panel") — a
        cross-folder view the per-folder `list_by_folder_id_page` endpoint
        (Phase 6) was never meant to provide. Returns (page, total_count),
        same pagination shape as `MigrationRepository.list_by_user_id`."""
        self._session.flush()
        base_where = (
            MigrationFolderModel.migration_id == migration_id,
            MigrationItemModel.status.in_(statuses),
        )
        total = self._session.execute(
            select(func.count())
            .select_from(MigrationItemModel)
            .join(
                MigrationFolderModel,
                MigrationItemModel.migration_folder_id == MigrationFolderModel.id,
            )
            .where(*base_where)
        ).scalar_one()
        rows = self._session.execute(
            select(MigrationItemModel, MigrationFolderModel.id, MigrationFolderModel.source_name)
            .join(
                MigrationFolderModel,
                MigrationItemModel.migration_folder_id == MigrationFolderModel.id,
            )
            .where(*base_where)
            .order_by(MigrationItemModel.file_name)
            .limit(limit)
            .offset(offset)
        ).all()
        return [
            (_to_entity(item_model), folder_id, folder_name)
            for item_model, folder_id, folder_name in rows
        ], int(total)

    def list_all_by_migration_id_and_statuses(
        self, migration_id: str, *, statuses: frozenset[str]
    ) -> list[tuple[MigrationItem, str, str]]:
        self._session.flush()
        rows = self._session.execute(
            select(MigrationItemModel, MigrationFolderModel.id, MigrationFolderModel.source_name)
            .join(
                MigrationFolderModel,
                MigrationItemModel.migration_folder_id == MigrationFolderModel.id,
            )
            .where(
                MigrationFolderModel.migration_id == migration_id,
                MigrationItemModel.status.in_(statuses),
            )
            .order_by(MigrationItemModel.file_name)
        ).all()
        return [
            (_to_entity(item_model), folder_id, folder_name)
            for item_model, folder_id, folder_name in rows
        ]
