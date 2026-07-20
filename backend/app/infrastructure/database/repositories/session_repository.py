from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.entities import UserSession
from app.domain.errors import NotFoundError
from app.infrastructure.database.models.user_session import UserSessionModel


def _to_entity(model: UserSessionModel) -> UserSession:
    return UserSession(
        id=model.id,
        user_id=model.user_id,
        session_token_hash=model.session_token_hash,
        expires_at=model.expires_at,
        last_seen_at=model.last_seen_at,
        ip_address=model.ip_address,
        user_agent=model.user_agent,
        revoked_at=model.revoked_at,
        created_at=model.created_at,
    )


class SqlAlchemySessionRepository:
    """SQLAlchemy-backed implementation of the SessionRepository protocol."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, user_session: UserSession) -> None:
        self._session.add(
            UserSessionModel(
                id=user_session.id,
                user_id=user_session.user_id,
                session_token_hash=user_session.session_token_hash,
                expires_at=user_session.expires_at,
                last_seen_at=user_session.last_seen_at,
                ip_address=user_session.ip_address,
                user_agent=user_session.user_agent,
                revoked_at=user_session.revoked_at,
                created_at=user_session.created_at,
            )
        )

    def get_by_token_hash(self, token_hash: str) -> UserSession | None:
        model = self._session.execute(
            select(UserSessionModel).where(UserSessionModel.session_token_hash == token_hash)
        ).scalar_one_or_none()
        return _to_entity(model) if model else None

    def update(self, user_session: UserSession) -> None:
        model = self._session.get(UserSessionModel, user_session.id)
        if model is None:
            raise NotFoundError(
                f"Session {user_session.id} does not exist.", code="SESSION_NOT_FOUND"
            )
        model.last_seen_at = user_session.last_seen_at
        model.revoked_at = user_session.revoked_at
