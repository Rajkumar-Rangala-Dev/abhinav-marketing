"""Order placement, listing and tracking payloads."""

from __future__ import annotations

import re
from datetime import date, datetime, time

from pydantic import Field, computed_field, field_validator

from app.models.enums import OrderStatus, PaymentMethod, PaymentStatus, Unit
from app.schemas.common import AppModel

SLOT_VALUE_PATTERN = re.compile(r"^(\d{4}-\d{2}-\d{2}):([a-z0-9_-]{1,30})$")


class PlaceOrderRequest(AppModel):
    """Everything needed to turn the current cart into an order."""

    address_id: int = Field(gt=0)
    delivery_slot: str = Field(
        description='Slot value from /cart/delivery-options, e.g. "2026-09-15:morning"'
    )
    payment_method: PaymentMethod
    customer_note: str | None = Field(default=None, max_length=500)

    @field_validator("delivery_slot")
    @classmethod
    def _check_slot(cls, value: str) -> str:
        if not SLOT_VALUE_PATTERN.match(value.strip()):
            raise ValueError('Delivery slot must look like "2026-09-15:morning".')
        return value.strip()

    @property
    def delivery_date(self) -> date:
        match = SLOT_VALUE_PATTERN.match(self.delivery_slot)
        assert match is not None  # guaranteed by the validator
        return date.fromisoformat(match.group(1))

    @property
    def slot_key(self) -> str:
        match = SLOT_VALUE_PATTERN.match(self.delivery_slot)
        assert match is not None
        return match.group(2)


class CancelOrderRequest(AppModel):
    reason: str | None = Field(default=None, max_length=500)


class OrderItemPublic(AppModel):
    id: int
    variant_id: int | None = None
    product_name: str
    variant_label: str
    sku: str
    unit: Unit
    unit_value: float
    image_url: str | None = None
    unit_price_paise: int
    mrp_paise: int | None = None
    qty: int
    line_total_paise: int


class OrderStatusEventPublic(AppModel):
    status: OrderStatus = Field(validation_alias="to_status")
    label: str
    note: str | None = None
    created_at: datetime


class PaymentPublic(AppModel):
    method: PaymentMethod
    status: PaymentStatus
    amount_paise: int
    razorpay_payment_id: str | None = None
    payment_method_detail: str | None = None
    paid_at: datetime | None = None
    refunded_paise: int = 0
    refund_status: str | None = None
    refunded_at: datetime | None = None
    error_description: str | None = None


class OrderSummary(AppModel):
    """Row in the customer's order history."""

    id: int
    order_number: str
    status: OrderStatus
    status_label: str
    payment_method: PaymentMethod
    payment_status: PaymentStatus
    total_paise: int
    item_count: int
    delivery_date: date
    delivery_slot_label: str
    created_at: datetime
    can_customer_cancel: bool

    #: A short line for the list, e.g. "Button Mushrooms 200 g and 2 more".
    summary_line: str


class OrderDetail(AppModel):
    id: int
    order_number: str
    status: OrderStatus
    status_label: str
    payment_method: PaymentMethod
    payment_status: PaymentStatus

    subtotal_paise: int
    delivery_fee_paise: int
    discount_paise: int
    total_paise: int
    refunded_paise: int

    delivery_date: date
    delivery_slot_key: str
    delivery_slot_label: str
    delivery_slot_start: time | None = None
    delivery_slot_end: time | None = None

    contact_name: str
    contact_phone: str
    address_line1: str
    address_line2: str | None = None
    address_landmark: str | None = None
    address_area: str | None = None
    address_city: str
    address_state: str
    address_pincode: str
    distance_km: float | None = None
    latitude: float | None = None
    longitude: float | None = None

    customer_note: str | None = None
    cancellation_reason: str | None = None

    placed_at: datetime | None = None
    accepted_at: datetime | None = None
    packed_at: datetime | None = None
    out_for_delivery_at: datetime | None = None
    delivered_at: datetime | None = None
    created_at: datetime

    items: list[OrderItemPublic]
    timeline: list[OrderStatusEventPublic]
    payment: PaymentPublic | None = None

    can_customer_cancel: bool
    is_active: bool

    @computed_field  # type: ignore[prop-decorator]
    @property
    def item_count(self) -> int:
        return sum(item.qty for item in self.items)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def address_one_line(self) -> str:
        parts = [
            self.address_line1,
            self.address_line2,
            self.address_landmark,
            self.address_area,
            self.address_city,
            self.address_pincode,
        ]
        return ", ".join(part for part in parts if part)


class PlaceOrderResponse(AppModel):
    """Order plus, for prepaid orders, what Razorpay Checkout needs."""

    order: OrderDetail
    requires_payment: bool
    payment: RazorpayCheckoutParams | None = None
    message: str


class RazorpayCheckoutParams(AppModel):
    """Handed straight to Razorpay Checkout in the browser or the Android SDK."""

    razorpay_order_id: str
    razorpay_key_id: str
    amount_paise: int
    currency: str = "INR"
    name: str
    description: str
    prefill_name: str
    prefill_email: str
    prefill_contact: str
    notes: dict[str, str] = Field(default_factory=dict)


# Resolve the forward reference used in PlaceOrderResponse.
PlaceOrderResponse.model_rebuild()
