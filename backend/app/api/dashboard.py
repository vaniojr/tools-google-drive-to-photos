from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.api.dependencies import (
    get_current_user,
    get_dashboard_summary_use_case,
    get_worker_health_use_case,
)
from app.application.use_cases.get_dashboard_summary import (
    DashboardSummary,
    GetDashboardSummaryUseCase,
)
from app.application.use_cases.get_worker_health import GetWorkerHealthUseCase, WorkerHealthEntry
from app.domain.entities import User
from app.infrastructure.config.settings import get_settings

router = APIRouter(prefix="/api", tags=["dashboard"])


class DashboardSummaryResponse(BaseModel):
    totalMigrations: int
    activeMigrations: int
    totalAlbums: int
    completedFileCount: int
    processedBytes: int
    failedItemsCount: int


def _to_summary_response(summary: DashboardSummary) -> DashboardSummaryResponse:
    return DashboardSummaryResponse(
        totalMigrations=summary.total_migrations,
        activeMigrations=summary.active_migrations,
        totalAlbums=summary.total_albums,
        completedFileCount=summary.completed_file_count,
        processedBytes=summary.processed_bytes,
        failedItemsCount=summary.failed_items_count,
    )


@router.get("/dashboard/summary")
def get_dashboard_summary(
    user: User = Depends(get_current_user),
    use_case: GetDashboardSummaryUseCase = Depends(get_dashboard_summary_use_case),
) -> DashboardSummaryResponse:
    """Aggregated metrics for the dashboard (07-roadmap.md Phase 9
    "Dashboard") — scoped to the caller's own migrations/albums, never
    account-wide across users."""
    summary = use_case.execute(user_id=user.id)
    return _to_summary_response(summary)


class WorkerHealthEntryResponse(BaseModel):
    id: str
    status: str
    isHealthy: bool
    lastHeartbeatAt: str
    hostname: str | None


@router.get("/workers")
def get_worker_health(
    user: User = Depends(get_current_user),
    use_case: GetWorkerHealthUseCase = Depends(get_worker_health_use_case),
) -> list[WorkerHealthEntryResponse]:
    """Worker registration/heartbeat status (07-roadmap.md Phase 9
    "Worker status") — the same staleness threshold as the Docker
    healthcheck (DEC-037), so the dashboard badge never disagrees with
    what actually keeps the container marked healthy."""
    settings = get_settings()
    entries: list[WorkerHealthEntry] = use_case.execute(
        health_timeout_seconds=settings.worker_health_timeout_seconds
    )
    return [
        WorkerHealthEntryResponse(
            id=entry.id,
            status=entry.status,
            isHealthy=entry.is_healthy,
            lastHeartbeatAt=entry.last_heartbeat_at.isoformat(),
            hostname=entry.hostname,
        )
        for entry in entries
    ]
