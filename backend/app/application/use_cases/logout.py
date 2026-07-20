from app.domain.clock import Clock
from app.domain.repositories import SessionRepository
from app.infrastructure.security.tokens import hash_token


class LogoutUseCase:
    """Revokes the current session. OAuth credentials are intentionally
    kept (06-fluxos.md SS29 Logout Workflow: "Destroy session, Keep OAuth")."""

    def __init__(self, session_repository: SessionRepository, clock: Clock) -> None:
        self._sessions = session_repository
        self._clock = clock

    def execute(self, raw_session_token: str) -> None:
        session = self._sessions.get_by_token_hash(hash_token(raw_session_token))
        if session is None:
            return  # Logout is idempotent: an unknown token is already "logged out".
        session.revoke(self._clock.now())
        self._sessions.update(session)
