import uuid
from datetime import datetime

from sqlalchemy import BigInteger, Boolean, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database.base import Base


class MigrationItemModel(Base):
    """Persistence model for the `migration_items` table
    (05-modelo-dados.md SS15). Phase 3 only ever writes `discovered`/
    `unsupported` rows; later phases carry the same row through upload."""

    __tablename__ = "migration_items"
    __table_args__ = (
        UniqueConstraint(
            "migration_folder_id",
            "google_drive_file_id",
            name="uq_migration_items_folder_drive_file",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    migration_folder_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("migration_folders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    google_drive_file_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    google_drive_version: Mapped[str | None] = mapped_column(String(64))
    file_name: Mapped[str] = mapped_column(String(1024), nullable=False)
    extension: Mapped[str | None] = mapped_column(String(32))
    mime_type: Mapped[str | None] = mapped_column(String(255))
    size_bytes: Mapped[int | None] = mapped_column(BigInteger)
    checksum_md5: Mapped[str | None] = mapped_column(String(32))
    modified_at_source: Mapped[datetime | None] = mapped_column()
    thumbnail_url: Mapped[str | None] = mapped_column(Text)
    compatibility_status: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    google_photos_media_item_id: Mapped[str | None] = mapped_column(String(255))
    google_photos_product_url: Mapped[str | None] = mapped_column(Text)
    upload_token_expires_at: Mapped[datetime | None] = mapped_column()
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cleanup_attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_error_code: Mapped[str | None] = mapped_column(String(64))
    last_error_message: Mapped[str | None] = mapped_column(Text)
    is_retryable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    uploaded_at: Mapped[datetime | None] = mapped_column()
    persisted_at: Mapped[datetime | None] = mapped_column()
    trashed_at: Mapped[datetime | None] = mapped_column()
    completed_at: Mapped[datetime | None] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(nullable=False)
    updated_at: Mapped[datetime] = mapped_column(nullable=False)
