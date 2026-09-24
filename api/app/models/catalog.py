"""Catalog: categories, products and their purchasable variants."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, TimestampMixin
from app.models.enums import Unit

if TYPE_CHECKING:
    from app.models.cart import CartItem
    from app.models.order import OrderItem


class Category(Base, TimestampMixin):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text)
    image_url: Mapped[str | None] = mapped_column(String(500))
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)

    products: Mapped[list[Product]] = relationship(back_populates="category")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Category {self.slug}>"


class Product(Base, TimestampMixin):
    """A sellable item. Prices and stock live on its variants."""

    __tablename__ = "products"
    __table_args__ = (Index("ix_products_active_sort", "is_active", "sort_order"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    category_id: Mapped[int] = mapped_column(
        ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    slug: Mapped[str] = mapped_column(String(180), unique=True, nullable=False, index=True)
    short_description: Mapped[str | None] = mapped_column(String(300))
    description: Mapped[str | None] = mapped_column(Text)
    image_url: Mapped[str | None] = mapped_column(String(500))
    brand: Mapped[str | None] = mapped_column(String(120))
    origin: Mapped[str | None] = mapped_column(String(120))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    is_featured: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    category: Mapped[Category] = relationship(back_populates="products")
    variants: Mapped[list[ProductVariant]] = relationship(
        back_populates="product",
        cascade="all, delete-orphan",
        order_by="ProductVariant.sort_order",
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Product {self.slug}>"


class ProductVariant(Base, TimestampMixin):
    """A specific pack size of a product: what the customer actually buys.

    Money is in paise (integer). `mrp_paise` is optional and only used to show a
    struck-through price, so it must be >= price when present.
    """

    __tablename__ = "product_variants"
    __table_args__ = (
        CheckConstraint("price_paise > 0", name="price_positive"),
        CheckConstraint("stock_qty >= 0", name="stock_non_negative"),
        CheckConstraint("unit_value > 0", name="unit_value_positive"),
        CheckConstraint(
            "mrp_paise IS NULL OR mrp_paise >= price_paise", name="mrp_gte_price"
        ),
        Index("ix_product_variants_product_active", "product_id", "is_active"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    label: Mapped[str] = mapped_column(String(60), nullable=False)  # "500 ml", "200 g"
    sku: Mapped[str] = mapped_column(String(60), unique=True, nullable=False, index=True)
    unit: Mapped[Unit] = mapped_column(
        Enum(Unit, native_enum=False, length=20, values_callable=lambda e: [m.value for m in e]),
        nullable=False,
    )
    unit_value: Mapped[float] = mapped_column(Numeric(10, 3), nullable=False)
    price_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    mrp_paise: Mapped[int | None] = mapped_column(Integer)
    stock_qty: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    low_stock_threshold: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    max_order_qty: Mapped[int] = mapped_column(Integer, default=20, nullable=False)
    image_url: Mapped[str | None] = mapped_column(String(500))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    product: Mapped[Product] = relationship(back_populates="variants")
    cart_items: Mapped[list[CartItem]] = relationship(
        back_populates="variant", cascade="all, delete-orphan"
    )
    order_items: Mapped[list[OrderItem]] = relationship(back_populates="variant")

    @property
    def in_stock(self) -> bool:
        return self.stock_qty > 0

    @property
    def is_low_stock(self) -> bool:
        return 0 < self.stock_qty <= self.low_stock_threshold

    @property
    def discount_percent(self) -> int:
        if not self.mrp_paise or self.mrp_paise <= self.price_paise:
            return 0
        return round((self.mrp_paise - self.price_paise) / self.mrp_paise * 100)

    def __repr__(self) -> str:  # pragma: no cover
        return f"<ProductVariant {self.sku} {self.label}>"
