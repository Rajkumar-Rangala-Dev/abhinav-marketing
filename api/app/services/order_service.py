"""Placing, reading, advancing and cancelling orders.

The write path is deliberately narrow: `place_order` is the only way an order
comes into existence, and it does the whole thing in one transaction with the
variant rows locked. That is what stops two customers buying the same last pack
of mushrooms.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.errors import ConflictError, NotFoundError, PermissionError_, ValidationError
from app.core.logging import get_logger
from app.models import (
    ACTIVE_STATUSES,
    CUSTOMER_CANCELLABLE_STATUSES,
    STOCK_HELD_STATUSES,
    Address,
    Order,
    OrderItem,
    OrderStatus,
    OrderStatusEvent,
    PaymentMethod,
    PaymentStatus,
    ProductVariant,
    User,
    UserRole,
    can_transition,
)
from app.models.enums import ORDER_STATUS_LABELS
from app.schemas.order import PlaceOrderRequest
from app.services import cart_service
from app.services.pricing import compute_quote, find_slot, price_line
from app.services.settings_service import get_store_settings

logger = get_logger(__name__)

#: Timestamp column updated when an order reaches each status.
STATUS_TIMESTAMPS: dict[OrderStatus, str] = {
    OrderStatus.PLACED: "placed_at",
    OrderStatus.ACCEPTED: "accepted_at",
    OrderStatus.PACKED: "packed_at",
    OrderStatus.OUT_FOR_DELIVERY: "out_for_delivery_at",
    OrderStatus.DELIVERED: "delivered_at",
}

#: Statuses that close an order for good.
CLOSING_STATUSES = {OrderStatus.DELIVERED, OrderStatus.REJECTED, OrderStatus.CANCELLED}


def _now() -> datetime:
    return datetime.now(timezone.utc)


# --- Order numbers ---------------------------------------------------------


def build_order_number(order_id: int, *, when: datetime | None = None) -> str:
    """Human-friendly reference, e.g. AM-2026-000123.

    Derived from the primary key, so it is unique without a second sequence and
    without a race between two simultaneous checkouts.
    """
    year = (when or _now()).year
    return f"AM-{year}-{order_id:06d}"


# --- Status transitions ----------------------------------------------------


def apply_status(
    db: Session,
    order: Order,
    to_status: OrderStatus,
    *,
    note: str | None = None,
    actor: User | None = None,
    is_customer_visible: bool = True,
    enforce: bool = True,
) -> OrderStatusEvent:
    """Move an order to a new status and append to its timeline.

    Raises ConflictError on an illegal jump, which the API surfaces as 409. The
    timeline is append-only: it is the customer's tracking history and the
    shop's audit trail.
    """
    if enforce and not can_transition(order.status, to_status):
        raise ConflictError(
            f"An order that is {ORDER_STATUS_LABELS[order.status].lower()} cannot be "
            f"moved to {ORDER_STATUS_LABELS[to_status].lower()}.",
            code="invalid_status_transition",
            details={"from": order.status.value, "to": to_status.value},
        )

    from_status = order.status
    order.status = to_status

    timestamp_field = STATUS_TIMESTAMPS.get(to_status)
    if timestamp_field and getattr(order, timestamp_field) is None:
        setattr(order, timestamp_field, _now())

    if to_status in CLOSING_STATUSES:
        order.closed_at = _now()

    event = OrderStatusEvent(
        order_id=order.id,
        from_status=from_status,
        to_status=to_status,
        note=note,
        changed_by_user_id=actor.id if actor else None,
        changed_by_role=str(actor.role) if actor else "system",
        is_customer_visible=is_customer_visible,
    )
    db.add(event)
    db.flush()

    logger.info(
        "order_status_changed",
        extra={
            "order_number": order.order_number,
            "from_status": from_status.value,
            "to_status": to_status.value,
            "actor_user_id": actor.id if actor else None,
        },
    )
    return event


# --- Stock -----------------------------------------------------------------


def _lock_variants(db: Session, variant_ids: list[int]) -> dict[int, ProductVariant]:
    """Lock variant rows for update, always in id order to avoid deadlocks.

    No eager loading here: PostgreSQL refuses FOR UPDATE against the nullable
    side of an outer join, which is how SQLAlchemy renders joinedload.
    """
    if not variant_ids:
        return {}

    variants = db.scalars(
        select(ProductVariant)
        .where(ProductVariant.id.in_(sorted(set(variant_ids))))
        .order_by(ProductVariant.id)
        .with_for_update()
    ).all()
    return {variant.id: variant for variant in variants}


def restore_stock(db: Session, order: Order, *, reason: str) -> None:
    """Put an order's items back on the shelf, at most once.

    `stock_released_at` guards against double restoration, which would otherwise
    let a reject-then-cancel sequence invent inventory.
    """
    if order.stock_released_at is not None:
        logger.info(
            "stock_already_released", extra={"order_number": order.order_number}
        )
        return

    variant_ids = [item.variant_id for item in order.items if item.variant_id]
    locked = _lock_variants(db, variant_ids)

    for item in order.items:
        if item.variant_id and (variant := locked.get(item.variant_id)):
            variant.stock_qty += item.qty

    order.stock_released_at = _now()
    db.flush()

    logger.info(
        "stock_restored",
        extra={"order_number": order.order_number, "reason": reason, "lines": len(order.items)},
    )


# --- Placing an order ------------------------------------------------------


def place_order(
    db: Session,
    user: User,
    payload: PlaceOrderRequest,
    *,
    now: datetime | None = None,
) -> Order:
    """Turn the customer's cart into an order, atomically.

    Order of business matters here:
      1. validate the store is open, the address is ours and serviceable,
         and the slot is one we actually offered;
      2. lock the variant rows, so stock cannot move under us;
      3. re-price against the locked rows and refuse if anything changed;
      4. decrement stock, write the order, clear the cart.

    Anything unexpected raises, and the caller's transaction rolls back, leaving
    no half-built order and no leaked stock.
    """
    store = get_store_settings(db)

    if not store.is_store_open:
        raise ConflictError(store.closed_message, code="store_closed")

    # --- Address ---------------------------------------------------------
    address = db.scalar(
        select(Address).where(
            Address.id == payload.address_id,
            Address.user_id == user.id,
            Address.is_deleted.is_(False),
        )
    )
    if address is None:
        raise NotFoundError(
            "We could not find that delivery address.", code="address_not_found"
        )
    if not address.is_serviceable:
        raise ValidationError(
            "We do not deliver to that address yet. Please choose another one.",
            code="address_not_serviceable",
        )

    # --- Delivery slot ---------------------------------------------------
    slot = find_slot(
        store, delivery_date=payload.delivery_date, slot_key=payload.slot_key, now=now
    )
    if slot is None:
        raise ValidationError(
            "That delivery slot is no longer available. Please pick another one.",
            code="invalid_delivery_slot",
        )
    if not slot.is_available:
        raise ValidationError(
            slot.unavailable_reason or "That delivery slot is no longer available.",
            code="slot_unavailable",
        )

    # --- Payment method --------------------------------------------------
    if payload.payment_method == PaymentMethod.COD and not store.cod_enabled:
        raise ValidationError(
            "Cash on delivery is not available right now.", code="cod_unavailable"
        )
    if payload.payment_method == PaymentMethod.RAZORPAY and not store.can_take_online_payment:
        # Covers both the owner switching it off and the gateway having no
        # credentials. Refusing here is the last line: better a clear rejection
        # than an order the customer believes exists and that no payment can
        # ever be attached to.
        raise ValidationError(
            "Online payment is not available right now.", code="online_payment_unavailable"
        )

    # --- Cart, priced under a row lock -----------------------------------
    cart_lines = cart_service.priced_lines(db, user)
    if not cart_lines:
        raise ValidationError("Your cart is empty.", code="cart_empty")

    locked = _lock_variants(db, [line.variant_id for line in cart_lines])

    repriced = []
    for line in cart_lines:
        variant = locked.get(line.variant_id)
        if variant is None:
            raise ConflictError(
                "One of the items in your cart is no longer available.",
                code="item_unavailable",
            )
        repriced.append(price_line(variant, line.requested_qty))

    quote = compute_quote(
        store,
        repriced,
        distance_km=address.distance_km,
        is_serviceable=address.is_serviceable,
        address_selected=True,
        require_address=True,
    )

    if not quote.can_checkout:
        first = quote.blockers[0]
        raise ConflictError(
            first.message,
            code=first.code,
            details={
                "blockers": [
                    {"code": b.code, "message": b.message, "variant_id": b.variant_id}
                    for b in quote.blockers
                ]
            },
        )

    if payload.payment_method == PaymentMethod.COD and not quote.cod_available:
        raise ValidationError(
            "This order is too large for cash on delivery. Please pay online.",
            code="cod_limit_exceeded",
        )

    # --- Write the order -------------------------------------------------
    prepaid = payload.payment_method == PaymentMethod.RAZORPAY
    initial_status = OrderStatus.PENDING_PAYMENT if prepaid else OrderStatus.PLACED

    order = Order(
        order_number="pending",  # replaced below, once the id exists
        user_id=user.id,
        status=initial_status,
        payment_method=payload.payment_method,
        payment_status=PaymentStatus.PENDING,
        subtotal_paise=quote.subtotal_paise,
        delivery_fee_paise=quote.delivery_fee_paise,
        discount_paise=quote.discount_paise,
        total_paise=quote.total_paise,
        delivery_date=payload.delivery_date,
        delivery_slot_key=slot.slot_key,
        delivery_slot_label=slot.label,
        delivery_slot_start=_parse_time(slot.start),
        delivery_slot_end=_parse_time(slot.end),
        address_id=address.id,
        contact_name=address.contact_name,
        contact_phone=address.contact_phone,
        address_line1=address.line1,
        address_line2=address.line2,
        address_landmark=address.landmark,
        address_area=address.area,
        address_city=address.city,
        address_state=address.state,
        address_pincode=address.pincode,
        latitude=address.latitude,
        longitude=address.longitude,
        distance_km=address.distance_km,
        customer_note=payload.customer_note,
        placed_at=None if prepaid else _now(),
    )
    db.add(order)
    db.flush()

    order.order_number = build_order_number(order.id, when=now)

    for line in repriced:
        if not line.is_deliverable:
            continue
        db.add(
            OrderItem(
                order_id=order.id,
                variant_id=line.variant_id,
                product_name=line.product_name,
                variant_label=line.variant_label,
                sku=line.sku,
                unit=line.unit,
                unit_value=line.unit_value,
                image_url=line.image_url,
                unit_price_paise=line.unit_price_paise,
                mrp_paise=line.mrp_paise,
                qty=line.qty,
                line_total_paise=line.line_total_paise,
            )
        )
        # Stock leaves the shelf now, even for an unpaid online order, so the
        # customer who is mid-payment does not lose their items. It is released
        # again if the payment is abandoned.
        locked[line.variant_id].stock_qty -= line.qty

    db.flush()

    apply_status(
        db,
        order,
        initial_status,
        note=(
            "Waiting for online payment."
            if prepaid
            else "Order received. We will confirm it shortly."
        ),
        actor=user,
        enforce=False,  # this is the order's first status, not a transition
    )

    cart_service.clear_cart(db, user)

    logger.info(
        "order_placed",
        extra={
            "order_number": order.order_number,
            "user_id": user.id,
            "total_paise": order.total_paise,
            "payment_method": payload.payment_method.value,
            "item_count": len(repriced),
        },
    )
    return order


def _parse_time(value: str):
    from datetime import time as time_type

    try:
        hour, minute = value.split(":")[:2]
        return time_type(int(hour), int(minute))
    except (ValueError, AttributeError):
        return None


# --- Reading ---------------------------------------------------------------

_DETAIL_LOADS = (
    selectinload(Order.items),
    selectinload(Order.status_events),
    selectinload(Order.payments),
)


def list_orders(
    db: Session,
    user: User,
    *,
    page: int = 1,
    page_size: int = 10,
    active_only: bool = False,
) -> tuple[list[Order], int]:
    """The customer's own orders, newest first."""
    base = select(Order).where(Order.user_id == user.id)
    if active_only:
        base = base.where(Order.status.in_(ACTIVE_STATUSES))

    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0

    orders = db.scalars(
        base.options(*_DETAIL_LOADS)
        .order_by(Order.created_at.desc(), Order.id.desc())
        .offset((max(page, 1) - 1) * page_size)
        .limit(page_size)
    ).unique().all()

    return list(orders), total


