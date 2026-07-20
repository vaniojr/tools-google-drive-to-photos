from collections.abc import Generator

from fastapi import Cookie, Depends, Request
from sqlalchemy.orm import Session

from app.application.services.google_access_token_service import GoogleAccessTokenService
from app.application.use_cases.authenticate_with_google import AuthenticateWithGoogleUseCase
from app.application.use_cases.cancel_migration import CancelMigrationUseCase
from app.application.use_cases.confirm_migration import ConfirmMigrationUseCase
from app.application.use_cases.create_migration_draft import CreateMigrationDraftUseCase
from app.application.use_cases.generate_dry_run import GenerateDryRunUseCase
from app.application.use_cases.get_audit_timeline import GetAuditTimelineUseCase
from app.application.use_cases.get_current_session import GetCurrentSessionUseCase
from app.application.use_cases.get_dashboard_summary import GetDashboardSummaryUseCase
from app.application.use_cases.get_export_for_download import GetExportForDownloadUseCase
from app.application.use_cases.get_migration import GetMigrationUseCase
from app.application.use_cases.get_migration_items import GetMigrationItemsUseCase
from app.application.use_cases.get_migration_review_items import (
    GetMigrationReviewItemsUseCase,
)
from app.application.use_cases.get_worker_health import GetWorkerHealthUseCase
from app.application.use_cases.list_albums import ListAlbumsUseCase
from app.application.use_cases.list_drive_folders import ListDriveFoldersUseCase
from app.application.use_cases.list_exports import ListExportsUseCase
from app.application.use_cases.list_migrations import ListMigrationsUseCase
from app.application.use_cases.logout import LogoutUseCase
from app.application.use_cases.request_export import RequestExportUseCase
from app.application.use_cases.retry_migration import RetryMigrationUseCase
from app.application.use_cases.retry_migration_folder import RetryMigrationFolderUseCase
from app.application.use_cases.retry_migration_item import RetryMigrationItemUseCase
from app.application.use_cases.search_drive_folders import SearchDriveFoldersUseCase
from app.application.use_cases.start_google_login import StartGoogleLoginUseCase
from app.application.use_cases.validate_session import ValidateSessionUseCase
from app.domain.clock import SystemClock
from app.domain.entities import User
from app.domain.errors import AuthenticationError
from app.infrastructure.config.settings import get_settings
from app.infrastructure.database.repositories.album_repository import SqlAlchemyAlbumRepository
from app.infrastructure.database.repositories.application_settings_repository import (
    SqlAlchemyApplicationSettingsRepository,
)
from app.infrastructure.database.repositories.audit_event_repository import (
    SqlAlchemyAuditEventRepository,
)
from app.infrastructure.database.repositories.export_repository import SqlAlchemyExportRepository
from app.infrastructure.database.repositories.job_repository import SqlAlchemyJobRepository
from app.infrastructure.database.repositories.migration_folder_repository import (
    SqlAlchemyMigrationFolderRepository,
)
from app.infrastructure.database.repositories.migration_item_repository import (
    SqlAlchemyMigrationItemRepository,
)
from app.infrastructure.database.repositories.migration_repository import (
    SqlAlchemyMigrationRepository,
)
from app.infrastructure.database.repositories.oauth_credential_repository import (
    SqlAlchemyOAuthCredentialRepository,
)
from app.infrastructure.database.repositories.session_repository import (
    SqlAlchemySessionRepository,
)
from app.infrastructure.database.repositories.user_repository import SqlAlchemyUserRepository
from app.infrastructure.database.repositories.worker_repository import SqlAlchemyWorkerRepository
from app.integrations.google.drive_port import GoogleDrivePort
from app.integrations.google.oauth_port import GoogleOAuthPort

SESSION_COOKIE_NAME = "session_token"


def get_db_session(request: Request) -> Generator[Session]:
    """One transaction per request: commit on success, roll back on any
    exception (10-coding-standards.md SS11.3/SS11.4)."""
    session = request.app.state.session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_google_oauth_port(request: Request) -> GoogleOAuthPort:
    return request.app.state.google_oauth_port  # type: ignore[no-any-return]


