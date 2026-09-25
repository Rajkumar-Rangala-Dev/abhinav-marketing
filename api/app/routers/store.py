"""Public store information. No authentication required."""

from __future__ import annotations

from fastapi import APIRouter, Response

from app.core.deps import DbSession
from app.models import StoreSettings
from app.schemas.store import StoreInfoPublic
from app.services.settings_service import get_store_settings

router = APIRouter(tags=["store"])

# Settings change rarely, but a stale delivery fee is worse than an extra
# request, so keep the window short.
CACHE_CONTROL = "public, max-age=30, stale-while-revalidate=120"


def _to_public(store: StoreSettings) -> StoreInfoPublic:
    return StoreInfoPublic(
        store_name=store.store_name,
        store_phone=store.store_phone,
        store_email=store.store_email,
        store_address=store.store_address,
        store_whatsapp=store.store_whatsapp,
        service_radius_km=store.service_radius_km,
        min_order_paise=store.min_order_paise,
        free_delivery_threshold_paise=store.free_delivery_threshold_paise,
        # Nearest band first, so the storefront can render the table as-is.
        delivery_fee_tiers=store.sorted_fee_tiers,
        delivery_slots=store.delivery_slots or [],
        order_cutoff_time=store.order_cutoff_time,
        same_day_delivery=store.same_day_delivery,
        max_delivery_days_ahead=store.max_delivery_days_ahead,
        cod_enabled=store.cod_enabled,
        # The effective value, not the raw setting: this drives what the
        # storefront offers, and it must not advertise a method the gateway
        # cannot process.
        online_payment_enabled=store.can_take_online_payment,
        cod_max_order_paise=store.cod_max_order_paise,
        is_store_open=store.is_store_open,
        # Only meaningful while shut; hide it otherwise so the UI cannot show
        # a stale "we are closed" banner.
        closed_message=None if store.is_store_open else store.closed_message,
        announcement=store.announcement,
    )


@router.get(
    "/store",
    response_model=StoreInfoPublic,
    summary="Delivery rules, slots and contact details",
    description=(
        "The customer-facing half of the store settings: delivery radius, the "
        "distance-based fee tiers, the minimum order, the free-delivery "
        "threshold, delivery slots and the order cutoff. The storefront's "
        "delivery-area and policy pages read these so they always match what "
        "checkout actually charges."
    ),
)
def read_store_info(db: DbSession, response: Response) -> StoreInfoPublic:
    response.headers["Cache-Control"] = CACHE_CONTROL
    return _to_public(get_store_settings(db))
