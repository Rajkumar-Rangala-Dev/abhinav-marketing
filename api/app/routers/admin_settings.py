"""Store settings: the business rules the shop owner changes day to day."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.core.deps import AdminUser, ClientIp, DbSession
from app.core.rate_limit import WRITE_RATE_LIMIT
from app.models import StoreSettings
from app.schemas.admin import SettingsAdmin, SettingsUpdate
from app.schemas.common import MessageResponse
from app.services import audit_service
from app.services.settings_service import get_store_settings

router = APIRouter(prefix="/admin", tags=["admin/settings"])

AUDIT_FIELDS = [
    "store_name", "store_phone", "store_email", "store_address", "store_whatsapp",
    "store_latitude", "store_longitude", "service_radius_km", "min_order_paise",
    "free_delivery_threshold_paise", "delivery_fee_tiers", "delivery_slots",
    "order_cutoff_time", "same_day_delivery", "max_delivery_days_ahead",
    "cod_enabled", "online_payment_enabled", "cod_max_order_paise",
    "is_store_open", "closed_message", "announcement",
]


def _to_public(store: StoreSettings) -> SettingsAdmin:
    return SettingsAdmin.model_validate(store)


@router.get(
    "/settings",
    response_model=SettingsAdmin,
    summary="Current store settings",
)
def read_settings(db: DbSession, admin: AdminUser) -> SettingsAdmin:
    return _to_public(get_store_settings(db))


@router.patch(
    "/settings",
    response_model=SettingsAdmin,
    summary="Update store settings",
    description=(
        "Everything here takes effect on the next request: fee tiers, the minimum "
        "order, the delivery radius, slots, the cutoff time and the open/closed "
        "switch. Fee tiers must be listed nearest first."
    ),
    dependencies=[Depends(WRITE_RATE_LIMIT)],
)
def update_settings(
    payload: SettingsUpdate, db: DbSession, admin: AdminUser, ip: ClientIp
) -> SettingsAdmin:
    store = get_store_settings(db)
    before = audit_service.snapshot(store, AUDIT_FIELDS)

    changes = payload.model_dump(exclude_unset=True)

    # Tiers and slots arrive as models; store them as plain JSON.
    if payload.delivery_fee_tiers is not None:
        changes["delivery_fee_tiers"] = [
            tier.model_dump(exclude_none=True) for tier in payload.delivery_fee_tiers
        ]
    if payload.delivery_slots is not None:
        changes["delivery_slots"] = [slot.model_dump() for slot in payload.delivery_slots]

    for field, value in changes.items():
        setattr(store, field, value)
    db.flush()

    after = audit_service.snapshot(store, AUDIT_FIELDS)
    audit_service.record(
        db,
        admin,
        action="settings.update",
        entity_type="settings",
        entity_id=store.id,
        summary=f"Updated {len(audit_service.diff(before, after))} setting(s)",
        before=before,
        after=after,
        ip_address=ip,
    )
    db.commit()
    return _to_public(store)


@router.post(
    "/settings/open",
    response_model=MessageResponse,
    summary="Start accepting orders",
)
def open_store(db: DbSession, admin: AdminUser, ip: ClientIp) -> MessageResponse:
    store = get_store_settings(db)
    store.is_store_open = True
    audit_service.record(
        db,
        admin,
        action="settings.open_store",
        entity_type="settings",
        entity_id=store.id,
        summary="Opened the store",
        ip_address=ip,
    )
    db.commit()
    return MessageResponse(message="The shop is now accepting orders.")


@router.post(
    "/settings/close",
    response_model=MessageResponse,
    summary="Stop accepting orders",
    description="Checkout is blocked with your closed message until you reopen.",
)
def close_store(db: DbSession, admin: AdminUser, ip: ClientIp) -> MessageResponse:
    store = get_store_settings(db)
    store.is_store_open = False
    audit_service.record(
        db,
        admin,
        action="settings.close_store",
        entity_type="settings",
        entity_id=store.id,
        summary="Closed the store",
        ip_address=ip,
    )
    db.commit()
    return MessageResponse(
        message="The shop is closed. Customers cannot check out until you reopen.",
        detail=store.closed_message,
    )
