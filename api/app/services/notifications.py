"""What we email customers, and when.

This module owns the copy and the idempotency keys. It builds a plain-dict context
for each email, which is what gets stored on the log row, so nothing here may hand
an ORM object to a template.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging import get_logger
from app.models import EmailLog, Order, OrderStatus, PaymentMethod, User
from app.services import email_service

logger = get_logger(__name__)

TEMPLATE_CONFIRMATION = "order_confirmation"
TEMPLATE_STATUS = "order_status"
TEMPLATE_CANCELLED = "order_cancelled"
TEMPLATE_PASSWORD_RESET = "password_reset"

#: Statuses worth an email. Packed is deliberately absent: a "we have packed your
#: order" message minutes before "out for delivery" is noise, not service.
STATUS_COPY: dict[OrderStatus, tuple[str, str, bool]] = {
    OrderStatus.ACCEPTED: (
        "Your order is confirmed",
        "We have accepted your order and started getting it ready. "
        "You will hear from us again when it leaves the store.",
        False,
    ),
    OrderStatus.OUT_FOR_DELIVERY: (
        "Your order is on the way",
        "Your order has left the store and is on its way to you. "
        "Please keep your phone handy so our delivery person can reach you.",
        True,
    ),
    OrderStatus.DELIVERED: (
        "Delivered, enjoy",
        "Your order has been delivered. We hope everything is fresh and exactly "
        "as you expected. If anything is not right, call us the same day and we "
        "will put it right.",
        False,
    ),
    OrderStatus.FAILED_DELIVERY: (
        "We could not deliver your order",
        "Our delivery person could not complete the delivery. We will try again, "
        "and we will call you to arrange a time that suits you.",
        True,
    ),
}


def _payment_method_display(order: Order) -> str:
    if order.payment_method == PaymentMethod.COD:
        return "Cash on delivery"
    return "Paid online"


def order_context(order: Order) -> dict[str, Any]:
    """JSON-safe snapshot of an order for the email templates."""
    return {
        "order_number": order.order_number,
        "status": order.status.value,
        "status_label": order.status_label,
        "is_prepaid": order.is_prepaid,
        "payment_method_display": _payment_method_display(order),
        "subtotal_paise": order.subtotal_paise,
        "delivery_fee_paise": order.delivery_fee_paise,
        "discount_paise": order.discount_paise,
        "total_paise": order.total_paise,
        "delivery_date_display": order.delivery_date.strftime("%a, %d %b %Y"),
        "delivery_slot_label": order.delivery_slot_label,
        "address_one_line": order.address_one_line,
        "contact_name": order.contact_name,
        "contact_phone": order.contact_phone,
        "customer_note": order.customer_note,
        "item_summary": _item_summary(order),
        # Deliberately not "items": Jinja resolves `order.items` on a dict to the
        # built-in dict.items method, not the value.
        "line_items": [
            {
                "product_name": item.product_name,
                "variant_label": item.variant_label,
                "qty": item.qty,
                "unit_price_paise": item.unit_price_paise,
                "line_total_paise": item.line_total_paise,
            }
            for item in order.items
        ],
    }


def _item_summary(order: Order) -> str:
    if not order.items:
        return "No items"
    parts = [
        f"{item.product_name} ({item.variant_label}) x {item.qty}" for item in order.items[:3]
    ]
    if len(order.items) > 3:
        parts.append(f"and {len(order.items) - 3} more")
    return ", ".join(parts)


# --- Order emails ----------------------------------------------------------


def send_order_confirmation(db: Session, order: Order, user: User) -> EmailLog | None:
    """Sent once an order is real: COD immediately, prepaid after payment."""
    return email_service.queue_email(
        db,
        to=user.email,
        template=TEMPLATE_CONFIRMATION,
        context={"order": order_context(order), "customer_name": user.name},
        order_id=order.id,
        idempotency_key=f"order:{order.order_number}:confirmation",
    )


def send_status_update(db: Session, order: Order, user: User) -> EmailLog | None:
    """Sent when an order reaches a status the customer cares about."""
    copy = STATUS_COPY.get(order.status)
    if copy is None:
        return None

    headline, body, show_address = copy
    return email_service.queue_email(
        db,
        to=user.email,
        template=TEMPLATE_STATUS,
        context={
            "order": order_context(order),
            "customer_name": user.name,
            "headline": headline,
            "body": body,
            "show_address": show_address,
        },
        order_id=order.id,
        idempotency_key=f"order:{order.order_number}:status:{order.status.value}",
    )


def send_order_cancelled(
    db: Session,
    order: Order,
    user: User,
    *,
    rejected: bool = False,
    reason: str | None = None,
    refund_paise: int | None = None,
) -> EmailLog | None:
    """Sent when the shop rejects an order, or when either side cancels one."""
    if rejected:
        body = (
            "We are sorry, we could not take this order on. Anything you paid is "
            "being returned to you."
        )
        cancelled_word = "declined"
    else:
        body = "This order has been cancelled and will not be delivered."
        cancelled_word = "cancelled"

    return email_service.queue_email(
        db,
        to=user.email,
        template=TEMPLATE_CANCELLED,
        context={
            "order": order_context(order),
            "customer_name": user.name,
            "cancelled_word": cancelled_word,
            "body": body,
            "reason": reason or order.cancellation_reason,
            "refund_paise": refund_paise or None,
        },
        order_id=order.id,
        idempotency_key=f"order:{order.order_number}:cancelled",
    )


def send_password_reset(db: Session, user: User, *, token: str) -> EmailLog | None:
    """Sent for a forgotten password. The token is single use and short lived."""
    reset_url = f"{settings.web_base_url}/reset-password?token={token}"

    return email_service.queue_email(
        db,
        to=user.email,
        template=TEMPLATE_PASSWORD_RESET,
        context={
            "customer_name": user.name,
            "reset_url": reset_url,
            "expires_in_minutes": settings.password_reset_token_expire_minutes,
        },
        # No idempotency key: asking twice should send two links, because the
        # first request may simply not have arrived.
        idempotency_key=None,
    )


# --- Dispatch helper -------------------------------------------------------


def dispatch(background_tasks, deliverer, *logs: EmailLog | None) -> None:
    """Hand queued emails to FastAPI's background runner.

    Must be called after `db.commit()`, so the background task can find the row.
    `deliverer` comes from the request, which is what lets tests deliver against
    their own session.
    """
    for log in logs:
        if log is not None:
            background_tasks.add_task(deliverer, log.id)
