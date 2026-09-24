"""Public, customer-safe view of the store's configuration.

The storefront's static pages (delivery area, refund policy, contact) must
quote the *same* numbers the pricing engine uses. Those numbers live in
``store_settings`` and the shop owner edits them from the admin console, so the
pages read them from here rather than hard-coding values that would silently
drift the moment a fee tier changes.

Deliberately excluded: the store's own coordinates, the closed-store internals
and anything else a customer has no business seeing.
"""

from __future__ import annotations

from datetime import time

from pydantic import Field

from app.schemas.common import AppModel


class StoreDeliveryFeeTier(AppModel):
    """One distance band and what delivery costs inside it."""

    max_km: float = Field(description="Upper bound of the band, inclusive")
    fee_paise: int = Field(description="Delivery fee in paise for this band")
    label: str | None = Field(default=None, description='Human label, e.g. "Up to 5 km"')


class StoreDeliverySlot(AppModel):
    """A delivery window offered at checkout.

    Named distinctly from ``cart.DeliverySlotPublic`` (a *dated* slot for a
    specific day) so the generated OpenAPI schema keeps both readable instead
    of mangling them into module-qualified names.
    """

    key: str
    label: str
    start: str = Field(description="Slot start as HH:MM, store local time")
    end: str = Field(description="Slot end as HH:MM, store local time")


class StoreInfoPublic(AppModel):
    """Everything the storefront needs to describe how ordering works."""

    store_name: str
    store_phone: str
    store_email: str
    store_address: str
    store_whatsapp: str | None = None

    service_radius_km: float = Field(description="We deliver within this many km")

    min_order_paise: int
    free_delivery_threshold_paise: int | None = Field(
        default=None, description="Order above this and delivery is free. Null disables it."
    )
    delivery_fee_tiers: list[StoreDeliveryFeeTier] = Field(description="Nearest band first")

    delivery_slots: list[StoreDeliverySlot]
    order_cutoff_time: time = Field(description="Order before this for next-day delivery")
    same_day_delivery: bool
    max_delivery_days_ahead: int

    cod_enabled: bool
    online_payment_enabled: bool
    cod_max_order_paise: int | None = None

    is_store_open: bool
    closed_message: str | None = Field(
        default=None, description="Only set while the store is closed"
    )
    announcement: str | None = None
