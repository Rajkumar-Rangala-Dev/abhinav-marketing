"""SQLAlchemy models. Importing this package registers every table on Base."""

from app.core.db import Base
from app.models.address import Address
from app.models.audit import AdminAuditLog, EmailLog
from app.models.cart import Cart, CartItem
from app.models.catalog import Category, Product, ProductVariant
from app.models.enums import (
    ACTIVE_STATUSES,
    CUSTOMER_CANCELLABLE_STATUSES,
    CUSTOMER_TIMELINE,
    ORDER_STATUS_LABELS,
    ORDER_TRANSITIONS,
    STOCK_HELD_STATUSES,
    TERMINAL_STATUSES,
    OrderStatus,
    PaymentMethod,
    PaymentStatus,
    Unit,
    UserRole,
    can_transition,
)
from app.models.order import Order, OrderItem, OrderStatusEvent, Payment, WebhookEvent
from app.models.settings import StoreSettings
from app.models.user import PasswordResetToken, RefreshToken, User

__all__ = [
    "ACTIVE_STATUSES",
    "CUSTOMER_CANCELLABLE_STATUSES",
    "CUSTOMER_TIMELINE",
    "ORDER_STATUS_LABELS",
    "ORDER_TRANSITIONS",
    "STOCK_HELD_STATUSES",
    "TERMINAL_STATUSES",
    "Address",
    "AdminAuditLog",
    "Base",
    "Cart",
    "CartItem",
    "Category",
    "EmailLog",
    "Order",
    "OrderItem",
    "OrderStatus",
    "OrderStatusEvent",
    "PasswordResetToken",
    "Payment",
    "PaymentMethod",
    "PaymentStatus",
    "Product",
    "ProductVariant",
    "RefreshToken",
    "StoreSettings",
    "Unit",
    "User",
    "UserRole",
    "WebhookEvent",
    "can_transition",
]
