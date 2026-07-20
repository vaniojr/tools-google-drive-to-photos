import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database.base import Base


class WorkerModel(Base):
    """Persistence model for the `workers` table (05-modelo-dados.md SS18).

    Created in Phase 0 instead of Phase 3 (DEC-036) so the worker heartbeat
    has somewhere real to persist. `current_job_id` got its foreign key
    constraint only now, in Phase 3, once the `jobs` table it points to
    exists (07-roadmap.md SS7 Database Deliverables: "finalize").
    """

    __tablename__ = "workers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    hostname: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    current_job_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("jobs.id", ondelete="SET NULL")
    )
    started_at: Mapped[datetime] = mapped_column(nullable=False)
    last_heartbeat_at: Mapped[datetime] = mapped_column(nullable=False)
    stopped_at: Mapped[datetime | None] = mapped_column()
    version: Mapped[str | None] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(nullable=False)
    updated_at: Mapped[datetime] = mapped_column(nullable=False)
