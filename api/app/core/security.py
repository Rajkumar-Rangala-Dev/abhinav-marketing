"""Password hashing, JWT access tokens and opaque refresh/reset tokens."""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from jose import JWTError, jwt

from app.core.config import settings
from app.core.errors import AuthenticationError, ValidationError

# Argon2id with sensible interactive-login parameters.
_hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=4, hash_len=32, salt_len=16)

TokenType = Literal["access", "refresh"]

MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 128


# --- Passwords -------------------------------------------------------------


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    """True when the hash was made with weaker parameters than we now use."""
    try:
        return _hasher.check_needs_rehash(password_hash)
    except InvalidHashError:
        return True


def validate_password_strength(password: str) -> None:
    """Reject passwords that are trivially weak.

    Deliberately modest: length plus a mix of letters and digits. Long
    passphrases pass without needing symbols.
    """
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValidationError(
            f"Password must be at least {MIN_PASSWORD_LENGTH} characters long.",
            details={"field": "password"},
        )
    if len(password) > MAX_PASSWORD_LENGTH:
        raise ValidationError(
            f"Password must be at most {MAX_PASSWORD_LENGTH} characters long.",
            details={"field": "password"},
        )
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise ValidationError(
            "Password must contain at least one letter and one number.",
            details={"field": "password"},
        )
    if password.lower() in {"password1", "12345678", "abhinav1", "qwerty12"}:
        raise ValidationError(
            "That password is too common. Please choose something harder to guess.",
            details={"field": "password"},
        )


# --- JWT access tokens -----------------------------------------------------


def _now() -> datetime:
    return datetime.now(timezone.utc)


def create_access_token(
    *,
    user_id: int,
    role: str,
    email: str,
    expires_delta: timedelta | None = None,
) -> tuple[str, datetime]:
    """Return (token, expiry). `sub` is the user id as a string, per JWT spec."""
    expires_at = _now() + (
        expires_delta or timedelta(minutes=settings.access_token_expire_minutes)
    )
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "role": role,
        "email": email,
        "type": "access",
        "iat": int(_now().timestamp()),
        "exp": int(expires_at.timestamp()),
        "jti": secrets.token_urlsafe(8),
    }
    token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return token, expires_at


def decode_access_token(token: str) -> dict[str, Any]:
    try:
        payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
    except JWTError:
        raise AuthenticationError("Your session is invalid or has expired. Please sign in again.")

    if payload.get("type") != "access":
        raise AuthenticationError("Wrong token type for this endpoint.")
    if not payload.get("sub"):
        raise AuthenticationError("Malformed token.")
    return payload


# --- Opaque tokens (refresh, password reset) -------------------------------


def generate_opaque_token(nbytes: int = 40) -> str:
    """A high-entropy token handed to the client. Only its hash is stored."""
    return secrets.token_urlsafe(nbytes)


def hash_token(token: str) -> str:
    """SHA-256 of the token. Fast (these are already high-entropy) and constant
    length, so it fits a fixed-width indexed column."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def tokens_match(token: str, token_hash: str) -> bool:
    return hmac.compare_digest(hash_token(token), token_hash)


def refresh_token_expiry() -> datetime:
    return _now() + timedelta(days=settings.refresh_token_expire_days)


def password_reset_expiry() -> datetime:
    return _now() + timedelta(minutes=settings.password_reset_token_expire_minutes)


# --- Webhook signatures ----------------------------------------------------


def verify_hmac_sha256(payload: bytes, signature: str, secret: str) -> bool:
    """Constant-time HMAC-SHA256 comparison, used for Razorpay webhooks."""
    if not signature or not secret:
        return False
    expected = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)
