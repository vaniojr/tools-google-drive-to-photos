from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.application.use_cases.get_worker_health import GetWorkerHealthUseCase
from app.infrastructure.database.repositories.worker_repository import SqlAlchemyWorkerRepository
from app.worker.heartbeat import upsert_heartbeat
from tests.support import FakeClock

pytestmark = pytest.mark.unit

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def test_reports_a_recently_heartbeating_worker_as_healthy(db_session: Session) -> None:
    upsert_heartbeat(db_session, worker_id="worker-1", hostname="worker-1", status="idle")
    db_session.commit()
    use_case = GetWorkerHealthUseCase(
        worker_repository=SqlAlchemyWorkerRepository(db_session), clock=FakeClock(datetime.now(UTC))
    )

    entries = use_case.execute(health_timeout_seconds=60)

    assert len(entries) == 1
    assert entries[0].id == "worker-1"
    assert entries[0].is_healthy is True


def test_reports_a_stale_worker_as_unhealthy(db_session: Session) -> None:
    upsert_heartbeat(db_session, worker_id="worker-1", hostname="worker-1", status="idle")
    db_session.commit()
    stale_clock = FakeClock(datetime.now(UTC) + timedelta(seconds=120))
    use_case = GetWorkerHealthUseCase(
        worker_repository=SqlAlchemyWorkerRepository(db_session), clock=stale_clock
    )

    entries = use_case.execute(health_timeout_seconds=60)

    assert entries[0].is_healthy is False


def test_returns_an_empty_list_when_no_worker_has_ever_registered(db_session: Session) -> None:
    use_case = GetWorkerHealthUseCase(
        worker_repository=SqlAlchemyWorkerRepository(db_session), clock=FakeClock(NOW)
    )

    assert use_case.execute(health_timeout_seconds=60) == []
