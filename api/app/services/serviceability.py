"""Deciding whether we deliver to an address, and how far away it is."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.models import Address, StoreSettings
from app.services.geocoding import Geocoded, Geocoder, get_geocoder, haversine_km
from app.services.settings_service import get_store_settings

logger = get_logger(__name__)


@dataclass(frozen=True)
class ServiceabilityResult:
    """Outcome of a serviceability check.

    `is_serviceable` False with `could_not_verify` True means the address could
    not be located at all, which is different from being known to be too far.
    """

    is_serviceable: bool
    distance_km: float | None
    message: str
    could_not_verify: bool = False
    geocoded: Geocoded | None = None
    delivery_fee_paise: int | None = None
    radius_km: float | None = None

    @property
    def reason_code(self) -> str:
        if self.is_serviceable:
            return "serviceable"
        if self.could_not_verify:
            return "address_not_found"
        return "outside_delivery_area"


def address_to_text(
    *,
    line1: str,
    line2: str | None = None,
    landmark: str | None = None,
    area: str | None = None,
    city: str = "Visakhapatnam",
    state: str = "Andhra Pradesh",
    pincode: str = "",
) -> str:
    """Flatten address fields into the single string a geocoder expects."""
    parts = [line1, line2, landmark, area, city, state, pincode]
    return ", ".join(part.strip() for part in parts if part and part.strip())


def distance_from_store_km(
    store: StoreSettings, latitude: float, longitude: float
) -> float:
    """Straight-line distance from the shop, rounded to 10 metres."""
    return round(
        haversine_km(store.store_latitude, store.store_longitude, latitude, longitude), 2
    )


def evaluate_coordinates(
    store: StoreSettings, *, latitude: float, longitude: float, geocoded: Geocoded | None = None
) -> ServiceabilityResult:
    """Judge a known point against the delivery radius."""
    distance = distance_from_store_km(store, latitude, longitude)
    within = distance <= store.service_radius_km

    if within:
        message = f"Great news, we deliver here. You are {distance:.1f} km from our store."
    else:
        message = (
            f"This address is {distance:.1f} km away, outside our "
            f"{store.service_radius_km:.0f} km delivery area. "
            "Call us and we will see what we can do."
        )

    return ServiceabilityResult(
        is_serviceable=within,
        distance_km=distance,
        message=message,
        geocoded=geocoded,
        delivery_fee_paise=store.fee_for_distance(distance) if within else None,
        radius_km=store.service_radius_km,
    )


def check_address(
    db: Session,
    *,
    address_text: str,
    pincode: str | None = None,
    geocoder: Geocoder | None = None,
) -> ServiceabilityResult:
    """Geocode a written address and judge it against the delivery radius."""
    store = get_store_settings(db)
    resolver = geocoder or get_geocoder()

    result = resolver.geocode(address_text=address_text, pincode=pincode)

    if result is None:
        logger.info("serviceability_address_not_found", extra={"pincode": pincode})
        return ServiceabilityResult(
            is_serviceable=False,
            distance_km=None,
            message=(
                "We could not locate that address. Please check the pincode and "
                "street details, or call us to place your order."
            ),
            could_not_verify=True,
            radius_km=store.service_radius_km,
        )

    return evaluate_coordinates(
        store, latitude=result.latitude, longitude=result.longitude, geocoded=result
    )


def apply_to_address(
    address: Address, result: ServiceabilityResult, *, respect_override: bool = True
) -> None:
    """Copy a serviceability verdict onto an address row.

    An admin override is never silently undone by a later re-check, so a
    borderline address that the shop agreed to serve stays serviceable.
    """
    from datetime import datetime, timezone

    if result.geocoded is not None:
        address.latitude = result.geocoded.latitude
        address.longitude = result.geocoded.longitude
        address.geocode_source = result.geocoded.source
        address.geocode_precision = result.geocoded.precision
        address.geocoded_at = datetime.now(timezone.utc)

    address.distance_km = result.distance_km
    address.serviceability_note = result.message[:255]

    if respect_override and address.admin_override:
        address.is_serviceable = True
    else:
        address.is_serviceable = result.is_serviceable
