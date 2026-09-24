"""Customer address book: create, update, geocode and pick a default."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError, ValidationError
from app.core.logging import get_logger
from app.models import Address, User
from app.schemas.address import AddressCreate, AddressUpdate
from app.services.geocoding import Geocoder
from app.services.serviceability import (
    ServiceabilityResult,
    address_to_text,
    apply_to_address,
    check_address,
)

logger = get_logger(__name__)

MAX_ADDRESSES_PER_USER = 10


def list_addresses(db: Session, user: User) -> list[Address]:
    """The user's saved addresses, default first, then newest."""
    return list(
        db.scalars(
            select(Address)
            .where(Address.user_id == user.id, Address.is_deleted.is_(False))
            .order_by(Address.is_default.desc(), Address.created_at.desc())
        ).all()
    )


def get_address(db: Session, user: User, address_id: int) -> Address:
    """One address, scoped to its owner so ids cannot be probed."""
    address = db.scalar(
        select(Address).where(
            Address.id == address_id,
            Address.user_id == user.id,
            Address.is_deleted.is_(False),
        )
    )
    if address is None:
        raise NotFoundError("We could not find that address.", code="address_not_found")
    return address


def _clear_other_defaults(db: Session, user_id: int, keep_id: int | None = None) -> None:
    others = db.scalars(
        select(Address).where(
            Address.user_id == user_id,
            Address.is_default.is_(True),
            Address.is_deleted.is_(False),
        )
    ).all()
    for address in others:
        if address.id != keep_id:
            address.is_default = False


def create_address(
    db: Session,
    user: User,
    payload: AddressCreate,
    *,
    geocoder: Geocoder | None = None,
) -> tuple[Address, ServiceabilityResult]:
    """Save an address and resolve its distance from the store.

    An unserviceable address is still saved: the customer may be adding it for
    later, and checkout is where it is blocked. The verdict is stored on the row
    so the address list can show it.
    """
    existing = db.scalar(
        select(Address).where(Address.user_id == user.id, Address.is_deleted.is_(False))
    )
    count = len(list_addresses(db, user))
    if count >= MAX_ADDRESSES_PER_USER:
        raise ValidationError(
            f"You can save up to {MAX_ADDRESSES_PER_USER} addresses. "
            "Please remove one before adding another.",
            code="address_limit_reached",
        )

    address = Address(
        user_id=user.id,
        label=payload.label or "Home",
        contact_name=payload.contact_name,
        contact_phone=payload.contact_phone,
        line1=payload.line1,
        line2=payload.line2,
        landmark=payload.landmark,
        area=payload.area,
        city=payload.city,
        state=payload.state,
        pincode=payload.pincode,
        # The first address a customer saves becomes their default.
        is_default=payload.is_default or existing is None,
    )
    db.add(address)
    db.flush()

    if address.is_default:
        _clear_other_defaults(db, user.id, keep_id=address.id)

    result = _geocode_and_apply(db, address, geocoder=geocoder)
    db.flush()

    logger.info(
        "address_created",
        extra={
            "user_id": user.id,
            "address_id": address.id,
            "serviceable": address.is_serviceable,
            "distance_km": address.distance_km,
        },
    )
    return address, result


def update_address(
    db: Session,
    user: User,
    address_id: int,
    payload: AddressUpdate,
    *,
    geocoder: Geocoder | None = None,
) -> tuple[Address, ServiceabilityResult | None]:
    """Update an address, re-geocoding only when the location actually changed."""
    address = get_address(db, user, address_id)

    location_fields = {"line1", "line2", "landmark", "area", "city", "state", "pincode"}
    changes = payload.model_dump(exclude_unset=True, exclude={"is_default"})
    location_changed = any(
        field in changes and changes[field] != getattr(address, field)
        for field in location_fields
    )

    for field, value in changes.items():
        if value is not None or field in {"line2", "landmark", "area"}:
            setattr(address, field, value)

    if payload.is_default is True:
        address.is_default = True
        _clear_other_defaults(db, user.id, keep_id=address.id)
    elif payload.is_default is False:
        address.is_default = False

    result: ServiceabilityResult | None = None
    if location_changed:
        # A moved address must be re-judged, and any earlier admin override no
        # longer applies to a different location.
        address.admin_override = False
        result = _geocode_and_apply(db, address, geocoder=geocoder)

    db.flush()
    return address, result


def delete_address(db: Session, user: User, address_id: int) -> None:
    """Soft delete, so past orders keep pointing at something sensible."""
    address = get_address(db, user, address_id)
    address.is_deleted = True
    address.is_default = False
    db.flush()

    # Promote another address so the customer always has a default.
    remaining = list_addresses(db, user)
    if remaining and not any(item.is_default for item in remaining):
        remaining[0].is_default = True
        db.flush()


def set_default_address(db: Session, user: User, address_id: int) -> Address:
    address = get_address(db, user, address_id)
    address.is_default = True
    _clear_other_defaults(db, user.id, keep_id=address.id)
    db.flush()
    return address


def get_default_address(db: Session, user: User) -> Address | None:
    addresses = list_addresses(db, user)
    return addresses[0] if addresses else None


def recheck_address(
    db: Session, user: User, address_id: int, *, geocoder: Geocoder | None = None
) -> tuple[Address, ServiceabilityResult]:
    """Re-run the serviceability check, e.g. after the radius was changed."""
    address = get_address(db, user, address_id)
    result = _geocode_and_apply(db, address, geocoder=geocoder)
    db.flush()
    return address, result


def _geocode_and_apply(
    db: Session, address: Address, *, geocoder: Geocoder | None
) -> ServiceabilityResult:
    result = check_address(
        db,
        address_text=address_to_text(
            line1=address.line1,
            line2=address.line2,
            landmark=address.landmark,
            area=address.area,
            city=address.city,
            state=address.state,
            pincode=address.pincode,
        ),
        pincode=address.pincode,
        geocoder=geocoder,
    )
    apply_to_address(address, result)
    return result
