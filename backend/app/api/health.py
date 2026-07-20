import logging

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.dependencies import get_db_session
from app.domain.errors import InfrastructureError

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live")
async def liveness() -> dict[str, str]:
    """Confirm the process is running. Never touches the database
    (04-docker.md SS16.1)."""
    return {"status": "alive"}


@router.get("/ready")
async def readiness(session: Session = Depends(get_db_session)) -> dict[str, str]:
    """Confirm database access and schema migration compatibility.

    Does not depend on Google APIs being reachable (04-docker.md SS16.2) —
    there are none configured yet in this phase.
    """
    try:
        session.execute(text("SELECT 1"))
        version_row = session.execute(text("SELECT version_num FROM alembic_version")).first()
    except Exception as exc:
        logger.error("readiness_check_failed", exc_info=exc)
        raise InfrastructureError("Database is not ready.") from exc

    if version_row is None:
        raise InfrastructureError("Database schema has not been migrated yet.")

    return {"status": "ready"}
