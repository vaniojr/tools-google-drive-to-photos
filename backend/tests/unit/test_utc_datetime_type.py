from datetime import UTC, datetime

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.infrastructure.database.models.worker import WorkerModel
from app.worker.heartbeat import upsert_heartbeat

pytestmark = pytest.mark.unit


def test_heartbeat_survives_a_fresh_session_as_timezone_aware_utc(
    session_factory: sessionmaker[Session],
) -> None:
    """Regression test: a naive datetime read back from SQLite must not
    break arithmetic against datetime.now(UTC).

    Writing and re-reading within the *same* session hides this bug because
    SQLAlchemy's identity map returns the original Python object rather than
    re-parsing it from SQLite. This test forces a second, independent
    session so the value is actually deserialized by the driver, the way
    the worker healthcheck CLI command (a separate process) does it.
    """
    writer_session = session_factory()
    try:
        upsert_heartbeat(writer_session, worker_id="worker-1", hostname="worker-1", status="idle")
        writer_session.commit()
    finally:
        writer_session.close()

    reader_session = session_factory()
    try:
        worker = reader_session.get(WorkerModel, "worker-1")
        assert worker is not None

        assert worker.last_heartbeat_at.tzinfo is not None

        age = datetime.now(UTC) - worker.last_heartbeat_at
        assert age.total_seconds() >= 0
    finally:
        reader_session.close()
