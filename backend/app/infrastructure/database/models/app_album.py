import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database.base import Base


class AppAlbumModel(Base):
    """Persistence model for the `app_albums` table (05-modelo-dados.md
    SS12): Google Photos albums created and managed by this application."""

    __tablename__ = "app_albums"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "google_photos_album_id", name="uq_app_albums_user_google_photos_album"
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    google_photos_album_id: Mapped[str] = mapped_column(String(255), nullable=False)
    title: Mapped[str] = mapped_column(String(512), nullable=False, index=True)
    source_drive_folder_id: Mapped[str | None] = mapped_column(String(255))
    source_drive_folder_name: Mapped[str | None] = mapped_column(String(1024))
    media_item_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cover_photo_url: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    last_synced_at: Mapped[datetime | None] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(nullable=False)
    updated_at: Mapped[datetime] = mapped_column(nullable=False)
