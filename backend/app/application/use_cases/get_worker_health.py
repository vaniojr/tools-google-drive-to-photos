from dataclasses import dataclass
from datetime import datetime

from app.domain.clock import Clock
from app.domain.repositories import WorkerRepository


@dataclass(frozen=True)
class WorkerHealthEntry:
    id: str
    status: str
    is_healthy: bool
    last_heartbeat_at: datetime
    hostname: str | None


class GetWorkerHealthUseCase:
    """Reports every worker's registered status and heartbeat freshness
    (07-roadmap.md Phase 9 "Worker status") — the same staleness rule the
    Docker healthcheck already uses (`app/worker/healthcheck.py`,
    DEC-037), so the dashboard badge and the container healthcheck can
    never disagree about what "healthy" means."""

    def __init__(self, *, worker_repository: WorkerRepository, clock: Clock) -> None:
        self._workers = worker_repository
        self._clock = clock

    def execute(self, *, health_timeout_seconds: int) -> list[WorkerHealthEntry]:
        now = self._clock.now()
        workers = self._workers.list_all()
        return [
            WorkerHealthEntry(
                id=worker.id,
                status=worker.status,
                is_healthy=(now - worker.last_heartbeat_at).total_seconds()
                < health_timeout_seconds,
                last_heartbeat_at=worker.last_heartbeat_at,
                hostname=worker.hostname,
            )
            for worker in workers
        ]
