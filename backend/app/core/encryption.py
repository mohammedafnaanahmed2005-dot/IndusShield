"""Symmetric encryption for biometric templates (face embeddings)."""
from __future__ import annotations

import base64
import hashlib
import json
from typing import List

from cryptography.fernet import Fernet

from app.core.config import settings


def _get_fernet() -> Fernet:
    """Return a Fernet instance derived from BIOMETRIC_ENCRYPTION_KEY or SECRET_KEY."""
    if settings.BIOMETRIC_ENCRYPTION_KEY:
        key = settings.BIOMETRIC_ENCRYPTION_KEY.encode("utf-8")
        try:
            return Fernet(key)
        except Exception:
            pass
    # Deterministic fallback derived from SECRET_KEY for local dev convenience
    digest = hashlib.sha256(settings.SECRET_KEY.encode("utf-8")).digest()
    derived = base64.urlsafe_b64encode(digest)
    return Fernet(derived)


def encrypt_embedding(embedding: List[float]) -> str:
    """Encrypt a float vector embedding to a base64 token string."""
    payload = json.dumps([round(float(x), 6) for x in embedding]).encode("utf-8")
    return _get_fernet().encrypt(payload).decode("utf-8")


def decrypt_embedding(encrypted_token: str) -> List[float]:
    """Decrypt a stored embedding back to a float list."""
    raw = _get_fernet().decrypt(encrypted_token.encode("utf-8"))
    return [float(x) for x in json.loads(raw.decode("utf-8"))]
