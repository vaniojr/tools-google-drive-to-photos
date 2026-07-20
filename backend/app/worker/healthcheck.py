import sys
from datetime import UTC, datetime

from sqlalchemy import select

from app.infrastructure.config.settings import get_settings
from app.infrastructure.database.models.worker import WorkerModel
from app.infrastructure.database.session import create_session_factory, create_sqlite_engine
from app.worker.identity import resolve_worker_id


def is_healthy() -> bool:
    """True when this worker's own row has a heartbeat within the configured
    staleness threshold (DEC-037). Used as the Docker healthcheck command
    since the worker exposes no HTTP port (04-docker.md SS6.3)."""
    settings = get_settings()
    engine = create_sqlite_engine(settings)
    try:
        session_factory = create_session_factory(engine)
        with session_factory() as session:
            last_heartbeat_at = session.execute(
                select(WorkerModel.last_heartbeat_at).where(WorkerModel.id == resolve_worker_id())
            ).scalar_one_or_none()
    finally:
        engine.dispose()

    if last_heartbeat_at is None:
        return False

    age_seconds = (datetime.now(UTC) - last_heartbeat_at).total_seconds()
    return age_seconds < settings.worker_health_timeout_seconds


def main() -> None:
    sys.exit(0 if is_healthy() else 1)


if __name__ == "__main__":
    main()
