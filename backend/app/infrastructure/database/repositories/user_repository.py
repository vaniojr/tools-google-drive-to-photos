from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.entities import User
from app.domain.errors import NotFoundError
from app.infrastructure.database.models.user import UserModel


def _to_entity(model: UserModel) -> User:
    return User(
        id=model.id,
        google_subject=model.google_subject,
        email=model.email,
        display_name=model.display_name,
        profile_image_url=model.profile_image_url,
        is_active=model.is_active,
        last_login_at=model.last_login_at,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


class SqlAlchemyUserRepository:
    """SQLAlchemy-backed implementation of the UserRepository protocol."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, user_id: str) -> User | None:
        model = self._session.get(UserModel, user_id)
        return _to_entity(model) if model else None

    def get_by_google_subject(self, google_subject: str) -> User | None:
        model = self._session.execute(
            select(UserModel).where(UserModel.google_subject == google_subject)
        ).scalar_one_or_none()
        return _to_entity(model) if model else None

    def create(self, user: User) -> None:
        self._session.add(
            UserModel(
                id=user.id,
                google_subject=user.google_subject,
                email=user.email,
                display_name=user.display_name,
                profile_image_url=user.profile_image_url,
                is_active=user.is_active,
                last_login_at=user.last_login_at,
                created_at=user.created_at,
                updated_at=user.updated_at,
            )
        )
        # Flush so callers can create dependent rows (settings, credentials,
        # sessions) referencing this user_id within the same transaction —
        # the session factory disables autoflush (SS11.3), so this would
        # otherwise fail a foreign key check before commit.
        self._session.flush()

    def update(self, user: User) -> None:
        model = self._session.get(UserModel, user.id)
        if model is None:
            raise NotFoundError(f"User {user.id} does not exist.", code="USER_NOT_FOUND")
        model.email = user.email
        model.display_name = user.display_name
        model.profile_image_url = user.profile_image_url
        model.is_active = user.is_active
        model.last_login_at = user.last_login_at
        model.updated_at = user.updated_at
