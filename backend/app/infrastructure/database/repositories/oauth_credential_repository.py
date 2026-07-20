from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.entities import OAuthCredential
from app.domain.errors import NotFoundError
from app.infrastructure.database.models.oauth_credential import OAuthCredentialModel


def _to_entity(model: OAuthCredentialModel) -> OAuthCredential:
    return OAuthCredential(
        id=model.id,
        user_id=model.user_id,
        provider=model.provider,
        encrypted_access_token=model.encrypted_access_token,
        encrypted_refresh_token=model.encrypted_refresh_token,
        token_expires_at=model.token_expires_at,
        scopes=list(model.scopes),
        token_type=model.token_type,
        is_valid=model.is_valid,
        revoked_at=model.revoked_at,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


class SqlAlchemyOAuthCredentialRepository:
    """SQLAlchemy-backed implementation of the OAuthCredentialRepository protocol."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_user_and_provider(self, user_id: str, provider: str) -> OAuthCredential | None:
        model = self._session.execute(
            select(OAuthCredentialModel).where(
                OAuthCredentialModel.user_id == user_id,
                OAuthCredentialModel.provider == provider,
            )
        ).scalar_one_or_none()
        return _to_entity(model) if model else None

    def create(self, credential: OAuthCredential) -> None:
        self._session.add(
            OAuthCredentialModel(
                id=credential.id,
                user_id=credential.user_id,
                provider=credential.provider,
                encrypted_access_token=credential.encrypted_access_token,
                encrypted_refresh_token=credential.encrypted_refresh_token,
                token_expires_at=credential.token_expires_at,
                scopes=credential.scopes,
                token_type=credential.token_type,
                is_valid=credential.is_valid,
                revoked_at=credential.revoked_at,
                created_at=credential.created_at,
                updated_at=credential.updated_at,
            )
        )

    def update(self, credential: OAuthCredential) -> None:
        model = self._session.get(OAuthCredentialModel, credential.id)
        if model is None:
            raise NotFoundError(
                f"OAuth credential {credential.id} does not exist.",
                code="OAUTH_CREDENTIAL_NOT_FOUND",
            )
        model.encrypted_access_token = credential.encrypted_access_token
        model.encrypted_refresh_token = credential.encrypted_refresh_token
        model.token_expires_at = credential.token_expires_at
        model.scopes = credential.scopes
        model.token_type = credential.token_type
        model.is_valid = credential.is_valid
        model.revoked_at = credential.revoked_at
        model.updated_at = credential.updated_at
