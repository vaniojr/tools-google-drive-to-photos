from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.infrastructure.database.models.worker import WorkerModel


def upsert_heartbeat(
    session: Session,
    *,
    worker_id: str,
    hostname: str | None,
    status: str,
    version: str | None = None,
    current_job_id: str | None = None,
) -> WorkerModel:
    """Create or refresh this worker's row and heartbeat timestamp.

    Kept as a plain, synchronous function so it can be unit tested without an
    event loop or a running container (05-modelo-dados.md SS18, DEC-036).
    `current_job_id` stayed always-None before Phase 3, since there were no
    jobs to reference yet.
    """
    now = datetime.now(UTC)
    worker = session.get(WorkerModel, worker_id)

    if worker is None:
        worker = WorkerModel(
            id=worker_id,
            hostname=hostname,
            status=status,
            current_job_id=current_job_id,
            started_at=now,
            last_heartbeat_at=now,
            version=version,
            created_at=now,
            updated_at=now,
        )
        session.add(worker)
    else:
        worker.status = status
        worker.current_job_id = current_job_id
        worker.last_heartbeat_at = now
        worker.updated_at = now

    return worker


def mark_stopped(session: Session, *, worker_id: str) -> None:
    """Record a graceful shutdown (10-coding-standards.md SS13.6)."""
    now = datetime.now(UTC)
    worker = session.get(WorkerModel, worker_id)
    if worker is not None:
        worker.status = "stopped"
        worker.stopped_at = now
        worker.updated_at = now
