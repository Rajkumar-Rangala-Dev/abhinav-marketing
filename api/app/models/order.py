"""Orders, their line items, status timeline and payment records."""

from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Time,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, TimestampMixin
from app.models.enums import (
    CUSTOMER_CANCELLABLE_STATUSES,
    ORDER_STATUS_LABELS,
    OrderStatus,
    PaymentMethod,
    PaymentStatus,
    Unit,
)

if TYPE_CHECKING:
    from app.models.catalog import ProductVariant
    from app.models.user import User


def _enum(python_enum: type, length: int = 32) -> Enum:
    return Enum(
        python_enum,
        native_enum=False,
        length=length,
        values_callable=lambda e: [m.value for m in e],
    )


class Order(Base, TimestampMixin):
    """A placed order.

    The delivery address is snapshotted onto the order rather than referenced by
    id alone, so editing or deleting a saved address later never rewrites what
    was actually delivered. Same idea for item names and prices.
    """

    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint("subtotal_paise >= 0", name="subtotal_non_negative"),
        CheckConstraint("delivery_fee_paise >= 0", name="delivery_fee_non_negative"),
        CheckConstraint("total_paise >= 0", name="total_non_negative"),
        Index("ix_orders_status_created", "status", "created_at"),
        Index("ix_orders_user_created", "user_id", "created_at"),
        Index("ix_orders_delivery_date_slot", "delivery_date", "delivery_slot_key"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    order_number: Mapped[str] = mapped_column(String(24), unique=True, nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )

    status: Mapped[OrderStatus] = mapped_column(
        _enum(OrderStatus), default=OrderStatus.PLACED, nullable=False, index=True
    )
    payment_method: Mapped[PaymentMethod] = mapped_column(_enum(PaymentMethod, 20), nullable=False)
    payment_status: Mapped[PaymentStatus] = mapped_column(
        _enum(PaymentStatus, 20), default=PaymentStatus.PENDING, nullable=False, index=True
    )

    # ---- Money (paise) -----------------------------------------------------
    subtotal_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    delivery_fee_paise: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    discount_paise: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    refunded_paise: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # ---- Delivery window ---------------------------------------------------
    delivery_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    delivery_slot_key: Mapped[str] = mapped_column(String(30), nullable=False)
    delivery_slot_label: Mapped[str] = mapped_column(String(60), nullable=False)
    delivery_slot_start: Mapped[Any | None] = mapped_column(Time)
    delivery_slot_end: Mapped[Any | None] = mapped_column(Time)

    # ---- Address snapshot --------------------------------------------------
    address_id: Mapped[int | None] = mapped_column(
        ForeignKey("addresses.id", ondelete="SET NULL"), index=True
    )
    contact_name: Mapped[str] = mapped_column(String(120), nullable=False)
    contact_phone: Mapped[str] = mapped_column(String(20), nullable=False)
    address_line1: Mapped[str] = mapped_column(String(255), nullable=False)
    address_line2: Mapped[str | None] = mapped_column(String(255))
    address_landmark: Mapped[str | None] = mapped_column(String(160))
    address_area: Mapped[str | None] = mapped_column(String(120))
    address_city: Mapped[str] = mapped_column(String(80), nullable=False)
    address_state: Mapped[str] = mapped_column(String(80), nullable=False)
    address_pincode: Mapped[str] = mapped_column(String(6), nullable=False)
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    distance_km: Mapped[float | None] = mapped_column(Float)

    # ---- Notes and lifecycle timestamps ------------------------------------
    customer_note: Mapped[str | None] = mapped_column(Text)
    admin_note: Mapped[str | None] = mapped_column(Text)
    cancellation_reason: Mapped[str | None] = mapped_column(String(500))
    placed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    packed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    out_for_delivery_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    stock_released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship(back_populates="orders")
    items: Mapped[list[OrderItem]] = relationship(
        back_populates="order", cascade="all, delete-orphan", lazy="selectin"
    )
    status_events: Mapped[list[OrderStatusEvent]] = relationship(
        back_populates="order",
        cascade="all, delete-orphan",
        order_by="OrderStatusEvent.created_at",
        lazy="selectin",
    )
    payments: Mapped[list[Payment]] = relationship(
        back_populates="order", cascade="all, delete-orphan", lazy="selectin"
    )

    # ---- Derived helpers ---------------------------------------------------
    @property
    def status_label(self) -> str:
        return ORDER_STATUS_LABELS.get(self.status, str(self.status))

    @property
    def is_prepaid(self) -> bool:
        return self.payment_method == PaymentMethod.RAZORPAY

    @property
    def can_customer_cancel(self) -> bool:
        return self.status in CUSTOMER_CANCELLABLE_STATUSES

    @property
    def item_count(self) -> int:
        return sum(item.qty for item in self.items)

    @property
    def refundable_paise(self) -> int:
        if self.payment_status not in {PaymentStatus.PAID, PaymentStatus.REFUND_PENDING}:
            return 0
        return max(self.total_paise - self.refunded_paise, 0)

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
        return ", ".join(p for p in parts if p)

    @property
    def latest_payment(self) -> Payment | None:
        if not self.payments:
            return None
        return sorted(self.payments, key=lambda p: p.id)[-1]

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Order {self.order_number} {self.status}>"


class OrderItem(Base):
    """One line of an order, with product details frozen at purchase time."""

    __tablename__ = "order_items"
    __table_args__ = (
        CheckConstraint("qty > 0", name="qty_positive"),
        CheckConstraint("unit_price_paise >= 0", name="unit_price_non_negative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    variant_id: Mapped[int | None] = mapped_column(
        ForeignKey("product_variants.id", ondelete="SET NULL"), index=True
    )

    product_name: Mapped[str] = mapped_column(String(160), nullable=False)
    variant_label: Mapped[str] = mapped_column(String(60), nullable=False)
    sku: Mapped[str] = mapped_column(String(60), nullable=False)
    unit: Mapped[Unit] = mapped_column(_enum(Unit, 20), nullable=False)
    unit_value: Mapped[float] = mapped_column(Float, nullable=False)
    image_url: Mapped[str | None] = mapped_column(String(500))

    unit_price_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    mrp_paise: Mapped[int | None] = mapped_column(Integer)
    qty: Mapped[int] = mapped_column(Integer, nullable=False)
    line_total_paise: Mapped[int] = mapped_column(Integer, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    order: Mapped[Order] = relationship(back_populates="items")
    variant: Mapped[ProductVariant | None] = relationship(back_populates="order_items")


class OrderStatusEvent(Base):
    """Append-only timeline. This table *is* the delivery tracking history."""

    __tablename__ = "order_status_events"
    __table_args__ = (Index("ix_order_status_events_order_created", "order_id", "created_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    from_status: Mapped[OrderStatus | None] = mapped_column(_enum(OrderStatus))
    to_status: Mapped[OrderStatus] = mapped_column(_enum(OrderStatus), nullable=False)
    note: Mapped[str | None] = mapped_column(String(500))
    changed_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    changed_by_role: Mapped[str | None] = mapped_column(String(20))
    is_customer_visible: Mapped[bool] = mapped_column(default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

    order: Mapped[Order] = relationship(back_populates="status_events")

    @property
    def label(self) -> str:
        return ORDER_STATUS_LABELS.get(self.to_status, str(self.to_status))


class Payment(Base, TimestampMixin):
    """Razorpay payment attempt / COD collection record.

    We never store card data. `raw_payload` keeps the provider response for
    reconciliation and dispute handling.
    """

    __tablename__ = "payments"
    __table_args__ = (
        Index("ix_payments_provider_order", "razorpay_order_id"),
        CheckConstraint("amount_paise >= 0", name="amount_non_negative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    provider: Mapped[str] = mapped_column(String(20), default="razorpay", nullable=False)
    method: Mapped[PaymentMethod] = mapped_column(_enum(PaymentMethod, 20), nullable=False)
    status: Mapped[PaymentStatus] = mapped_column(
        _enum(PaymentStatus, 20), default=PaymentStatus.PENDING, nullable=False
    )

    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)

    razorpay_order_id: Mapped[str | None] = mapped_column(String(64), index=True)
    razorpay_payment_id: Mapped[str | None] = mapped_column(String(64), unique=True, index=True)
    razorpay_signature: Mapped[str | None] = mapped_column(String(255))
    signature_verified: Mapped[bool] = mapped_column(default=False, nullable=False)

    payment_method_detail: Mapped[str | None] = mapped_column(String(60))  # upi / card / netbanking
    error_code: Mapped[str | None] = mapped_column(String(80))
    error_description: Mapped[str | None] = mapped_column(String(500))

    refund_id: Mapped[str | None] = mapped_column(String(64), index=True)
    refunded_paise: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    refund_status: Mapped[str | None] = mapped_column(String(30))
    refund_failure_reason: Mapped[str | None] = mapped_column(String(500))

    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    refunded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    raw_payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB)

    order: Mapped[Order] = relationship(back_populates="payments")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Payment {self.id} order={self.order_id} {self.status}>"


class WebhookEvent(Base):
    """Processed provider webhooks, keyed by provider event id for idempotency."""

    __tablename__ = "webhook_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    provider: Mapped[str] = mapped_column(String(20), default="razorpay", nullable=False)
    event_id: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id", ondelete="SET NULL"))
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), default="received", nullable=False)
    error: Mapped[str | None] = mapped_column(Text)
    payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
