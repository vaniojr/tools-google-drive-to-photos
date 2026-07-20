from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.entities import ApplicationSettings
from app.infrastructure.database.models.application_setting import ApplicationSettingModel


def _to_entity(model: ApplicationSettingModel) -> ApplicationSettings:
    return ApplicationSettings(
        id=model.id,
        user_id=model.user_id,
        delete_after_upload=model.delete_after_upload,
        upload_concurrency=model.upload_concurrency,
        max_retry_attempts=model.max_retry_attempts,
        language=model.language,
        timezone=model.timezone,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


class SqlAlchemyApplicationSettingsRepository:
    """SQLAlchemy-backed implementation of the ApplicationSettingsRepository protocol."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_user_id(self, user_id: str) -> ApplicationSettings | None:
        model = self._session.execute(
            select(ApplicationSettingModel).where(ApplicationSettingModel.user_id == user_id)
        ).scalar_one_or_none()
        return _to_entity(model) if model else None

    def create(self, settings: ApplicationSettings) -> None:
        self._session.add(
            ApplicationSettingModel(
                id=settings.id,
                user_id=settings.user_id,
                delete_after_upload=settings.delete_after_upload,
                upload_concurrency=settings.upload_concurrency,
                max_retry_attempts=settings.max_retry_attempts,
                language=settings.language,
                timezone=settings.timezone,
                created_at=settings.created_at,
                updated_at=settings.updated_at,
            )
        )
