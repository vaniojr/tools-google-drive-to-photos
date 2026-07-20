"""Importing this package registers every ORM model on `Base.metadata`, so
Alembic autogenerate and `Base.metadata.create_all()` see the full schema
from a single import (see migrations/env.py)."""

from app.infrastructure.database.models.app_album import AppAlbumModel
from app.infrastructure.database.models.application_setting import ApplicationSettingModel
from app.infrastructure.database.models.audit_event import AuditEventModel
from app.infrastructure.database.models.export import ExportModel
from app.infrastructure.database.models.job import JobModel
from app.infrastructure.database.models.migration import MigrationModel
from app.infrastructure.database.models.migration_folder import MigrationFolderModel
from app.infrastructure.database.models.migration_item import MigrationItemModel
from app.infrastructure.database.models.oauth_credential import OAuthCredentialModel
from app.infrastructure.database.models.user import UserModel
from app.infrastructure.database.models.user_session import UserSessionModel
from app.infrastructure.database.models.worker import WorkerModel

__all__ = [
    "AppAlbumModel",
    "ApplicationSettingModel",
    "AuditEventModel",
    "ExportModel",
    "JobModel",
    "MigrationFolderModel",
    "MigrationItemModel",
    "MigrationModel",
    "OAuthCredentialModel",
    "UserModel",
    "UserSessionModel",
    "WorkerModel",
]
