from app.domain.clock import Clock
from app.domain.entities import User
from app.domain.errors import AuthenticationError
from app.domain.repositories import SessionRepository, UserRepository
from app.infrastructure.security.tokens import hash_token


class ValidateSessionUseCase:
    """Resolves a raw session token into the authenticated user, or raises
    AuthenticationError (06-fluxos.md SS28 Session Expiration Workflow)."""

    def __init__(
        self,
        session_repository: SessionRepository,
        user_repository: UserRepository,
        clock: Clock,
    ) -> None:
        self._sessions = session_repository
        self._users = user_repository
        self._clock = clock

    def execute(self, raw_session_token: str) -> User:
        now = self._clock.now()
        session = self._sessions.get_by_token_hash(hash_token(raw_session_token))

        if session is None:
            raise AuthenticationError("Session not found.", code="AUTH_SESSION_INVALID")
        if not session.is_valid(now):
            raise AuthenticationError(
                "Session has expired or was revoked.", code="AUTH_SESSION_EXPIRED"
            )

        user = self._users.get_by_id(session.user_id)
        if user is None or not user.is_active:
            raise AuthenticationError("User account is not available.", code="AUTH_SESSION_INVALID")

        session.touch(now)
        self._sessions.update(session)

        return user
