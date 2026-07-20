import uuid
from datetime import datetime

from sqlalchemy import BigInteger, Boolean, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database.base import Base


class MigrationModel(Base):
    """Persistence model for the `migrations` table (05-modelo-dados.md SS13).

    Every documented column is declared now, following the same
    full-schema-upfront approach the `workers` table used in Phase 0
    (DEC-036) — only the draft/inventory columns are actually written to by
    Phase 3 code; the rest stay unused (NULL/default) until their phase.
    """

    __tablename__ = "migrations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    requested_folder_count: Mapped[int] = mapped_column(Integer, nullable=False)
    total_folder_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_file_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    supported_file_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unsupported_file_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completed_file_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_file_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cleanup_failed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    processed_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    is_cleanup_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    dry_run_snapshot: Mapped[str | None] = mapped_column(Text)
    confirmation_version: Mapped[int | None] = mapped_column(Integer)
    cancellation_requested_at: Mapped[datetime | None] = mapped_column()
    started_at: Mapped[datetime | None] = mapped_column()
    completed_at: Mapped[datetime | None] = mapped_column()
    failed_at: Mapped[datetime | None] = mapped_column()
    cancelled_at: Mapped[datetime | None] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(nullable=False)
    updated_at: Mapped[datetime] = mapped_column(nullable=False)
