"""Order management for the shop: accept, reject, advance, refund.

The state machine in `order_service.apply_status` is the gatekeeper; this module
adds the side effects each transition needs, namely stock restoration, refunds and
the emails that go with them.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.errors import ConflictError, NotFoundError, ValidationError
from app.core.logging import get_logger
from app.models import (
    ACTIVE_STATUSES,
    STOCK_HELD_STATUSES,
    EmailLog,
    Order,
    OrderStatus,
    Payment,
    PaymentMethod,
    PaymentStatus,
    ProductVariant,
    User,
)
from app.services import audit_service, notifications, order_service
from app.services.razorpay_gateway import PaymentGateway, get_gateway

logger = get_logger(__name__)

#: Statuses the admin may set directly from the order screen.
ADMIN_SETTABLE_STATUSES = {
    OrderStatus.PACKED,
    OrderStatus.OUT_FOR_DELIVERY,
    OrderStatus.DELIVERED,
    OrderStatus.FAILED_DELIVERY,
    OrderStatus.CANCELLED,
}

_LOADS = (
    selectinload(Order.items),
    selectinload(Order.status_events),
    selectinload(Order.payments),
    selectinload(Order.user),
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def get_order(db: Session, order_number: str) -> Order:
    order = db.scalar(
        select(Order).options(*_LOADS).where(Order.order_number == order_number)
    )
    if order is None:
        raise NotFoundError("That order does not exist.", code="order_not_found")
    return order


# --- Queue -----------------------------------------------------------------


def list_orders(
    db: Session,
    *,
    statuses: list[OrderStatus] | None = None,
    q: str | None = None,
    delivery_date: date | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    payment_method: PaymentMethod | None = None,
    page: int = 1,
    page_size: int = 25,
) -> tuple[list[Order], int]:
    """The order queue, oldest first within a status so nothing is forgotten."""
    stmt = select(Order).join(User, User.id == Order.user_id)

    if statuses:
        stmt = stmt.where(Order.status.in_(statuses))
    if q and q.strip():
        term = f"%{q.strip()}%"
        stmt = stmt.where(
            Order.order_number.ilike(term)
            | Order.contact_name.ilike(term)
            | Order.contact_phone.ilike(term)
            | Order.address_pincode.ilike(term)
            | User.email.ilike(term)
        )
    if delivery_date is not None:
        stmt = stmt.where(Order.delivery_date == delivery_date)
    if date_from is not None:
        stmt = stmt.where(Order.delivery_date >= date_from)
    if date_to is not None:
        stmt = stmt.where(Order.delivery_date <= date_to)
    if payment_method is not None:
        stmt = stmt.where(Order.payment_method == payment_method)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0

    orders = db.scalars(
        stmt.options(*_LOADS)
        .order_by(Order.delivery_date.asc(), Order.created_at.asc())
        .offset((max(page, 1) - 1) * page_size)
        .limit(page_size)
    ).unique().all()

    return list(orders), total


def queue_counts(db: Session) -> dict[str, int]:
    """Badge counts for the queue tabs."""
    rows = db.execute(
        select(Order.status, func.count(Order.id)).group_by(Order.status)
    ).all()
    by_status = dict(rows)

    today = date.today()
    delivered_today = (
        db.scalar(
            select(func.count(Order.id)).where(
                Order.status == OrderStatus.DELIVERED,
                func.date(Order.delivered_at) == today,
            )
        )
        or 0
    )

    return {
        "placed": by_status.get(OrderStatus.PLACED, 0),
        "accepted": by_status.get(OrderStatus.ACCEPTED, 0),
        "packed": by_status.get(OrderStatus.PACKED, 0),
        "out_for_delivery": by_status.get(OrderStatus.OUT_FOR_DELIVERY, 0),
        "pending_payment": by_status.get(OrderStatus.PENDING_PAYMENT, 0),
        "delivered_today": delivered_today,
        "total_active": sum(by_status.get(status, 0) for status in ACTIVE_STATUSES),
    }


def needs_attention(order: Order) -> bool:
    """Flag orders the shop should look at first.

    New orders always, plus anything still unfinished on or before its delivery
    date, which is the case that quietly turns into an angry phone call.
    """
    if order.status == OrderStatus.PLACED:
        return True
    if order.status in ACTIVE_STATUSES and order.delivery_date <= date.today():
        return order.status != OrderStatus.OUT_FOR_DELIVERY
    return False


# --- Accept, reject, advance ----------------------------------------------


def accept_order(
    db: Session, admin: User, order_number: str, *, note: str | None = None, ip: str | None = None
) -> tuple[Order, EmailLog | None]:
    order = get_order(db, order_number)

    if order.status == OrderStatus.PENDING_PAYMENT:
        raise ConflictError(
            "This order has not been paid for yet. Wait for the payment to clear.",
            code="awaiting_payment",
        )

    order_service.apply_status(
        db,
        order,
        OrderStatus.ACCEPTED,
        note=note or "Accepted by the store.",
        actor=admin,
    )
    if note:
        order.admin_note = note

    audit_service.record(
        db,
        admin,
        action="order.accept",
        entity_type="order",
        entity_id=order.order_number,
        summary=f"Accepted {order.order_number}",
        after={"status": order.status.value, "note": note},
        ip_address=ip,
    )

    email = notifications.send_status_update(db, order, order.user)
    return order, email


def reject_order(
    db: Session,
    admin: User,
    order_number: str,
    *,
    reason: str,
    ip: str | None = None,
    gateway: PaymentGateway | None = None,
) -> tuple[Order, EmailLog | None]:
    """Decline an order: stock goes back, and a prepaid customer is refunded."""
    order = get_order(db, order_number)

    if order.status in STOCK_HELD_STATUSES:
        order_service.restore_stock(db, order, reason="order_rejected")

    refund_paise: int | None = None
    if order.payment_status == PaymentStatus.PAID and order.refundable_paise > 0:
        refund_paise = order.refundable_paise
        _start_refund(db, order, amount_paise=refund_paise, gateway=gateway, reason=reason)

    order.cancellation_reason = reason
    order_service.apply_status(
        db, order, OrderStatus.REJECTED, note=reason, actor=admin
    )

    audit_service.record(
        db,
        admin,
        action="order.reject",
        entity_type="order",
        entity_id=order.order_number,
        summary=f"Rejected {order.order_number}",
        after={"status": order.status.value, "reason": reason, "refund_paise": refund_paise},
        ip_address=ip,
    )

    email = notifications.send_order_cancelled(
        db, order, order.user, rejected=True, reason=reason, refund_paise=refund_paise
    )
    return order, email


def advance_status(
    db: Session,
    admin: User,
    order_number: str,
    *,
    to_status: OrderStatus,
    note: str | None = None,
    ip: str | None = None,
    gateway: PaymentGateway | None = None,
) -> tuple[Order, EmailLog | None]:
    """Move an order along its lifecycle."""
    if to_status not in ADMIN_SETTABLE_STATUSES:
        raise ValidationError(
            "That status cannot be set from here. Use accept or reject instead.",
            code="status_not_settable",
            details={"status": to_status.value},
        )

    order = get_order(db, order_number)
    refund_paise: int | None = None

    if to_status == OrderStatus.CANCELLED:
        if order.status in STOCK_HELD_STATUSES:
            order_service.restore_stock(db, order, reason="order_cancelled_by_admin")
        if order.payment_status == PaymentStatus.PAID and order.refundable_paise > 0:
            refund_paise = order.refundable_paise
            _start_refund(
                db,
                order,
                amount_paise=refund_paise,
                gateway=gateway,
                reason=note or "Order cancelled by the store.",
            )
        order.cancellation_reason = note or "Cancelled by the store."

    order_service.apply_status(db, order, to_status, note=note, actor=admin)

    # Cash is collected on the doorstep, so a delivered COD order is now paid.
    if to_status == OrderStatus.DELIVERED and order.payment_method == PaymentMethod.COD:
        order.payment_status = PaymentStatus.PAID
        cod_payment = Payment(
            order_id=order.id,
            provider="cash",
            method=PaymentMethod.COD,
            status=PaymentStatus.PAID,
            amount_paise=order.total_paise,
            paid_at=_now(),
            payment_method_detail="cash",
        )
        db.add(cod_payment)
        db.flush()

    audit_service.record(
        db,
        admin,
        action=f"order.{to_status.value}",
        entity_type="order",
        entity_id=order.order_number,
        summary=f"{order.order_number} moved to {order.status_label}",
        after={"status": order.status.value, "note": note, "refund_paise": refund_paise},
        ip_address=ip,
    )

    if to_status == OrderStatus.CANCELLED:
        email = notifications.send_order_cancelled(
            db, order, order.user, reason=order.cancellation_reason, refund_paise=refund_paise
        )
    else:
        email = notifications.send_status_update(db, order, order.user)

    return order, email


# --- Refunds ---------------------------------------------------------------


def _start_refund(
    db: Session,
    order: Order,
    *,
    amount_paise: int,
    gateway: PaymentGateway | None = None,
    reason: str | None = None,
) -> Payment:
    """Ask Razorpay to refund, and record what we asked for.

    The refund is only final when the `refund.processed` webhook arrives, so the
    payment is left as refund-pending until then.
    """
    payment = next(
        (
            candidate
            for candidate in sorted(order.payments, key=lambda p: p.id, reverse=True)
            if candidate.status == PaymentStatus.PAID and candidate.razorpay_payment_id
        ),
        None,
    )
    if payment is None:
        raise ConflictError(
            "There is no captured online payment on this order to refund.",
            code="nothing_to_refund",
        )

    already = payment.refunded_paise
    if already >= payment.amount_paise:
        raise ConflictError(
            "This payment has already been refunded in full.", code="already_refunded"
        )
    if amount_paise > payment.amount_paise - already:
        raise ValidationError(
            "That is more than the remaining refundable amount.",
            code="refund_exceeds_payment",
            details={"refundable_paise": payment.amount_paise - already},
        )

    provider = gateway or get_gateway()
    refund = provider.refund(
        payment_id=payment.razorpay_payment_id,  # type: ignore[arg-type]
        amount_paise=amount_paise,
        notes={"order_number": order.order_number, "reason": (reason or "")[:200]},
    )

    payment.refund_id = refund.id
    payment.refund_status = refund.status
    payment.refunded_paise = already + amount_paise
    payment.status = (
        PaymentStatus.REFUNDED
        if refund.status == "processed"
        else PaymentStatus.REFUND_PENDING
    )
    if refund.status == "processed":
        payment.refunded_at = _now()

    order.refunded_paise = min(order.refunded_paise + amount_paise, order.total_paise)
    order.payment_status = payment.status
    db.flush()

    logger.info(
        "refund_started",
        extra={
            "order_number": order.order_number,
            "amount_paise": amount_paise,
            "refund_id": refund.id,
            "status": refund.status,
        },
    )
    return payment


def refund_order(
    db: Session,
    admin: User,
    order_number: str,
    *,
    amount_paise: int | None = None,
    reason: str | None = None,
    ip: str | None = None,
    gateway: PaymentGateway | None = None,
) -> Order:
    """Refund a prepaid order, in full by default."""
    order = get_order(db, order_number)

    if order.payment_method != PaymentMethod.RAZORPAY:
        raise ValidationError(
            "This was a cash order, so there is nothing to refund online.",
            code="not_an_online_order",
        )

    amount = amount_paise or order.refundable_paise
    if amount <= 0:
        raise ConflictError(
            "There is nothing left to refund on this order.", code="nothing_to_refund"
        )

    _start_refund(db, order, amount_paise=amount, gateway=gateway, reason=reason)

    order_service.apply_status(
        db,
        order,
        order.status,
        note=f"Refund of {amount / 100:.2f} started.",
        actor=admin,
        enforce=False,
        is_customer_visible=True,
    )

    audit_service.record(
        db,
        admin,
        action="order.refund",
        entity_type="order",
        entity_id=order.order_number,
        summary=f"Refunded {amount / 100:.2f} on {order.order_number}",
        after={"amount_paise": amount, "reason": reason},
        ip_address=ip,
    )
    return order


# --- Dashboard -------------------------------------------------------------


def dashboard_stats(db: Session) -> dict[str, int | bool]:
    from app.services.admin_catalog_service import low_stock_variants
    from app.services.settings_service import get_store_settings

    today = date.today()
    month_start = today.replace(day=1)

    orders_today = (
        db.scalar(
            select(func.count(Order.id)).where(func.date(Order.created_at) == today)
        )
        or 0
    )
    revenue_today = (
        db.scalar(
            select(func.coalesce(func.sum(Order.total_paise), 0)).where(
                func.date(Order.created_at) == today,
                Order.status.notin_([OrderStatus.CANCELLED, OrderStatus.REJECTED]),
            )
        )
        or 0
    )
    orders_month = (
        db.scalar(
            select(func.count(Order.id)).where(func.date(Order.created_at) >= month_start)
        )
        or 0
    )
    revenue_month = (
        db.scalar(
            select(func.coalesce(func.sum(Order.total_paise), 0)).where(
                func.date(Order.created_at) >= month_start,
                Order.status.notin_([OrderStatus.CANCELLED, OrderStatus.REJECTED]),
            )
        )
        or 0
    )

    counts = queue_counts(db)
    low_stock = low_stock_variants(db)

    return {
        "orders_today": orders_today,
        "revenue_today_paise": int(revenue_today),
        "pending_acceptance": counts["placed"],
        "active_orders": counts["total_active"],
        "delivered_today": counts["delivered_today"],
        "low_stock_count": sum(1 for v in low_stock if v.stock_qty > 0),
        "out_of_stock_count": sum(1 for v in low_stock if v.stock_qty == 0),
        "is_store_open": get_store_settings(db).is_store_open,
        "orders_this_month": orders_month,
        "revenue_this_month_paise": int(revenue_month),
    }


# --- Sales report ---------------------------------------------------------


def sales_report(db: Session, *, start: date, end: date) -> dict:
    """Revenue and volume between two dates, by day and by product."""
    if end < start:
        raise ValidationError("The end date cannot be before the start date.")
    if (end - start) > timedelta(days=366):
        raise ValidationError("Please choose a range of a year or less.")

    counted_statuses = [
        status
        for status in OrderStatus
        if status not in {OrderStatus.CANCELLED, OrderStatus.REJECTED, OrderStatus.PENDING_PAYMENT}
    ]

    in_range = (
        func.date(Order.created_at) >= start,
        func.date(Order.created_at) <= end,
    )

    totals = db.execute(
        select(
            func.count(Order.id),
            func.coalesce(func.sum(Order.total_paise), 0),
            func.coalesce(func.sum(Order.delivery_fee_paise), 0),
            func.coalesce(func.sum(Order.refunded_paise), 0),
        ).where(*in_range, Order.status.in_(counted_statuses))
    ).one()

    delivered = (
        db.scalar(
            select(func.count(Order.id)).where(
                *in_range, Order.status == OrderStatus.DELIVERED
            )
        )
        or 0
    )
    cancelled = (
        db.scalar(
            select(func.count(Order.id)).where(
                *in_range,
                Order.status.in_([OrderStatus.CANCELLED, OrderStatus.REJECTED]),
            )
        )
        or 0
    )
    cod_count = (
        db.scalar(
            select(func.count(Order.id)).where(
                *in_range,
                Order.status.in_(counted_statuses),
                Order.payment_method == PaymentMethod.COD,
            )
        )
        or 0
    )
    online_count = (
        db.scalar(
            select(func.count(Order.id)).where(
                *in_range,
                Order.status.in_(counted_statuses),
                Order.payment_method == PaymentMethod.RAZORPAY,
            )
        )
        or 0
    )

    day_rows = db.execute(
        select(
            func.date(Order.created_at).label("day"),
            func.count(Order.id),
            func.coalesce(func.sum(Order.total_paise), 0),
            func.coalesce(func.sum(Order.delivery_fee_paise), 0),
            func.count(Order.id).filter(Order.payment_method == PaymentMethod.COD),
            func.count(Order.id).filter(Order.payment_method == PaymentMethod.RAZORPAY),
        )
        .where(*in_range, Order.status.in_(counted_statuses))
        .group_by(func.date(Order.created_at))
        .order_by(func.date(Order.created_at))
    ).all()

    from app.models import OrderItem

    product_rows = db.execute(
        select(
            OrderItem.product_name,
            OrderItem.variant_label,
            OrderItem.sku,
            func.sum(OrderItem.qty),
            func.sum(OrderItem.line_total_paise),
        )
        .join(Order, Order.id == OrderItem.order_id)
        .where(*in_range, Order.status.in_(counted_statuses))
        .group_by(OrderItem.product_name, OrderItem.variant_label, OrderItem.sku)
        .order_by(func.sum(OrderItem.qty).desc())
        .limit(15)
    ).all()

    order_count = int(totals[0])
    revenue = int(totals[1])

    return {
        "start_date": start,
        "end_date": end,
        "order_count": order_count,
        "delivered_count": delivered,
        "cancelled_count": cancelled,
        "revenue_paise": revenue,
        "delivery_fee_paise": int(totals[2]),
        "refunded_paise": int(totals[3]),
        "average_order_paise": int(revenue / order_count) if order_count else 0,
        "cod_count": cod_count,
        "online_count": online_count,
        "by_day": [
            {
                "day": row[0] if isinstance(row[0], date) else date.fromisoformat(str(row[0])),
                "order_count": int(row[1]),
                "revenue_paise": int(row[2]),
                "delivery_fee_paise": int(row[3]),
                "cod_count": int(row[4]),
                "online_count": int(row[5]),
            }
            for row in day_rows
        ],
        "top_products": [
            {
                "product_name": row[0],
                "variant_label": row[1],
                "sku": row[2],
                "qty_sold": int(row[3]),
                "revenue_paise": int(row[4]),
            }
            for row in product_rows
        ],
    }


def variant_stock_map(db: Session, variant_ids: list[int]) -> dict[int, int]:
    """Current stock for a set of variants, used by the packing screen."""
    if not variant_ids:
        return {}
    rows = db.execute(
        select(ProductVariant.id, ProductVariant.stock_qty).where(
            ProductVariant.id.in_(variant_ids)
        )
    ).all()
    return dict(rows)
