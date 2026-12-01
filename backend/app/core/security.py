"""Security utilities — JWT, password hashing, encryption, Aadhaar masking, CSRF."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from cryptography.fernet import Fernet, InvalidToken
from jose import JWTError, jwt
from passlib.context import CryptContext

from app.core.config import get_settings

# ── Password hashing ──────────────────────────────────────────────────

_pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(plain: str) -> str:
    """Return bcrypt hash of *plain*."""
    return _pwd_context.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    """Check *plain* against *hashed*."""
    return _pwd_context.verify(plain, hashed)


# ── JWT ────────────────────────────────────────────────────────────────


def create_access_token(
    subject: str | UUID,
    extra_claims: dict[str, Any] | None = None,
    expires_delta: timedelta | None = None,
) -> str:
    """Create a signed JWT access token."""
    settings = get_settings()
    now = datetime.now(UTC)
    expire = now + (expires_delta or timedelta(minutes=settings.jwt_access_token_expire_minutes))
    payload: dict[str, Any] = {
        "sub": str(subject),
        "iat": now,
        "exp": expire,
        "type": "access",
    }
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def create_refresh_token(
    subject: str | UUID,
    expires_delta: timedelta | None = None,
) -> str:
    """Create a signed JWT refresh token."""
    settings = get_settings()
    now = datetime.now(UTC)
    expire = now + (expires_delta or timedelta(minutes=settings.jwt_refresh_token_expire_minutes))
    payload: dict[str, Any] = {
        "sub": str(subject),
        "iat": now,
        "exp": expire,
        "type": "refresh",
        "jti": secrets.token_hex(16),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_token(token: str) -> dict[str, Any]:
    """Decode and validate a JWT token. Raises ``JWTError`` on failure."""
    settings = get_settings()
    return jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])


def verify_token_type(token: str, expected_type: str) -> dict[str, Any]:
    """Decode token and assert its ``type`` claim matches *expected_type*."""
    payload = decode_token(token)
    if payload.get("type") != expected_type:
        raise JWTError(f"Expected token type '{expected_type}', got '{payload.get('type')}'")
    return payload


# ── Fernet symmetric encryption ───────────────────────────────────────


def _get_fernet() -> Fernet:
    return Fernet(get_settings().fernet_key.encode())


def encrypt_value(plaintext: str) -> str:
    """Encrypt *plaintext* and return base64 ciphertext string."""
    return _get_fernet().encrypt(plaintext.encode()).decode()


def decrypt_value(ciphertext: str) -> str:
    """Decrypt *ciphertext* and return plaintext string.

    Raises ``cryptography.fernet.InvalidToken`` on failure.
    """
    try:
        return _get_fernet().decrypt(ciphertext.encode()).decode()
    except InvalidToken:
        raise ValueError("Decryption failed — invalid or corrupted ciphertext") from None


# ── Aadhaar masking & hashing ─────────────────────────────────────────


def mask_aadhaar(aadhaar: str) -> str:
    """Return masked Aadhaar keeping only the last 4 digits.

    Example: ``'1234 5678 9012'`` → ``'XXXX XXXX 9012'``
    """
    digits = "".join(ch for ch in aadhaar if ch.isdigit())
    if len(digits) != 12:
        raise ValueError("Aadhaar number must contain exactly 12 digits")
    return f"XXXX XXXX {digits[-4:]}"


def hash_aadhaar(aadhaar: str) -> str:
    """Return salted HMAC-SHA256 hex digest of the raw 12-digit Aadhaar."""
    digits = "".join(ch for ch in aadhaar if ch.isdigit())
    if len(digits) != 12:
        raise ValueError("Aadhaar number must contain exactly 12 digits")
    salt = get_settings().aadhaar_hmac_salt.encode()
    return hmac.new(salt, digits.encode(), hashlib.sha256).hexdigest()


# ── CSRF ───────────────────────────────────────────────────────────────


def generate_csrf_token() -> str:
    """Generate a cryptographically secure CSRF token."""
    return secrets.token_urlsafe(32)


def verify_csrf_token(token: str, expected: str) -> bool:
    """Constant-time comparison of CSRF tokens."""
    return hmac.compare_digest(token, expected)
