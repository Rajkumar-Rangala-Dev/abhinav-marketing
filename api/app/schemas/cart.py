"""Cart and price-quote requests and responses."""

from __future__ import annotations

from datetime import date

from pydantic import Field, computed_field

from app.models.enums import PaymentMethod, Unit
from app.schemas.common import AppModel


class CartItemAdd(AppModel):
    variant_id: int = Field(gt=0, description="The pack size being added")
    qty: int = Field(default=1, ge=1, le=99)


class CartItemQty(AppModel):
    qty: int = Field(ge=0, le=99, description="Zero removes the line")


class GuestCartLine(AppModel):
    variant_id: int = Field(gt=0)
    qty: int = Field(ge=1, le=99)


class MergeCartRequest(AppModel):
    """Sent right after signing in, to fold the browser cart into the server one."""

    lines: list[GuestCartLine] = Field(default_factory=list, max_length=50)
    strategy: str = Field(
        default="max",
        description="max keeps the larger quantity per item; sum adds them together",
    )


class CartLinePublic(AppModel):
    variant_id: int
    product_id: int
    product_name: str
    product_slug: str
    variant_label: str
    sku: str
    unit: Unit
    unit_value: float
    image_url: str | None = None

    unit_price_paise: int
    mrp_paise: int | None = None
    qty: int
    requested_qty: int
    line_total_paise: int
    available_qty: int
    #: out_of_stock when it has sold out, reduced when only some are left.
    issue: str | None = None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def savings_paise(self) -> int:
        if not self.mrp_paise or self.mrp_paise <= self.unit_price_paise:
            return 0
        return (self.mrp_paise - self.unit_price_paise) * self.qty


class BlockerPublic(AppModel):
    code: str
    message: str
    variant_id: int | None = None


class QuotePublic(AppModel):
    """Everything the cart and checkout screens need to show a total."""

    lines: list[CartLinePublic]
    item_count: int
    line_count: int

    subtotal_paise: int
    delivery_fee_paise: int
    discount_paise: int
    total_paise: int
    savings_paise: int

    distance_km: float | None = None
    is_serviceable: bool | None = None

    min_order_paise: int
    meets_minimum: bool
    shortfall_paise: int

    free_delivery_threshold_paise: int | None = None
    delivery_fee_waived: bool
    amount_to_free_delivery_paise: int | None = None

    store_open: bool
    cod_available: bool
    online_payment_available: bool
    available_payment_methods: list[PaymentMethod]

    can_checkout: bool
    blockers: list[BlockerPublic]


class QuoteRequest(AppModel):
    """Ask for a full quote against a specific address."""

    address_id: int | None = Field(
        default=None, description="Omit for an indicative subtotal with no delivery fee"
    )


class DeliverySlotPublic(AppModel):
    value: str = Field(description='Send this back at checkout, e.g. "2026-09-15:morning"')
    date: date
    slot_key: str
    label: str
    start: str
    end: str
    is_available: bool
    unavailable_reason: str | None = None


class DeliveryOptionsPublic(AppModel):
    slots: list[DeliverySlotPublic]
    cutoff_time: str
    same_day_delivery: bool
    note: str
