import pytest
from cryptography.fernet import Fernet

from app.domain.errors import InfrastructureError
from app.infrastructure.security.token_encryption import TokenEncryptionService

pytestmark = pytest.mark.unit


def test_encrypt_then_decrypt_returns_the_original_plaintext() -> None:
    service = TokenEncryptionService(Fernet.generate_key().decode())

    ciphertext = service.encrypt("a-real-google-refresh-token")

    assert service.decrypt(ciphertext) == "a-real-google-refresh-token"


def test_ciphertext_does_not_contain_the_plaintext() -> None:
    service = TokenEncryptionService(Fernet.generate_key().decode())

    ciphertext = service.encrypt("super-secret-value")

    assert "super-secret-value" not in ciphertext


def test_rejects_an_invalid_encryption_key() -> None:
    with pytest.raises(InfrastructureError) as exc_info:
        TokenEncryptionService("not-a-valid-fernet-key")

    assert exc_info.value.code == "INVALID_ENCRYPTION_KEY"


def test_decrypt_rejects_tampered_ciphertext() -> None:
    service = TokenEncryptionService(Fernet.generate_key().decode())
    ciphertext = service.encrypt("original-value")
    tampered = ciphertext[:-4] + "abcd"

    with pytest.raises(InfrastructureError) as exc_info:
        service.decrypt(tampered)

    assert exc_info.value.code == "TOKEN_DECRYPTION_FAILED"


def test_decrypt_fails_with_a_different_key() -> None:
    service_a = TokenEncryptionService(Fernet.generate_key().decode())
    service_b = TokenEncryptionService(Fernet.generate_key().decode())
    ciphertext = service_a.encrypt("original-value")

    with pytest.raises(InfrastructureError):
        service_b.decrypt(ciphertext)
