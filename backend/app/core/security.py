import base64
import hashlib
import hmac
import json
import secrets
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

from app.core.exceptions import DomainError

_SHARE_CODE_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz"
_RECOVERY_CODE_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"


def _derive_fernet_key(secret_key: str) -> bytes:
    digest = hashlib.sha256(secret_key.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest)


class FieldEncryptor:
    """Symmetric Fernet encryptor for private location, budget, and note columns."""

    def __init__(self, secret_key: str) -> None:
        if not secret_key:
            raise ValueError("secret_key must not be empty")
        self._fernet = Fernet(_derive_fernet_key(secret_key))

    def encrypt_str(self, plaintext: str) -> str:
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("ascii")

    def decrypt_str(self, ciphertext: str) -> str:
        try:
            return self._fernet.decrypt(ciphertext.encode("ascii")).decode("utf-8")
        except (InvalidToken, ValueError) as err:
            raise DomainError(
                code="decryption_failed",
                message="敏感数据解密失败",
                status_code=500,
            ) from err

    def encrypt_json(self, payload: dict[str, Any]) -> str:
        serialized = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        return self.encrypt_str(serialized)

    def decrypt_json(self, ciphertext: str) -> dict[str, Any]:
        plaintext = self.decrypt_str(ciphertext)
        try:
            data = json.loads(plaintext)
        except json.JSONDecodeError as err:
            raise DomainError(
                code="decryption_failed",
                message="敏感数据格式损坏",
                status_code=500,
            ) from err
        if not isinstance(data, dict):
            raise DomainError(
                code="decryption_failed",
                message="敏感数据结构异常",
                status_code=500,
            )
        return data


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def generate_secret_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def generate_share_code(length: int = 8) -> str:
    return "".join(secrets.choice(_SHARE_CODE_ALPHABET) for _ in range(length))


def generate_recovery_code() -> str:
    groups = ["".join(secrets.choice(_RECOVERY_CODE_ALPHABET) for _ in range(4)) for _ in range(3)]
    return "-".join(groups)


def constant_time_equals(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))
