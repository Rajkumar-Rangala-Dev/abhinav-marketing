"""Authentication: registration, login, refresh-token rotation, password reset."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import AuthenticationError, ConflictError, NotFoundError, ValidationError
from app.core.logging import get_logger
from app.core.security import (
    create_access_token,
    generate_opaque_token,
    hash_password,
    hash_token,
    needs_rehash,
    password_reset_expiry,
    refresh_token_expiry,
    validate_password_strength,
    verify_password,
)
from app.models import Cart, PasswordResetToken, RefreshToken, User, UserRole

logger = get_logger(__name__)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def normalise_email(email: str) -> str:
    return email.strip().lower()


# --- Registration ----------------------------------------------------------


def register_user(
    db: Session,
    *,
    email: str,
    password: str,
    name: str,
    phone: str | None = None,
    role: UserRole = UserRole.CUSTOMER,
) -> User:
    """Create a customer account and its cart.

    Raises ConflictError when the email is taken. The uniqueness check is done
    twice on purpose: once for a friendly message, and again via the database
    constraint to close the race between two simultaneous registrations.
    """
    email = normalise_email(email)
    validate_password_strength(password)

    if db.scalar(select(User.id).where(User.email == email)) is not None:
        raise ConflictError(
            "An account with this email already exists. Try signing in instead.",
            code="email_taken",
        )

    user = User(
        email=email,
        password_hash=hash_password(password),
        name=name,
        phone=phone,
        role=role,
        is_active=True,
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise ConflictError(
            "An account with this email already exists. Try signing in instead.",
            code="email_taken",
        )

    db.add(Cart(user_id=user.id))
    db.flush()

    logger.info("user_registered", extra={"user_id": user.id, "role": str(role)})
    return user


# --- Login -----------------------------------------------------------------


def authenticate_user(db: Session, *, email: str, password: str) -> User:
    """Verify credentials and return the user.

    The same error is returned for an unknown email and a wrong password, so the
    endpoint cannot be used to discover which addresses have accounts.
    """
    email = normalise_email(email)
    user = db.scalar(select(User).where(User.email == email))

    invalid = AuthenticationError(
        "Incorrect email or password.", code="invalid_credentials"
    )

    if user is None:
        # Hash anyway so a missing account is not measurably faster to reject.
        hash_password(password)
        raise invalid

    if not verify_password(password, user.password_hash):
        raise invalid

    if not user.is_active:
        raise AuthenticationError(
            "This account has been deactivated. Please contact the store.",
            code="account_disabled",
        )

    # Opportunistically upgrade hashes created with older parameters.
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)

    user.last_login_at = _now()
    db.flush()
    return user


# --- Tokens ----------------------------------------------------------------


def issue_refresh_token(
    db: Session,
    user: User,
    *,
    user_agent: str | None = None,
    ip_address: str | None = None,
    replaces: RefreshToken | None = None,
) -> str:
    """Create a refresh token row and return the raw token (stored hashed)."""
    raw = generate_opaque_token()
    record = RefreshToken(
        user_id=user.id,
        token_hash=hash_token(raw),
        expires_at=refresh_token_expiry(),
        user_agent=(user_agent or "")[:255] or None,
        ip_address=(ip_address or "")[:64] or None,
    )
    db.add(record)
    db.flush()

    if replaces is not None:
        replaces.revoked_at = _now()
        replaces.replaced_by_id = record.id
        db.flush()

    return raw


def create_token_pair(
    db: Session,
    user: User,
    *,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> tuple[str, str, datetime]:
    """Return (access_token, refresh_token, access_token_expiry)."""
    access_token, expires_at = create_access_token(
        user_id=user.id, role=str(user.role), email=user.email
    )
    refresh = issue_refresh_token(db, user, user_agent=user_agent, ip_address=ip_address)
    return access_token, refresh, expires_at


def rotate_refresh_token(
    db: Session,
    raw_token: str,
    *,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> tuple[User, str, str, datetime]:
    """Exchange a refresh token for a new pair, invalidating the old token.

    Reuse of an already-rotated token is treated as theft: every token in that
    user's chain is revoked, forcing a fresh sign-in on all devices.
    """
    record = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw_token)))

    if record is None:
        raise AuthenticationError("Invalid session. Please sign in again.", code="invalid_refresh")

    if record.revoked_at is not None:
        logger.warning(
            "refresh_token_reuse_detected",
            extra={"user_id": record.user_id, "token_id": record.id},
        )
        revoke_all_user_tokens(db, record.user_id)
        raise AuthenticationError(
            "This session is no longer valid. Please sign in again.",
            code="refresh_token_reused",
        )

    expires_at = record.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= _now():
        raise AuthenticationError(
            "Your session has expired. Please sign in again.", code="refresh_expired"
        )

    user = db.get(User, record.user_id)
    if user is None or not user.is_active:
        raise AuthenticationError("This account is no longer active.", code="account_disabled")

    access_token, access_expiry = create_access_token(
        user_id=user.id, role=str(user.role), email=user.email
    )
    new_refresh = issue_refresh_token(
        db, user, user_agent=user_agent, ip_address=ip_address, replaces=record
    )
    return user, access_token, new_refresh, access_expiry


def revoke_refresh_token(db: Session, raw_token: str) -> bool:
    """Revoke a single refresh token. Returns False when it was already gone."""
    record = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw_token)))
    if record is None or record.revoked_at is not None:
        return False
    record.revoked_at = _now()
    db.flush()
    return True


def revoke_all_user_tokens(db: Session, user_id: int) -> int:
    """Revoke every active refresh token for a user. Returns how many."""
    active = db.scalars(
        select(RefreshToken).where(
            RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None)
        )
    ).all()
    now = _now()
    for record in active:
        record.revoked_at = now
    db.flush()
    return len(active)


# --- Profile and passwords -------------------------------------------------


def update_profile(
    db: Session, user: User, *, name: str | None = None, phone: str | None = None
) -> User:
    if name is not None:
        user.name = name
    if phone is not None:
        user.phone = phone or None
    db.flush()
    return user


def change_password(db: Session, user: User, *, current_password: str, new_password: str) -> None:
    """Change a password, then revoke every other session."""
    if not verify_password(current_password, user.password_hash):
        raise ValidationError(
            "Your current password is incorrect.",
            code="incorrect_password",
            details={"field": "current_password"},
        )
    validate_password_strength(new_password)
    if verify_password(new_password, user.password_hash):
        raise ValidationError(
            "Your new password must be different from the current one.",
            details={"field": "new_password"},
        )

    user.password_hash = hash_password(new_password)
    db.flush()
    revoke_all_user_tokens(db, user.id)


def create_password_reset_token(db: Session, email: str) -> tuple[User, str] | None:
    """Issue a reset token, or return None when no active account matches.

    Callers must not reveal which case happened.
    """
    user = db.scalar(select(User).where(User.email == normalise_email(email)))
    if user is None or not user.is_active:
        return None

    # Invalidate any outstanding tokens so only the newest link works.
    outstanding = db.scalars(
        select(PasswordResetToken).where(
            PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None)
        )
    ).all()
    now = _now()
    for token in outstanding:
        token.used_at = now

    raw = generate_opaque_token(32)
    db.add(
        PasswordResetToken(
            user_id=user.id, token_hash=hash_token(raw), expires_at=password_reset_expiry()
        )
    )
    db.flush()
    logger.info("password_reset_requested", extra={"user_id": user.id})
    return user, raw


def reset_password(db: Session, *, raw_token: str, new_password: str) -> User:
    """Consume a reset token and set a new password. Tokens are single use."""
    record = db.scalar(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == hash_token(raw_token))
    )
    if record is None:
        raise ValidationError(
            "This password reset link is not valid. Please request a new one.",
            code="invalid_reset_token",
        )
    if record.used_at is not None:
        raise ValidationError(
            "This password reset link has already been used. Please request a new one.",
            code="reset_token_used",
        )

    expires_at = record.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= _now():
        raise ValidationError(
            "This password reset link has expired. Please request a new one.",
            code="reset_token_expired",
        )

    user = db.get(User, record.user_id)
    if user is None:
        raise NotFoundError("Account not found.")

    validate_password_strength(new_password)
    user.password_hash = hash_password(new_password)
    record.used_at = _now()
    db.flush()

    # A reset usually means the account was locked out or compromised.
    revoke_all_user_tokens(db, user.id)
    logger.info("password_reset_completed", extra={"user_id": user.id})
    return user


def access_token_ttl_seconds() -> int:
    return settings.access_token_expire_minutes * 60
