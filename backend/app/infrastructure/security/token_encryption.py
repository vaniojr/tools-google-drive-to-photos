from cryptography.fernet import Fernet, InvalidToken

from app.domain.errors import InfrastructureError


class TokenEncryptionService:
    """Symmetric encryption for OAuth tokens before persistence.

    Uses Fernet (DEC-040): authenticated encryption with the nonce and
    integrity tag handled automatically, so callers only deal with plain
    strings in and out. The key never touches the database
    (09-google-api.md SS18) — it is supplied once at process startup from
    TOKEN_ENCRYPTION_KEY.
    """

    def __init__(self, encryption_key: str) -> None:
        try:
            self._fernet = Fernet(encryption_key.encode("utf-8"))
        except (ValueError, TypeError) as exc:
            raise InfrastructureError(
                "TOKEN_ENCRYPTION_KEY is not a valid Fernet key.",
                code="INVALID_ENCRYPTION_KEY",
            ) from exc

    def encrypt(self, plaintext: str) -> str:
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("utf-8")

    def decrypt(self, ciphertext: str) -> str:
        try:
            return self._fernet.decrypt(ciphertext.encode("utf-8")).decode("utf-8")
        except InvalidToken as exc:
            raise InfrastructureError(
                "Stored token could not be decrypted.",
                code="TOKEN_DECRYPTION_FAILED",
            ) from exc
