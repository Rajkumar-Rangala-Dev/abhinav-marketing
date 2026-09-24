"""Enumerations shared by the ORM models, schemas and services."""

from __future__ import annotations

from enum import Enum


class StrEnum(str, Enum):
    """String-valued enum that serialises as its value (Python 3.10 friendly)."""

    def __str__(self) -> str:  # pragma: no cover - trivial
        return str(self.value)


class UserRole(StrEnum):
    CUSTOMER = "customer"
    ADMIN = "admin"


class Unit(StrEnum):
    """Sale units. `unit_value` on the variant carries the magnitude."""

    GRAM = "g"
    KILOGRAM = "kg"
    MILLILITRE = "ml"
    LITRE = "l"
    PIECE = "piece"
    PACKET = "packet"
    DOZEN = "dozen"
    BUNDLE = "bundle"


class OrderStatus(StrEnum):
    PENDING_PAYMENT = "pending_payment"
    PAYMENT_FAILED = "payment_failed"
    PLACED = "placed"
    ACCEPTED = "accepted"
    PACKED = "packed"
    OUT_FOR_DELIVERY = "out_for_delivery"
    DELIVERED = "delivered"
    FAILED_DELIVERY = "failed_delivery"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


class PaymentMethod(StrEnum):
    RAZORPAY = "razorpay"
    COD = "cod"


class PaymentStatus(StrEnum):
    PENDING = "pending"
    PAID = "paid"
    FAILED = "failed"
    REFUND_PENDING = "refund_pending"
    REFUNDED = "refunded"
    NOT_APPLICABLE = "not_applicable"  # COD before delivery


# --- Order lifecycle -------------------------------------------------------

#: Statuses a customer-visible order can move to from each status.
ORDER_TRANSITIONS: dict[OrderStatus, set[OrderStatus]] = {
    OrderStatus.PENDING_PAYMENT: {
        OrderStatus.PLACED,
        OrderStatus.PAYMENT_FAILED,
        OrderStatus.CANCELLED,
    },
    OrderStatus.PAYMENT_FAILED: {OrderStatus.PLACED, OrderStatus.CANCELLED},
    OrderStatus.PLACED: {OrderStatus.ACCEPTED, OrderStatus.REJECTED, OrderStatus.CANCELLED},
    OrderStatus.ACCEPTED: {OrderStatus.PACKED, OrderStatus.CANCELLED},
    OrderStatus.PACKED: {OrderStatus.OUT_FOR_DELIVERY, OrderStatus.CANCELLED},
    OrderStatus.OUT_FOR_DELIVERY: {OrderStatus.DELIVERED, OrderStatus.FAILED_DELIVERY},
    OrderStatus.FAILED_DELIVERY: {OrderStatus.OUT_FOR_DELIVERY, OrderStatus.CANCELLED},
    OrderStatus.DELIVERED: set(),
    OrderStatus.REJECTED: set(),
    OrderStatus.CANCELLED: set(),
}

#: Terminal states: no further transitions are allowed.
TERMINAL_STATUSES: frozenset[OrderStatus] = frozenset(
    {OrderStatus.DELIVERED, OrderStatus.REJECTED, OrderStatus.CANCELLED}
)

#: Statuses where stock is considered reserved by this order.
STOCK_HELD_STATUSES: frozenset[OrderStatus] = frozenset(
    {
        OrderStatus.PENDING_PAYMENT,
        OrderStatus.PLACED,
        OrderStatus.ACCEPTED,
        OrderStatus.PACKED,
        OrderStatus.OUT_FOR_DELIVERY,
        OrderStatus.FAILED_DELIVERY,
        OrderStatus.DELIVERED,
    }
)

#: Statuses the customer may cancel from without admin help.
CUSTOMER_CANCELLABLE_STATUSES: frozenset[OrderStatus] = frozenset(
    {OrderStatus.PENDING_PAYMENT, OrderStatus.PAYMENT_FAILED, OrderStatus.PLACED}
)

#: Statuses that count as active for tracking / polling purposes.
ACTIVE_STATUSES: frozenset[OrderStatus] = frozenset(
    {
        OrderStatus.PENDING_PAYMENT,
        OrderStatus.PLACED,
        OrderStatus.ACCEPTED,
        OrderStatus.PACKED,
        OrderStatus.OUT_FOR_DELIVERY,
        OrderStatus.FAILED_DELIVERY,
    }
)

#: Human-readable labels used in emails and the customer timeline.
ORDER_STATUS_LABELS: dict[OrderStatus, str] = {
    OrderStatus.PENDING_PAYMENT: "Awaiting payment",
    OrderStatus.PAYMENT_FAILED: "Payment failed",
    OrderStatus.PLACED: "Order placed",
    OrderStatus.ACCEPTED: "Accepted by store",
    OrderStatus.PACKED: "Packed",
    OrderStatus.OUT_FOR_DELIVERY: "Out for delivery",
    OrderStatus.DELIVERED: "Delivered",
    OrderStatus.FAILED_DELIVERY: "Delivery attempt failed",
    OrderStatus.REJECTED: "Rejected by store",
    OrderStatus.CANCELLED: "Cancelled",
}

#: The happy-path sequence rendered as the customer's progress tracker.
CUSTOMER_TIMELINE: tuple[OrderStatus, ...] = (
    OrderStatus.PLACED,
    OrderStatus.ACCEPTED,
    OrderStatus.PACKED,
    OrderStatus.OUT_FOR_DELIVERY,
    OrderStatus.DELIVERED,
)


def can_transition(current: OrderStatus, target: OrderStatus) -> bool:
    return target in ORDER_TRANSITIONS.get(current, set())
