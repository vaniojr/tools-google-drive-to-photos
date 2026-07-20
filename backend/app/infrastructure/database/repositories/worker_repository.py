from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.entities import Worker
from app.infrastructure.database.models.worker import WorkerModel


def _to_entity(model: WorkerModel) -> Worker:
    return Worker(
        id=model.id,
        status=model.status,
        started_at=model.started_at,
        last_heartbeat_at=model.last_heartbeat_at,
        hostname=model.hostname,
        current_job_id=model.current_job_id,
        stopped_at=model.stopped_at,
        version=model.version,
    )


class SqlAlchemyWorkerRepository:
    """Read-only SQLAlchemy-backed implementation of the WorkerRepository
    protocol (05-modelo-dados.md SS18) — writes stay on
    `app/worker/heartbeat.py`'s raw `WorkerModel` access."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def list_all(self) -> list[Worker]:
        models = (
            self._session.execute(select(WorkerModel).order_by(WorkerModel.started_at.desc()))
            .scalars()
            .all()
        )
        return [_to_entity(model) for model in models]