def get_start_google_login_use_case(
    oauth_port: GoogleOAuthPort = Depends(get_google_oauth_port),
) -> StartGoogleLoginUseCase:
    return StartGoogleLoginUseCase(oauth_port, get_settings().google_redirect_uri)


def get_authenticate_with_google_use_case(
    request: Request,
    session: Session = Depends(get_db_session),
    oauth_port: GoogleOAuthPort = Depends(get_google_oauth_port),
) -> AuthenticateWithGoogleUseCase:
    settings = get_settings()
    return AuthenticateWithGoogleUseCase(
        oauth_port=oauth_port,
        user_repository=SqlAlchemyUserRepository(session),
        session_repository=SqlAlchemySessionRepository(session),
        credential_repository=SqlAlchemyOAuthCredentialRepository(session),
        settings_repository=SqlAlchemyApplicationSettingsRepository(session),
        token_encryption=request.app.state.token_encryption,
        clock=SystemClock(),
        redirect_uri=settings.google_redirect_uri,
        session_ttl_hours=settings.session_ttl_hours,
    )


def get_validate_session_use_case(
    session: Session = Depends(get_db_session),
) -> ValidateSessionUseCase:
    return ValidateSessionUseCase(
        SqlAlchemySessionRepository(session), SqlAlchemyUserRepository(session), SystemClock()
    )


def get_logout_use_case(session: Session = Depends(get_db_session)) -> LogoutUseCase:
    return LogoutUseCase(SqlAlchemySessionRepository(session), SystemClock())


def get_google_drive_port(request: Request) -> GoogleDrivePort:
    return request.app.state.google_drive_port  # type: ignore[no-any-return]


def get_google_access_token_service(
    request: Request,
    session: Session = Depends(get_db_session),
    oauth_port: GoogleOAuthPort = Depends(get_google_oauth_port),
) -> GoogleAccessTokenService:
    return GoogleAccessTokenService(
        credential_repository=SqlAlchemyOAuthCredentialRepository(session),
        oauth_port=oauth_port,
        token_encryption=request.app.state.token_encryption,
        clock=SystemClock(),
    )


def get_list_drive_folders_use_case(
    drive_port: GoogleDrivePort = Depends(get_google_drive_port),
    token_service: GoogleAccessTokenService = Depends(get_google_access_token_service),
) -> ListDriveFoldersUseCase:
    return ListDriveFoldersUseCase(drive_port=drive_port, token_service=token_service)


def get_search_drive_folders_use_case(
    drive_port: GoogleDrivePort = Depends(get_google_drive_port),
    token_service: GoogleAccessTokenService = Depends(get_google_access_token_service),
) -> SearchDriveFoldersUseCase:
    return SearchDriveFoldersUseCase(drive_port=drive_port, token_service=token_service)


def get_current_session_use_case(
    session: Session = Depends(get_db_session),
) -> GetCurrentSessionUseCase:
    return GetCurrentSessionUseCase(SqlAlchemyOAuthCredentialRepository(session))


