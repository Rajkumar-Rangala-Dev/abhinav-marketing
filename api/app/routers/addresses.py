"""Delivery address book and the 20 km serviceability check."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status

from app.core.deps import CurrentUser, DbSession, GeocoderDep
from app.core.rate_limit import WRITE_RATE_LIMIT
from app.schemas.address import (
    AddressCreate,
    AddressPublic,
    AddressUpdate,
    ServiceabilityRequest,
    ServiceabilityResponse,
)
from app.schemas.common import MessageResponse
from app.services import address_service
from app.services.serviceability import ServiceabilityResult, address_to_text, check_address

router = APIRouter(prefix="/addresses", tags=["addresses"])


def _to_response(result: ServiceabilityResult) -> ServiceabilityResponse:
    return ServiceabilityResponse(
        is_serviceable=result.is_serviceable,
        reason_code=result.reason_code,
        message=result.message,
        distance_km=result.distance_km,
        delivery_fee_paise=result.delivery_fee_paise,
        radius_km=result.radius_km,
        latitude=result.geocoded.latitude if result.geocoded else None,
        longitude=result.geocoded.longitude if result.geocoded else None,
        resolved_address=result.geocoded.formatted_address if result.geocoded else None,
        precision=result.geocoded.precision if result.geocoded else None,
    )


@router.post(
    "/check-serviceability",
    response_model=ServiceabilityResponse,
    summary="Check whether we deliver to an address",
    description=(
        "Geocodes the address and measures the straight-line distance from the "
        "store. Nothing is saved, so the checkout form can call this while the "
        "customer is still typing. Also returns the delivery fee that distance "
        "would attract."
    ),
    dependencies=[Depends(WRITE_RATE_LIMIT)],
)
def check_serviceability(
    payload: ServiceabilityRequest, db: DbSession, geocoder: GeocoderDep
) -> ServiceabilityResponse:
    result = check_address(
        db,
        address_text=address_to_text(
            line1=payload.line1,
            line2=payload.line2,
            landmark=payload.landmark,
            area=payload.area,
            city=payload.city,
            state=payload.state,
            pincode=payload.pincode,
        ),
        pincode=payload.pincode,
        geocoder=geocoder,
    )
    return _to_response(result)


@router.get("", response_model=list[AddressPublic], summary="List saved addresses")
def list_addresses(db: DbSession, user: CurrentUser) -> list[AddressPublic]:
    addresses = address_service.list_addresses(db, user)
    return [AddressPublic.model_validate(address) for address in addresses]


@router.post(
    "",
    response_model=AddressPublic,
    status_code=status.HTTP_201_CREATED,
    summary="Save a new address",
    description=(
        "The address is saved even when it falls outside the delivery area; the "
        "verdict is returned on the address so the UI can flag it, and checkout "
        "refuses to use it."
    ),
    dependencies=[Depends(WRITE_RATE_LIMIT)],
)
def create_address(
    payload: AddressCreate, db: DbSession, user: CurrentUser, geocoder: GeocoderDep
) -> AddressPublic:
    address, _result = address_service.create_address(db, user, payload, geocoder=geocoder)
    db.commit()
    return AddressPublic.model_validate(address)


@router.get("/{address_id}", response_model=AddressPublic, summary="One saved address")
def get_address(address_id: int, db: DbSession, user: CurrentUser) -> AddressPublic:
    return AddressPublic.model_validate(address_service.get_address(db, user, address_id))


@router.patch(
    "/{address_id}",
    response_model=AddressPublic,
    summary="Update an address",
    description="Changing any location field triggers a fresh serviceability check.",
    dependencies=[Depends(WRITE_RATE_LIMIT)],
)
def update_address(
    address_id: int,
    payload: AddressUpdate,
    db: DbSession,
    user: CurrentUser,
    geocoder: GeocoderDep,
) -> AddressPublic:
    address, _result = address_service.update_address(
        db, user, address_id, payload, geocoder=geocoder
    )
    db.commit()
    return AddressPublic.model_validate(address)


@router.post(
    "/{address_id}/default",
    response_model=AddressPublic,
    summary="Make this the default address",
)
def set_default(address_id: int, db: DbSession, user: CurrentUser) -> AddressPublic:
    address = address_service.set_default_address(db, user, address_id)
    db.commit()
    return AddressPublic.model_validate(address)


@router.post(
    "/{address_id}/recheck",
    response_model=ServiceabilityResponse,
    summary="Re-run the serviceability check for a saved address",
)
def recheck(
    address_id: int, db: DbSession, user: CurrentUser, geocoder: GeocoderDep
) -> ServiceabilityResponse:
    _address, result = address_service.recheck_address(db, user, address_id, geocoder=geocoder)
    db.commit()
    return _to_response(result)


@router.delete("/{address_id}", response_model=MessageResponse, summary="Remove an address")
def delete_address(address_id: int, db: DbSession, user: CurrentUser) -> MessageResponse:
    address_service.delete_address(db, user, address_id)
    db.commit()
    return MessageResponse(message="Address removed.")
