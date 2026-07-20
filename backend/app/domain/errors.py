class ApplicationError(Exception):
    """Base class for every error the application raises intentionally.

    Subclasses represent the categories from 10-coding-standards.md SS21.
    Raising ApplicationError (or a subclass) instead of a bare Exception lets
    the API layer map failures to a stable code, message and HTTP status
    without leaking internals (CLAUDE.md Error Handling rules).
    """

    code: str = "UNKNOWN_ERROR"
    http_status: int = 500

    def __init__(self, message: str, code: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code


class ValidationError(ApplicationError):
    code = "VALIDATION_ERROR"
    http_status = 422


class AuthenticationError(ApplicationError):
    code = "AUTHENTICATION_ERROR"
    http_status = 401


class AuthorizationError(ApplicationError):
    code = "AUTHORIZATION_ERROR"
    http_status = 403


class NotFoundError(ApplicationError):
    code = "NOT_FOUND"
    http_status = 404


class ConflictError(ApplicationError):
    code = "CONFLICT"
    http_status = 409


class RateLimitError(ApplicationError):
    code = "RATE_LIMITED"
    http_status = 429


class TemporaryProviderError(ApplicationError):
    code = "TEMPORARY_PROVIDER_ERROR"
    http_status = 503


class PermanentProviderError(ApplicationError):
    code = "PERMANENT_PROVIDER_ERROR"
    http_status = 502


class InfrastructureError(ApplicationError):
    code = "INFRASTRUCTURE_ERROR"
    http_status = 500


class DomainError(ApplicationError):
    code = "DOMAIN_ERROR"
    http_status = 400