def get_create_migration_draft_use_case(
    session: Session = Depends(get_db_session),
) -> CreateMigrationDraftUseCase:
    settings = get_settings()
    return CreateMigrationDraftUseCase(
        migration_repository=SqlAlchemyMigrationRepository(session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(session),
        job_repository=SqlAlchemyJobRepository(session),
        application_settings_repository=SqlAlchemyApplicationSettingsRepository(session),
        clock=SystemClock(),
        default_max_attempts=settings.max_retries,
    )


def get_migration_use_case(session: Session = Depends(get_db_session)) -> GetMigrationUseCase:
    return GetMigrationUseCase(
        migration_repository=SqlAlchemyMigrationRepository(session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(session),
    )


def get_migration_items_use_case(
    session: Session = Depends(get_db_session),
) -> GetMigrationItemsUseCase:
    return GetMigrationItemsUseCase(
        migration_repository=SqlAlchemyMigrationRepository(session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(session),
        migration_item_repository=SqlAlchemyMigrationItemRepository(session),
    )


def get_generate_dry_run_use_case(
    session: Session = Depends(get_db_session),
) -> GenerateDryRunUseCase:
    return GenerateDryRunUseCase(
        migration_repository=SqlAlchemyMigrationRepository(session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(session),
        migration_item_repository=SqlAlchemyMigrationItemRepository(session),
        album_repository=SqlAlchemyAlbumRepository(session),
        clock=SystemClock(),
    )


def get_confirm_migration_use_case(
    session: Session = Depends(get_db_session),
) -> ConfirmMigrationUseCase:
    settings = get_settings()
    return ConfirmMigrationUseCase(
        migration_repository=SqlAlchemyMigrationRepository(session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(session),
        job_repository=SqlAlchemyJobRepository(session),
        application_settings_repository=SqlAlchemyApplicationSettingsRepository(session),
        clock=SystemClock(),
        default_max_attempts=settings.max_retries,
    )


def get_list_albums_use_case(session: Session = Depends(get_db_session)) -> ListAlbumsUseCase:
    return ListAlbumsUseCase(album_repository=SqlAlchemyAlbumRepository(session))


def get_cancel_migration_use_case(
    session: Session = Depends(get_db_session),
) -> CancelMigrationUseCase:
    return CancelMigrationUseCase(
        migration_repository=SqlAlchemyMigrationRepository(session),
        job_repository=SqlAlchemyJobRepository(session),
        audit_event_repository=SqlAlchemyAuditEventRepository(session),
        clock=SystemClock(),
    )


def get_retry_migration_item_use_case(
    session: Session = Depends(get_db_session),
) -> RetryMigrationItemUseCase:
    settings = get_settings()
    return RetryMigrationItemUseCase(
        migration_repository=SqlAlchemyMigrationRepository(session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(session),
        migration_item_repository=SqlAlchemyMigrationItemRepository(session),
        job_repository=SqlAlchemyJobRepository(session),
        audit_event_repository=SqlAlchemyAuditEventRepository(session),
        application_settings_repository=SqlAlchemyApplicationSettingsRepository(session),
        default_max_attempts=settings.max_retries,
        clock=SystemClock(),
    )


def get_retry_migration_folder_use_case(
    session: Session = Depends(get_db_session),
) -> RetryMigrationFolderUseCase:
    settings = get_settings()
    return RetryMigrationFolderUseCase(
        migration_repository=SqlAlchemyMigrationRepository(session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(session),
        migration_item_repository=SqlAlchemyMigrationItemRepository(session),
        job_repository=SqlAlchemyJobRepository(session),
        audit_event_repository=SqlAlchemyAuditEventRepository(session),
        application_settings_repository=SqlAlchemyApplicationSettingsRepository(session),
        retry_migration_item_use_case=RetryMigrationItemUseCase(
            migration_repository=SqlAlchemyMigrationRepository(session),
            migration_folder_repository=SqlAlchemyMigrationFolderRepository(session),
            migration_item_repository=SqlAlchemyMigrationItemRepository(session),
            job_repository=SqlAlchemyJobRepository(session),
            audit_event_repository=SqlAlchemyAuditEventRepository(session),
            application_settings_repository=SqlAlchemyApplicationSettingsRepository(session),
            default_max_attempts=settings.max_retries,
            clock=SystemClock(),
        ),
        default_max_attempts=settings.max_retries,
        clock=SystemClock(),
    )


def get_retry_migration_use_case(
    session: Session = Depends(get_db_session),
) -> RetryMigrationUseCase:
    settings = get_settings()
    retry_item = RetryMigrationItemUseCase(
        migration_repository=SqlAlchemyMigrationRepository(session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(session),
        migration_item_repository=SqlAlchemyMigrationItemRepository(session),
        job_repository=SqlAlchemyJobRepository(session),
        audit_event_repository=SqlAlchemyAuditEventRepository(session),
        application_settings_repository=SqlAlchemyApplicationSettingsRepository(session),
        default_max_attempts=settings.max_retries,
        clock=SystemClock(),
    )
    return RetryMigrationUseCase(
        migration_repository=SqlAlchemyMigrationRepository(session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(session),
        audit_event_repository=SqlAlchemyAuditEventRepository(session),
        retry_migration_folder_use_case=RetryMigrationFolderUseCase(
            migration_repository=SqlAlchemyMigrationRepository(session),
            migration_folder_repository=SqlAlchemyMigrationFolderRepository(session),
            migration_item_repository=SqlAlchemyMigrationItemRepository(session),
            job_repository=SqlAlchemyJobRepository(session),
            audit_event_repository=SqlAlchemyAuditEventRepository(session),
            application_settings_repository=SqlAlchemyApplicationSettingsRepository(session),
            retry_migration_item_use_case=retry_item,
            default_max_attempts=settings.max_retries,
            clock=SystemClock(),
        ),
        clock=SystemClock(),
    )


def get_list_migrations_use_case(
    session: Session = Depends(get_db_session),
) -> ListMigrationsUseCase:
    return ListMigrationsUseCase(migration_repository=SqlAlchemyMigrationRepository(session))


def get_migration_review_items_use_case(
    session: Session = Depends(get_db_session),
) -> GetMigrationReviewItemsUseCase:
    return GetMigrationReviewItemsUseCase(
        migration_repository=SqlAlchemyMigrationRepository(session),
        migration_item_repository=SqlAlchemyMigrationItemRepository(session),
    )


def get_audit_timeline_use_case(
    session: Session = Depends(get_db_session),
) -> GetAuditTimelineUseCase:
    return GetAuditTimelineUseCase(
        migration_repository=SqlAlchemyMigrationRepository(session),
        audit_event_repository=SqlAlchemyAuditEventRepository(session),
    )


def get_request_export_use_case(
    session: Session = Depends(get_db_session),
) -> RequestExportUseCase:
    settings = get_settings()
    return RequestExportUseCase(
        migration_repository=SqlAlchemyMigrationRepository(session),
        export_repository=SqlAlchemyExportRepository(session),
        job_repository=SqlAlchemyJobRepository(session),
        application_settings_repository=SqlAlchemyApplicationSettingsRepository(session),
        clock=SystemClock(),
        default_max_attempts=settings.max_retries,
    )


def get_list_exports_use_case(session: Session = Depends(get_db_session)) -> ListExportsUseCase:
    return ListExportsUseCase(
        migration_repository=SqlAlchemyMigrationRepository(session),
        export_repository=SqlAlchemyExportRepository(session),
    )


def get_export_for_download_use_case(
    session: Session = Depends(get_db_session),
) -> GetExportForDownloadUseCase:
    return GetExportForDownloadUseCase(export_repository=SqlAlchemyExportRepository(session))


def get_dashboard_summary_use_case(
    session: Session = Depends(get_db_session),
) -> GetDashboardSummaryUseCase:
    return GetDashboardSummaryUseCase(
        migration_repository=SqlAlchemyMigrationRepository(session),
        album_repository=SqlAlchemyAlbumRepository(session),
    )


def get_worker_health_use_case(
    session: Session = Depends(get_db_session),
) -> GetWorkerHealthUseCase:
    return GetWorkerHealthUseCase(
        worker_repository=SqlAlchemyWorkerRepository(session), clock=SystemClock()
    )


def get_current_user(
    session_token: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
    use_case: ValidateSessionUseCase = Depends(get_validate_session_use_case),
) -> User:
    """Shared dependency for any future route that requires an authenticated
    user (10-coding-standards.md: "Current user dependency")."""
    if session_token is None:
        raise AuthenticationError("No session cookie was provided.", code="AUTH_SESSION_MISSING")
    return use_case.execute(session_token)
