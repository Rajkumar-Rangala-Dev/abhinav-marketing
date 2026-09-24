"""Public catalog responses: categories, products and purchasable variants."""

from __future__ import annotations

from datetime import datetime
from enum import Enum

from pydantic import Field, computed_field

from app.models.enums import Unit
from app.schemas.common import AppModel


class StockStatus(str, Enum):
    IN_STOCK = "in_stock"
    LOW_STOCK = "low_stock"
    OUT_OF_STOCK = "out_of_stock"


class ProductSort(str, Enum):
    RELEVANCE = "relevance"
    PRICE_LOW_TO_HIGH = "price_asc"
    PRICE_HIGH_TO_LOW = "price_desc"
    NAME = "name"
    NEWEST = "newest"


class CategoryPublic(AppModel):
    id: int
    name: str
    slug: str
    description: str | None = None
    image_url: str | None = None
    sort_order: int
    product_count: int = Field(default=0, description="Active products in this category")


class VariantPublic(AppModel):
    """A pack size the customer can add to their cart.

    Exact stock is not exposed. `available_qty` is what the quantity stepper
    should cap at: whatever is left, limited by the per-order maximum.
    """

    id: int
    label: str
    sku: str
    unit: Unit
    unit_value: float
    price_paise: int
    mrp_paise: int | None = None
    image_url: str | None = None
    stock_status: StockStatus
    available_qty: int
    max_order_qty: int

    @computed_field  # type: ignore[prop-decorator]
    @property
    def discount_percent(self) -> int:
        if not self.mrp_paise or self.mrp_paise <= self.price_paise:
            return 0
        return round((self.mrp_paise - self.price_paise) / self.mrp_paise * 100)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def is_available(self) -> bool:
        return self.available_qty > 0


class CategoryRef(AppModel):
    id: int
    name: str
    slug: str


class ProductSummary(AppModel):
    """Card-sized product data for grids and search results."""

    id: int
    name: str
    slug: str
    short_description: str | None = None
    image_url: str | None = None
    is_featured: bool
    category: CategoryRef

    min_price_paise: int
    max_price_paise: int
    #: MRP of the cheapest variant, for a struck-through price on the card.
    min_price_mrp_paise: int | None = None
    variant_count: int
    stock_status: StockStatus

    @computed_field  # type: ignore[prop-decorator]
    @property
    def has_price_range(self) -> bool:
        return self.max_price_paise > self.min_price_paise

    @computed_field  # type: ignore[prop-decorator]
    @property
    def discount_percent(self) -> int:
        if not self.min_price_mrp_paise or self.min_price_mrp_paise <= self.min_price_paise:
            return 0
        return round(
            (self.min_price_mrp_paise - self.min_price_paise) / self.min_price_mrp_paise * 100
        )


class ProductDetail(ProductSummary):
    """Everything on the product page, including every purchasable variant."""

    description: str | None = None
    brand: str | None = None
    origin: str | None = None
    variants: list[VariantPublic]
    created_at: datetime


class ProductFilters(AppModel):
    """Echo of the filters applied, so the UI can render active-filter chips."""

    q: str | None = None
    category: str | None = None
    featured: bool | None = None
    in_stock_only: bool = False
    min_price_paise: int | None = None
    max_price_paise: int | None = None
    sort: ProductSort = ProductSort.RELEVANCE


class ProductListResponse(AppModel):
    items: list[ProductSummary]
    meta: dict
    filters: ProductFilters