def get_order_for_user(db: Session, user: User, order_number: str) -> Order:
    """One order, visible to its owner (or any admin)."""
    order = db.scalar(
        select(Order).options(*_DETAIL_LOADS).where(Order.order_number == order_number)
    )
    if order is None:
        raise NotFoundError("We could not find that order.", code="order_not_found")

    if order.user_id != user.id and user.role != UserRole.ADMIN:
        # Same message as a genuine miss, so order numbers cannot be probed.
        raise NotFoundError("We could not find that order.", code="order_not_found")

    return order


def summary_line(order: Order) -> str:
    """"Button Mushrooms 200 g and 2 more" - a one-line gist for the list."""
    if not order.items:
        return "No items"

    first = order.items[0]
    head = f"{first.product_name} {first.variant_label}"
    remaining = len(order.items) - 1
    if remaining <= 0:
        return head
    return f"{head} and {remaining} more"


def is_active(order: Order) -> bool:
    return order.status in ACTIVE_STATUSES


# --- Cancelling ------------------------------------------------------------


def cancel_by_customer(
    db: Session, user: User, order_number: str, *, reason: str | None = None
) -> Order:
    """Customer-initiated cancellation, allowed only before the shop accepts.

    Once the shop has accepted, cancelling is a conversation, so the customer is
    pointed at the phone rather than given a button that quietly fails.
    """
    order = get_order_for_user(db, user, order_number)

    if order.user_id != user.id:
        raise PermissionError_("You can only cancel your own orders.")

    if order.status not in CUSTOMER_CANCELLABLE_STATUSES:
        raise ConflictError(
            f"This order is already {ORDER_STATUS_LABELS[order.status].lower()} and "
            "cannot be cancelled here. Please call the store and we will help.",
            code="cancellation_not_allowed",
            details={"status": order.status.value},
        )

    if order.status in STOCK_HELD_STATUSES:
        restore_stock(db, order, reason="customer_cancelled")

    order.cancellation_reason = reason or "Cancelled by the customer."
    apply_status(
        db,
        order,
        OrderStatus.CANCELLED,
        note=order.cancellation_reason,
        actor=user,
    )

    logger.info(
        "order_cancelled_by_customer",
        extra={"order_number": order.order_number, "user_id": user.id},
    )
    return order
