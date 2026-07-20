import pytest
from sqlalchemy.orm import Session

from app.infrastructure.database.models.worker import WorkerModel
from app.worker.heartbeat import mark_stopped, upsert_heartbeat

pytestmark = pytest.mark.unit


def test_upsert_heartbeat_creates_new_worker_row(db_session: Session) -> None:
    upsert_heartbeat(db_session, worker_id="worker-1", hostname="worker-1", status="starting")
    db_session.commit()

    worker = db_session.get(WorkerModel, "worker-1")

    assert worker is not None
    assert worker.status == "starting"
    assert worker.started_at == worker.last_heartbeat_at


def test_upsert_heartbeat_refreshes_existing_row_without_changing_started_at(
    db_session: Session,
) -> None:
    upsert_heartbeat(db_session, worker_id="worker-1", hostname="worker-1", status="starting")
    db_session.commit()
    first_started_at = db_session.get(WorkerModel, "worker-1").started_at  # type: ignore[union-attr]

    upsert_heartbeat(db_session, worker_id="worker-1", hostname="worker-1", status="idle")
    db_session.commit()

    worker = db_session.get(WorkerModel, "worker-1")
    assert worker is not None
    assert worker.status == "idle"
    assert worker.started_at == first_started_at
    assert worker.last_heartbeat_at >= first_started_at


def test_mark_stopped_records_graceful_shutdown(db_session: Session) -> None:
    upsert_heartbeat(db_session, worker_id="worker-1", hostname="worker-1", status="idle")
    db_session.commit()

    mark_stopped(db_session, worker_id="worker-1")
    db_session.commit()

    worker = db_session.get(WorkerModel, "worker-1")
    assert worker is not None
    assert worker.status == "stopped"
    assert worker.stopped_at is not None
