import base64
import hashlib
import re
from typing import Any

from cryptography.fernet import Fernet

from config import get_settings


def _get_fernet() -> Fernet:
    settings = get_settings()
    key = settings.fernet_key
    if not key:
        derived = hashlib.sha256(settings.secret_key.encode()).digest()
        key = base64.urlsafe_b64encode(derived)
    return Fernet(key if isinstance(key, bytes) else key.encode())


def encrypt_password(password: str) -> str:
    return _get_fernet().encrypt(password.encode()).decode()


def decrypt_password(encrypted: str) -> str:
    return _get_fernet().decrypt(encrypted.encode()).decode()


def sanitize_for_llm(text: str, max_length: int = 50000) -> str:
    """Remove control chars and limit length for LLM prompts."""
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text or "")
    return cleaned[:max_length]


def sanitize_json_for_llm(data: Any, max_length: int = 50000) -> str:
    import json

    return sanitize_for_llm(json.dumps(data, default=str), max_length)
