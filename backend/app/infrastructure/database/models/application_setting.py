import uuid
from datetime import datetime

from sqlalchemy import Boolean, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database.base import Base


class ApplicationSettingModel(Base):
    """Persistence model for the `application_settings` table (05-modelo-dados.md SS21).

    One row per user, created with defaults alongside the user itself.
    """

    __tablename__ = "application_settings"
    __table_args__ = (UniqueConstraint("user_id", name="uq_application_settings_user_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    delete_after_upload: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    upload_concurrency: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    max_retry_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    language: Mapped[str] = mapped_column(String(8), nullable=False, default="pt")
    timezone: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(nullable=False)
    updated_at: Mapped[datetime] = mapped_column(nullable=False)
