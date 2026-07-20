import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database.base import Base


class MigrationFolderModel(Base):
    """Persistence model for the `migration_folders` table
    (05-modelo-dados.md SS14). A Drive folder may appear in several separate
    migrations, but not twice within the same one."""

    __tablename__ = "migration_folders"
    __table_args__ = (
        UniqueConstraint(
            "migration_id",
            "google_drive_folder_id",
            name="uq_migration_folders_migration_drive_folder",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    migration_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("migrations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    google_drive_folder_id: Mapped[str] = mapped_column(String(255), nullable=False)
    source_name: Mapped[str] = mapped_column(String(1024), nullable=False)
    source_path: Mapped[str | None] = mapped_column(Text)
    target_album_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("app_albums.id", ondelete="SET NULL")
    )
    target_album_title: Mapped[str | None] = mapped_column(String(512))
    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    total_file_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    supported_file_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unsupported_file_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completed_file_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_file_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    started_at: Mapped[datetime | None] = mapped_column()
    completed_at: Mapped[datetime | None] = mapped_column()
    trashed_at: Mapped[datetime | None] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(nullable=False)
    updated_at: Mapped[datetime] = mapped_column(nullable=False)
