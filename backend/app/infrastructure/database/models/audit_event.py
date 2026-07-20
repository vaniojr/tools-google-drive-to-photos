import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database.base import Base


class AuditEventModel(Base):
    """Persistence model for the `audit_events` table (05-modelo-dados.md
    SS19): an immutable, append-only audit trail. No `updated_at` — events
    are never modified after being written.

    The Python attribute is `event_metadata`, not `metadata` — `metadata`
    is reserved on every SQLAlchemy declarative model (`Base.metadata`)."""

    __tablename__ = "audit_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    migration_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("migrations.id", ondelete="CASCADE"), index=True
    )
    migration_folder_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("migration_folders.id", ondelete="CASCADE")
    )
    migration_item_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("migration_items.id", ondelete="CASCADE"), index=True
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    previous_status: Mapped[str | None] = mapped_column(String(32))
    new_status: Mapped[str | None] = mapped_column(String(32))
    message: Mapped[str | None] = mapped_column(Text)
    event_metadata: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    correlation_id: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(nullable=False, index=True)
