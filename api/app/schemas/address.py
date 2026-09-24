"""Delivery address requests and responses."""

from __future__ import annotations

import re
from datetime import datetime

from pydantic import Field, field_validator

from app.schemas.auth import normalise_phone
from app.schemas.common import AppModel

PINCODE_PATTERN = re.compile(r"^\d{6}$")


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = " ".join(value.split())
    return cleaned or None


class AddressBase(AppModel):
    label: str = Field(default="Home", max_length=40, description="Home, Work, Mother's place")
    contact_name: str = Field(min_length=2, max_length=120)
    contact_phone: str = Field(description="10-digit Indian mobile number")
    line1: str = Field(min_length=4, max_length=255, description="Flat, house number, building")
    line2: str | None = Field(default=None, max_length=255, description="Street, colony")
    landmark: str | None = Field(default=None, max_length=160)
    area: str | None = Field(default=None, max_length=120)
    city: str = Field(default="Visakhapatnam", max_length=80)
    state: str = Field(default="Andhra Pradesh", max_length=80)
    pincode: str = Field(description="6-digit pincode")

    @field_validator("pincode")
    @classmethod
    def _check_pincode(cls, value: str) -> str:
        cleaned = value.strip().replace(" ", "")
        if not PINCODE_PATTERN.match(cleaned):
            raise ValueError("Enter a valid 6-digit pincode.")
        return cleaned

    @field_validator("contact_phone")
    @classmethod
    def _check_phone(cls, value: str) -> str:
        normalised = normalise_phone(value)
        if normalised is None:
            raise ValueError("Enter a valid 10-digit Indian mobile number.")
        return normalised

    @field_validator("contact_name", "line1")
    @classmethod
    def _require_text(cls, value: str) -> str:
        cleaned = _clean(value)
        if not cleaned:
            raise ValueError("This field is required.")
        return cleaned

    @field_validator("label", "line2", "landmark", "area", "city", "state")
    @classmethod
    def _tidy_optional(cls, value: str | None) -> str | None:
        return _clean(value)


class AddressCreate(AddressBase):
    is_default: bool = Field(
        default=False, description="Use this address by default at checkout"
    )


class AddressUpdate(AppModel):
    """Every field optional; only what is sent gets changed."""

    label: str | None = Field(default=None, max_length=40)
    contact_name: str | None = Field(default=None, min_length=2, max_length=120)
    contact_phone: str | None = None
    line1: str | None = Field(default=None, min_length=4, max_length=255)
    line2: str | None = Field(default=None, max_length=255)
    landmark: str | None = Field(default=None, max_length=160)
    area: str | None = Field(default=None, max_length=120)
    city: str | None = Field(default=None, max_length=80)
    state: str | None = Field(default=None, max_length=80)
    pincode: str | None = None
    is_default: bool | None = None

    @field_validator("pincode")
    @classmethod
    def _check_pincode(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().replace(" ", "")
        if not PINCODE_PATTERN.match(cleaned):
            raise ValueError("Enter a valid 6-digit pincode.")
        return cleaned

    @field_validator("contact_phone")
    @classmethod
    def _check_phone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalised = normalise_phone(value)
        if normalised is None:
            raise ValueError("Enter a valid 10-digit Indian mobile number.")
        return normalised


class AddressPublic(AppModel):
    id: int
    label: str
    contact_name: str
    contact_phone: str
    line1: str
    line2: str | None = None
    landmark: str | None = None
    area: str | None = None
    city: str
    state: str
    pincode: str

    is_default: bool
    is_serviceable: bool
    distance_km: float | None = None
    serviceability_note: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    geocode_precision: str | None = None
    created_at: datetime

    @property
    def one_line(self) -> str:  # pragma: no cover - convenience for templates
        parts = [self.line1, self.line2, self.landmark, self.area, self.city, self.pincode]
        return ", ".join(part for part in parts if part)


class ServiceabilityRequest(AppModel):
    """Check an address before saving it, so the form can warn immediately."""

    line1: str = Field(min_length=3, max_length=255)
    line2: str | None = Field(default=None, max_length=255)
    landmark: str | None = Field(default=None, max_length=160)
    area: str | None = Field(default=None, max_length=120)
    city: str = Field(default="Visakhapatnam", max_length=80)
    state: str = Field(default="Andhra Pradesh", max_length=80)
    pincode: str

    @field_validator("pincode")
    @classmethod
    def _check_pincode(cls, value: str) -> str:
        cleaned = value.strip().replace(" ", "")
        if not PINCODE_PATTERN.match(cleaned):
            raise ValueError("Enter a valid 6-digit pincode.")
        return cleaned


class ServiceabilityResponse(AppModel):
    is_serviceable: bool
    reason_code: str = Field(
        description="serviceable | outside_delivery_area | address_not_found"
    )
    message: str
    distance_km: float | None = None
    delivery_fee_paise: int | None = None
    radius_km: float | None = None
    latitude: float | None = None
    longitude: float | None = None
    resolved_address: str | None = None
    precision: str | None = None
