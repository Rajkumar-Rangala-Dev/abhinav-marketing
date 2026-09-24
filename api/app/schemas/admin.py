"""Admin console request and response models."""

from __future__ import annotations

from datetime import date, datetime, time
from typing import Any

from pydantic import Field, field_validator, model_validator

from app.models.enums import OrderStatus, PaymentMethod, PaymentStatus, Unit
from app.schemas.common import AppModel

# --- Categories ------------------------------------------------------------


class CategoryWrite(AppModel):
    name: str = Field(min_length=2, max_length=80)
    slug: str | None = Field(default=None, max_length=100, description="Generated when omitted")
    description: str | None = None
    image_url: str | None = Field(default=None, max_length=500)
    sort_order: int = Field(default=0, ge=0, le=9999)
    is_active: bool = True


class CategoryUpdate(AppModel):
    name: str | None = Field(default=None, min_length=2, max_length=80)
    slug: str | None = Field(default=None, max_length=100)
    description: str | None = None
    image_url: str | None = Field(default=None, max_length=500)
    sort_order: int | None = Field(default=None, ge=0, le=9999)
    is_active: bool | None = None


class CategoryAdmin(AppModel):
    id: int
    name: str
    slug: str
    description: str | None = None
    image_url: str | None = None
    sort_order: int
    is_active: bool
    product_count: int = 0
    created_at: datetime


# --- Variants --------------------------------------------------------------


class VariantWrite(AppModel):
    """A pack size. Prices are in paise, matching the rest of the API."""

    label: str = Field(min_length=1, max_length=60, description='e.g. "500 g"')
    sku: str | None = Field(default=None, max_length=60, description="Generated when omitted")
    unit: Unit
    unit_value: float = Field(gt=0, le=100000)
    price_paise: int = Field(gt=0, le=100_000_000)
    mrp_paise: int | None = Field(default=None, ge=0, le=100_000_000)
    stock_qty: int = Field(default=0, ge=0, le=1_000_000)
    low_stock_threshold: int = Field(default=5, ge=0, le=10000)
    max_order_qty: int = Field(default=20, ge=1, le=1000)
    image_url: str | None = Field(default=None, max_length=500)
    is_active: bool = True
    sort_order: int = Field(default=0, ge=0, le=9999)

    @model_validator(mode="after")
    def _mrp_at_least_price(self) -> VariantWrite:
        if self.mrp_paise is not None and self.mrp_paise < self.price_paise:
            raise ValueError("MRP cannot be lower than the selling price.")
        return self


class VariantUpdate(AppModel):
    id: int | None = Field(default=None, description="Omit to create a new variant")
    label: str | None = Field(default=None, min_length=1, max_length=60)
    sku: str | None = Field(default=None, max_length=60)
    unit: Unit | None = None
    unit_value: float | None = Field(default=None, gt=0, le=100000)
    price_paise: int | None = Field(default=None, gt=0, le=100_000_000)
    mrp_paise: int | None = Field(default=None, ge=0, le=100_000_000)
    stock_qty: int | None = Field(default=None, ge=0, le=1_000_000)
    low_stock_threshold: int | None = Field(default=None, ge=0, le=10000)
    max_order_qty: int | None = Field(default=None, ge=1, le=1000)
    image_url: str | None = Field(default=None, max_length=500)
    is_active: bool | None = None
    sort_order: int | None = Field(default=None, ge=0, le=9999)


class VariantAdmin(AppModel):
    id: int
    label: str
    sku: str
    unit: Unit
    unit_value: float
    price_paise: int
    mrp_paise: int | None = None
    stock_qty: int
    low_stock_threshold: int
    max_order_qty: int
    image_url: str | None = None
    is_active: bool
    sort_order: int
    is_low_stock: bool
    discount_percent: int


# --- Products --------------------------------------------------------------


class ProductWrite(AppModel):
    name: str = Field(min_length=2, max_length=160)
    category_id: int = Field(gt=0)
    slug: str | None = Field(default=None, max_length=180)
    short_description: str | None = Field(default=None, max_length=300)
    description: str | None = None
    image_url: str | None = Field(default=None, max_length=500)
    brand: str | None = Field(default=None, max_length=120)
    origin: str | None = Field(default=None, max_length=120)
    is_active: bool = True
    is_featured: bool = False
    sort_order: int = Field(default=0, ge=0, le=99999)
    variants: list[VariantWrite] = Field(min_length=1, max_length=20)

    @field_validator("variants")
    @classmethod
    def _labels_unique(cls, value: list[VariantWrite]) -> list[VariantWrite]:
        labels = [variant.label.strip().lower() for variant in value]
        if len(set(labels)) != len(labels):
            raise ValueError("Each pack size must have a different label.")
        return value


