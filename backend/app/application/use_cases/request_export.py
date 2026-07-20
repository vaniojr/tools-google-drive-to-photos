import uuid

from app.domain.clock import Clock
from app.domain.entities import EXPORT_TYPES, Export, Job
from app.domain.errors import NotFoundError, ValidationError
from app.domain.repositories import (
    ApplicationSettingsRepository,
    ExportRepository,
    JobRepository,
    MigrationRepository,
)

GENERATE_EXPORT_JOB_TYPE = "generate_export"


class RequestExportUseCase:
    """Creates a `pending` Export row and immediately queues a
    `generate_export` job to fill it in (07-roadmap.md Phase 9 "CSV
    exports"). CSV generation always happens on the worker, never inline
    in the request/response cycle — a large migration's item list could
    take longer to serialize than an HTTP request should block for."""

    def __init__(
        self,
        *,
        migration_repository: MigrationRepository,
        export_repository: ExportRepository,
        job_repository: JobRepository,
        application_settings_repository: ApplicationSettingsRepository,
        clock: Clock,
        default_max_attempts: int,
    ) -> None:
        self._migrations = migration_repository
        self._exports = export_repository
        self._jobs = job_repository
        self._settings = application_settings_repository
        self._clock = clock
        self._default_max_attempts = default_max_attempts

    def execute(self, *, migration_id: str, user_id: str, export_type: str) -> Export:
        migration = self._migrations.get_by_id_for_user(migration_id, user_id)
        if migration is None:
            raise NotFoundError(
                f"Migration {migration_id} does not exist.", code="MIGRATION_NOT_FOUND"
            )
        if export_type not in EXPORT_TYPES:
            raise ValidationError(
                f"Unknown export type: {export_type!r}.", code="INVALID_EXPORT_TYPE"
            )

        now = self._clock.now()
        settings = self._settings.get_by_user_id(user_id)
        max_attempts = settings.max_retry_attempts if settings else self._default_max_attempts

        export = Export(
            id=str(uuid.uuid4()),
            user_id=user_id,
            migration_id=migration.id,
            export_type=export_type,
            status="pending",
            created_at=now,
        )
        self._exports.create(export)
        self._jobs.create(
            Job(
                id=str(uuid.uuid4()),
                user_id=user_id,
                migration_id=migration.id,
                job_type=GENERATE_EXPORT_JOB_TYPE,
                status="pending",
                priority=0,
                attempt_count=0,
                max_attempts=max_attempts,
                available_at=now,
                created_at=now,
                updated_at=now,
                payload={"export_id": export.id},
            )
        )
        return export
