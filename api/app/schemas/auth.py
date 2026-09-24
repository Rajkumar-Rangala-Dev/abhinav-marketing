"""Request and response models for registration, login and tokens."""

from __future__ import annotations

import re
from datetime import datetime

from pydantic import EmailStr, Field, field_validator

from app.models.enums import UserRole
from app.schemas.common import AppModel

#: Indian mobile numbers, optionally with a +91 / 0 prefix. Stored as +91XXXXXXXXXX.
PHONE_PATTERN = re.compile(r"^(?:\+?91[\-\s]?|0)?([6-9]\d{9})$")


def normalise_phone(value: str | None) -> str | None:
    """Return a phone number as +91XXXXXXXXXX, or raise for anything invalid."""
    if value is None or value.strip() == "":
        return None
    cleaned = re.sub(r"[\s\-()]", "", value.strip())
    match = PHONE_PATTERN.match(cleaned)
    if not match:
        raise ValueError("Enter a valid 10-digit Indian mobile number.")
    return f"+91{match.group(1)}"


class UserPublic(AppModel):
    """The current user, as returned to clients. Never includes the hash."""

    id: int
    email: EmailStr
    name: str
    phone: str | None = None
    role: UserRole
    is_active: bool
    created_at: datetime
    last_login_at: datetime | None = None


class RegisterRequest(AppModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    name: str = Field(min_length=2, max_length=120)
    phone: str | None = Field(default=None, description="10-digit Indian mobile number")

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if len(cleaned) < 2:
            raise ValueError("Please enter your full name.")
        return cleaned

    @field_validator("phone")
    @classmethod
    def _clean_phone(cls, value: str | None) -> str | None:
        return normalise_phone(value)


class LoginRequest(AppModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class TokenPair(AppModel):
    """OAuth2-style token response.

    Web clients can ignore `refresh_token` and rely on the httpOnly cookie set
    alongside it; the Android app stores both in secure storage.
    """

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int = Field(description="Access token lifetime in seconds")
    expires_at: datetime
    user: UserPublic


class RefreshRequest(AppModel):
    """Body is optional: the refresh token may arrive as a cookie instead."""

    refresh_token: str | None = None


class AccessTokenResponse(AppModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    expires_at: datetime


class UpdateProfileRequest(AppModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    phone: str | None = None

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(value.split())
        if len(cleaned) < 2:
            raise ValueError("Please enter your full name.")
        return cleaned

    @field_validator("phone")
    @classmethod
    def _clean_phone(cls, value: str | None) -> str | None:
        return normalise_phone(value)


class ChangePasswordRequest(AppModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class ForgotPasswordRequest(AppModel):
    email: EmailStr


class ResetPasswordRequest(AppModel):
    token: str = Field(min_length=10, max_length=200)
    new_password: str = Field(min_length=8, max_length=128)