class ProductUpdate(AppModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    category_id: int | None = Field(default=None, gt=0)
    slug: str | None = Field(default=None, max_length=180)
    short_description: str | None = Field(default=None, max_length=300)
    description: str | None = None
    image_url: str | None = Field(default=None, max_length=500)
    brand: str | None = Field(default=None, max_length=120)
    origin: str | None = Field(default=None, max_length=120)
    is_active: bool | None = None
    is_featured: bool | None = None
    sort_order: int | None = Field(default=None, ge=0, le=99999)
    variants: list[VariantUpdate] | None = Field(default=None, max_length=20)


class ProductAdmin(AppModel):
    id: int
    name: str
    slug: str
    category_id: int
    category_name: str
    short_description: str | None = None
    description: str | None = None
    image_url: str | None = None
    brand: str | None = None
    origin: str | None = None
    is_active: bool
    is_featured: bool
    sort_order: int
    created_at: datetime
    updated_at: datetime
    variants: list[VariantAdmin]

    total_stock: int
    min_price_paise: int
    max_price_paise: int
    has_low_stock: bool


class StockAdjustment(AppModel):
    variant_id: int = Field(gt=0)
    #: Positive to add stock, negative to remove. Use `set_to` for an absolute value.
    delta: int | None = None
    set_to: int | None = Field(default=None, ge=0, le=1_000_000)
    note: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def _one_of(self) -> StockAdjustment:
        if (self.delta is None) == (self.set_to is None):
            raise ValueError("Provide either delta or set_to, not both.")
        return self


class BulkStockRequest(AppModel):
    adjustments: list[StockAdjustment] = Field(min_length=1, max_length=100)


class BulkPriceChange(AppModel):
    variant_id: int = Field(gt=0)
    price_paise: int = Field(gt=0, le=100_000_000)
    mrp_paise: int | None = Field(default=None, ge=0, le=100_000_000)


class BulkPriceRequest(AppModel):
    changes: list[BulkPriceChange] = Field(min_length=1, max_length=100)


class LowStockItem(AppModel):
    variant_id: int
    product_id: int
    product_name: str
    variant_label: str
    sku: str
    stock_qty: int
    low_stock_threshold: int
    is_active: bool


# --- Image upload ----------------------------------------------------------


class UploadSignatureRequest(AppModel):
    folder: str = Field(default="products", pattern=r"^[a-z0-9_\-/]{1,60}$")


class UploadSignatureResponse(AppModel):
    """Everything the browser needs to upload straight to Cloudinary."""

    cloud_name: str
    api_key: str
    timestamp: int
    signature: str
    folder: str
    upload_url: str
    allowed_formats: list[str]
    max_bytes: int


# --- Orders ----------------------------------------------------------------


class AdminOrderSummary(AppModel):
    id: int
    order_number: str
    status: OrderStatus
    status_label: str
    payment_method: PaymentMethod
    payment_status: PaymentStatus
    total_paise: int
    item_count: int
    customer_name: str
    customer_phone: str | None = None
    customer_email: str
    delivery_date: date
    delivery_slot_label: str
    address_area: str | None = None
    address_pincode: str
    distance_km: float | None = None
    created_at: datetime
    summary_line: str
    needs_attention: bool


class AdminOrderCounts(AppModel):
    """Badge counts for the order queue tabs."""

    placed: int
    accepted: int
    packed: int
    out_for_delivery: int
    pending_payment: int
    delivered_today: int
    total_active: int


class AcceptOrderRequest(AppModel):
    note: str | None = Field(default=None, max_length=500)


class RejectOrderRequest(AppModel):
    reason: str = Field(min_length=3, max_length=500, description="Shown to the customer")


class AdvanceStatusRequest(AppModel):
    status: OrderStatus
    note: str | None = Field(default=None, max_length=500)


class RefundRequest(AppModel):
    amount_paise: int | None = Field(
        default=None, gt=0, description="Omit to refund the full amount"
    )
    reason: str | None = Field(default=None, max_length=500)


# --- Settings --------------------------------------------------------------


class FeeTier(AppModel):
    max_km: float = Field(gt=0, le=500)
    fee_paise: int = Field(ge=0, le=1_000_000)
    label: str | None = Field(default=None, max_length=60)


class DeliverySlotConfig(AppModel):
    key: str = Field(min_length=1, max_length=30, pattern=r"^[a-z0-9_-]+$")
    label: str = Field(min_length=3, max_length=60)
    start: str = Field(pattern=r"^\d{2}:\d{2}$")
    end: str = Field(pattern=r"^\d{2}:\d{2}$")

    @model_validator(mode="after")
    def _end_after_start(self) -> DeliverySlotConfig:
        if self.end <= self.start:
            raise ValueError("A slot must end after it starts.")
        return self


class SettingsAdmin(AppModel):
    store_name: str
    store_phone: str
    store_email: str
    store_address: str
    store_whatsapp: str | None = None

    store_latitude: float
    store_longitude: float
    service_radius_km: float

    min_order_paise: int
    free_delivery_threshold_paise: int | None = None
    delivery_fee_tiers: list[dict[str, Any]]

    delivery_slots: list[dict[str, Any]]
    order_cutoff_time: time
    same_day_delivery: bool
    max_delivery_days_ahead: int

    cod_enabled: bool
    online_payment_enabled: bool
    cod_max_order_paise: int | None = None

    is_store_open: bool
    closed_message: str
    announcement: str | None = None
    updated_at: datetime


class SettingsUpdate(AppModel):
    store_name: str | None = Field(default=None, min_length=2, max_length=120)
    store_phone: str | None = Field(default=None, max_length=20)
    store_email: str | None = Field(default=None, max_length=255)
    store_address: str | None = None
    store_whatsapp: str | None = Field(default=None, max_length=20)

    store_latitude: float | None = Field(default=None, ge=-90, le=90)
    store_longitude: float | None = Field(default=None, ge=-180, le=180)
    service_radius_km: float | None = Field(default=None, gt=0, le=200)

    min_order_paise: int | None = Field(default=None, ge=0, le=100_000_000)
    free_delivery_threshold_paise: int | None = Field(default=None, ge=0, le=100_000_000)
    delivery_fee_tiers: list[FeeTier] | None = Field(default=None, min_length=1, max_length=10)

    delivery_slots: list[DeliverySlotConfig] | None = Field(
        default=None, min_length=1, max_length=8
    )
    order_cutoff_time: time | None = None
    same_day_delivery: bool | None = None
    max_delivery_days_ahead: int | None = Field(default=None, ge=1, le=30)

    cod_enabled: bool | None = None
    online_payment_enabled: bool | None = None
    cod_max_order_paise: int | None = Field(default=None, ge=0, le=100_000_000)

    is_store_open: bool | None = None
    closed_message: str | None = Field(default=None, min_length=5, max_length=500)
    announcement: str | None = Field(default=None, max_length=300)

    @field_validator("delivery_fee_tiers")
    @classmethod
    def _tiers_ascending(cls, value: list[FeeTier] | None) -> list[FeeTier] | None:
        if value is None:
            return None
        distances = [tier.max_km for tier in value]
        if len(set(distances)) != len(distances):
            raise ValueError("Two fee tiers cannot cover the same distance.")
        if distances != sorted(distances):
            raise ValueError("Fee tiers must be listed from nearest to furthest.")
        return value

    @field_validator("delivery_slots")
    @classmethod
    def _slot_keys_unique(
        cls, value: list[DeliverySlotConfig] | None
    ) -> list[DeliverySlotConfig] | None:
        if value is None:
            return None
        keys = [slot.key for slot in value]
        if len(set(keys)) != len(keys):
            raise ValueError("Each delivery slot needs its own key.")
        return value


# --- Reports ---------------------------------------------------------------


class SalesReportRow(AppModel):
    day: date
    order_count: int
    revenue_paise: int
    delivery_fee_paise: int
    cod_count: int
    online_count: int


class TopProductRow(AppModel):
    product_name: str
    variant_label: str
    sku: str
    qty_sold: int
    revenue_paise: int


class SalesReport(AppModel):
    start_date: date
    end_date: date
    order_count: int
    delivered_count: int
    cancelled_count: int
    revenue_paise: int
    delivery_fee_paise: int
    refunded_paise: int
    average_order_paise: int
    cod_count: int
    online_count: int
    by_day: list[SalesReportRow]
    top_products: list[TopProductRow]


class DashboardStats(AppModel):
    """Tiles on the admin home screen."""

    orders_today: int
    revenue_today_paise: int
    pending_acceptance: int
    active_orders: int
    delivered_today: int
    low_stock_count: int
    out_of_stock_count: int
    is_store_open: bool
    orders_this_month: int
    revenue_this_month_paise: int
