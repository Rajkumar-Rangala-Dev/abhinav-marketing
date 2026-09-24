"""Online payment: opening Checkout, verifying the result, handling webhooks.

Two independent things confirm a payment: the browser returning from Checkout,
and Razorpay's webhook. Either may arrive first, either may arrive twice, and the
browser one may never arrive at all if the customer closes the tab. So both
funnel into one idempotent `_mark_paid`, and the order only moves to placed once.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import ConflictError, NotFoundError, ValidationError
from app.core.logging import get_logger
from app.models import (
    Order,
    OrderStatus,
    Payment,
    PaymentMethod,
    PaymentStatus,
    User,
    WebhookEvent,
)
from app.schemas.order import RazorpayCheckoutParams
from app.services import order_service
from app.services.razorpay_gateway import PaymentGateway, get_gateway
from app.services.settings_service import get_store_settings

logger = get_logger(__name__)

#: How long an unpaid online order may hold stock before it is released.
PENDING_PAYMENT_TTL_MINUTES = 30

WEBHOOK_PAYMENT_CAPTURED = "payment.captured"
WEBHOOK_PAYMENT_FAILED = "payment.failed"
WEBHOOK_ORDER_PAID = "order.paid"
WEBHOOK_REFUND_PROCESSED = "refund.processed"
WEBHOOK_REFUND_FAILED = "refund.failed"

HANDLED_WEBHOOK_EVENTS = {
    WEBHOOK_PAYMENT_CAPTURED,
    WEBHOOK_PAYMENT_FAILED,
    WEBHOOK_ORDER_PAID,
    WEBHOOK_REFUND_PROCESSED,
    WEBHOOK_REFUND_FAILED,
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


# --- Opening Checkout ------------------------------------------------------


def create_checkout(
    db: Session,
    order: Order,
    user: User,
    *,
    gateway: PaymentGateway | None = None,
) -> RazorpayCheckoutParams:
    """Create (or reuse) a Razorpay order and return Checkout parameters.

    Reused deliberately: a customer who abandons Checkout and comes back should
    land on the same Razorpay order rather than accumulating orphans.
    """
    if order.payment_method != PaymentMethod.RAZORPAY:
        raise ValidationError(
            "This order is set to cash on delivery.", code="not_an_online_order"
        )

    if order.payment_status == PaymentStatus.PAID:
        raise ConflictError("This order has already been paid.", code="already_paid")

    if order.status not in {OrderStatus.PENDING_PAYMENT, OrderStatus.PAYMENT_FAILED}:
        raise ConflictError(
            "This order is not awaiting payment.", code="not_awaiting_payment"
        )

    provider = gateway or get_gateway()
    store = get_store_settings(db)

    existing = _reusable_payment(order)
    if existing is not None and existing.razorpay_order_id:
        razorpay_order_id = existing.razorpay_order_id
    else:
        gateway_order = provider.create_order(
            amount_paise=order.total_paise,
            receipt=order.order_number,
            notes={
                "order_number": order.order_number,
                "customer_email": user.email,
                "delivery_date": order.delivery_date.isoformat(),
            },
        )
        razorpay_order_id = gateway_order.id

        db.add(
            Payment(
                order_id=order.id,
                provider="razorpay",
                method=PaymentMethod.RAZORPAY,
                status=PaymentStatus.PENDING,
                amount_paise=order.total_paise,
                currency="INR",
                razorpay_order_id=razorpay_order_id,
                raw_payload=gateway_order.raw,
            )
        )
        db.flush()

    return RazorpayCheckoutParams(
        razorpay_order_id=razorpay_order_id,
        razorpay_key_id=settings.razorpay_key_id,
        amount_paise=order.total_paise,
        currency="INR",
        name=store.store_name,
        description=f"Order {order.order_number}",
        prefill_name=order.contact_name or user.name,
        prefill_email=user.email,
        prefill_contact=order.contact_phone or (user.phone or ""),
        notes={"order_number": order.order_number},
    )


def _reusable_payment(order: Order) -> Payment | None:
    """An outstanding Razorpay order we can point the customer back at."""
    for payment in sorted(order.payments, key=lambda p: p.id, reverse=True):
        if (
            payment.provider == "razorpay"
            and payment.status == PaymentStatus.PENDING
            and payment.razorpay_order_id
            and payment.razorpay_payment_id is None
        ):
            return payment
    return None


# --- Confirming a payment --------------------------------------------------


def _mark_paid(
    db: Session,
    order: Order,
    payment: Payment,
    *,
    payment_id: str,
    method_detail: str | None,
    signature: str | None,
    signature_verified: bool,
    raw: dict[str, Any] | None,
    source: str,
) -> Order:
    """Record a successful payment and place the order. Safe to call twice."""
    if payment.status == PaymentStatus.PAID and payment.razorpay_payment_id == payment_id:
        logger.info(
            "payment_already_recorded",
            extra={"order_number": order.order_number, "source": source},
        )
        return order

    payment.razorpay_payment_id = payment_id
    payment.status = PaymentStatus.PAID
    payment.payment_method_detail = method_detail
    payment.razorpay_signature = signature
    payment.signature_verified = signature_verified
    payment.paid_at = payment.paid_at or _now()
    if raw:
        payment.raw_payload = raw

    order.payment_status = PaymentStatus.PAID

    if order.status in {OrderStatus.PENDING_PAYMENT, OrderStatus.PAYMENT_FAILED}:
        order_service.apply_status(
            db,
            order,
            OrderStatus.PLACED,
            note="Payment received. We will confirm your order shortly.",
        )

    db.flush()
    logger.info(
        "payment_captured",
        extra={
            "order_number": order.order_number,
            "razorpay_payment_id": payment_id,
            "amount_paise": payment.amount_paise,
            "source": source,
        },
    )
    return order


def verify_checkout_payment(
    db: Session,
    user: User,
    *,
    razorpay_order_id: str,
    razorpay_payment_id: str,
    razorpay_signature: str,
    gateway: PaymentGateway | None = None,
) -> Order:
    """Handle the browser returning from Checkout.

    The signature proves the response came from Razorpay and was not tampered
    with. We still cross-check the amount, because a valid signature over a
    different order is not good enough.
    """
    provider = gateway or get_gateway()

    payment = db.scalar(
        select(Payment).where(Payment.razorpay_order_id == razorpay_order_id)
    )
    if payment is None:
        raise NotFoundError(
            "We could not match that payment to an order.", code="payment_not_found"
        )

    order = db.get(Order, payment.order_id)
    if order is None:
        raise NotFoundError("We could not find that order.", code="order_not_found")

    if order.user_id != user.id:
        # Do not confirm or deny the existence of someone else's payment.
        raise NotFoundError(
            "We could not match that payment to an order.", code="payment_not_found"
        )

    if not provider.verify_checkout_signature(
        order_id=razorpay_order_id,
        payment_id=razorpay_payment_id,
        signature=razorpay_signature,
    ):
        payment.status = PaymentStatus.FAILED
        payment.error_code = "signature_mismatch"
        payment.error_description = "The payment signature did not match."
        db.flush()
        logger.warning(
            "payment_signature_mismatch",
            extra={
                "order_number": order.order_number,
                "razorpay_order_id": razorpay_order_id,
            },
        )
        raise ValidationError(
            "We could not verify that payment. If money has left your account, "
            "it will be refunded automatically. Please contact the store.",
            code="signature_verification_failed",
        )

    gateway_payment = provider.fetch_payment(razorpay_payment_id)

    if gateway_payment.amount_paise != order.total_paise:
        logger.error(
            "payment_amount_mismatch",
            extra={
                "order_number": order.order_number,
                "expected_paise": order.total_paise,
                "received_paise": gateway_payment.amount_paise,
            },
        )
        raise ValidationError(
            "The paid amount does not match this order. Please contact the store.",
            code="payment_amount_mismatch",
        )

    if not gateway_payment.is_successful:
        return _mark_failed(
            db,
            order,
            payment,
            payment_id=razorpay_payment_id,
            error_code=gateway_payment.error_code,
            error_description=gateway_payment.error_description,
            source="checkout",
        )

    return _mark_paid(
        db,
        order,
        payment,
        payment_id=razorpay_payment_id,
        method_detail=gateway_payment.method,
        signature=razorpay_signature,
        signature_verified=True,
        raw=gateway_payment.raw,
        source="checkout",
    )


def _mark_failed(
    db: Session,
    order: Order,
    payment: Payment,
    *,
    payment_id: str | None,
    error_code: str | None,
    error_description: str | None,
    source: str,
) -> Order:
    """Record a failed attempt. The order keeps its stock so the customer can retry."""
    payment.razorpay_payment_id = payment_id or payment.razorpay_payment_id
    payment.status = PaymentStatus.FAILED
    payment.error_code = error_code
    payment.error_description = error_description
    db.flush()

    if order.status == OrderStatus.PENDING_PAYMENT:
        order_service.apply_status(
            db,
            order,
            OrderStatus.PAYMENT_FAILED,
            note=error_description or "The payment did not go through.",
        )

    logger.info(
        "payment_failed",
        extra={
            "order_number": order.order_number,
            "error_code": error_code,
            "source": source,
        },
    )
    return order


# --- Webhooks --------------------------------------------------------------


@dataclass
class WebhookResult:
    """Outcome of handling one webhook delivery.

    `email_log_ids` are queued but undelivered emails; the router hands them to
    background tasks once the transaction has committed.
    """

    outcome: str
    email_log_ids: list[int] = field(default_factory=list)


def handle_webhook(
    db: Session,
    *,
    body: bytes,
    signature: str,
    payload: dict[str, Any],
    gateway: PaymentGateway | None = None,
) -> WebhookResult:
    """Process a Razorpay webhook.

    Razorpay retries until it gets a 2xx, so this must be idempotent: the event
    id is recorded and a repeat delivery is acknowledged without reprocessing.
    """
    provider = gateway or get_gateway()
    email_log_ids: list[int] = []

    if not provider.verify_webhook_signature(body=body, signature=signature):
        logger.warning("webhook_signature_invalid")
        raise ValidationError(
            "Invalid webhook signature.", code="invalid_webhook_signature"
        )

    event_type = payload.get("event", "")
    event_id = _webhook_event_id(payload, signature)

    record = WebhookEvent(
        provider="razorpay",
        event_id=event_id,
        event_type=event_type,
        payload=payload,
        status="received",
    )
    db.add(record)
    try:
        db.flush()
    except IntegrityError:
        # Unique event id: Razorpay is retrying something we already handled.
        db.rollback()
        logger.info("webhook_duplicate_ignored", extra={"event_type": event_type})
        return WebhookResult("duplicate")

    if event_type not in HANDLED_WEBHOOK_EVENTS:
        record.status = "ignored"
        record.processed_at = _now()
        db.flush()
        return WebhookResult("ignored")

    try:
        outcome = _dispatch_webhook(db, event_type, payload, email_log_ids)
    except Exception as exc:  # noqa: BLE001 - recorded, then re-raised
        record.status = "failed"
        record.error = str(exc)[:2000]
        db.flush()
        raise

    record.status = "processed"
    record.processed_at = _now()
    db.flush()
    return WebhookResult(outcome, email_log_ids)


def _webhook_event_id(payload: dict[str, Any], signature: str) -> str:
    """A stable id for this delivery.

    Razorpay sends `x-razorpay-event-id`, but it is not in the body, so fall back
    to the payment/refund id plus event type, and finally to the signature.
    """
    entity = _entity_from_payload(payload)
    entity_id = entity.get("id") if entity else None
    event_type = payload.get("event", "unknown")

    if entity_id:
        return f"{event_type}:{entity_id}"
    return f"{event_type}:{signature[:64]}"


def _entity_from_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Pull the payment, order or refund entity out of a webhook body."""
    container = payload.get("payload") or {}
    for key in ("payment", "refund", "order"):
        entity = (container.get(key) or {}).get("entity")
        if entity:
            return entity
    return {}


def _dispatch_webhook(
    db: Session, event_type: str, payload: dict[str, Any], email_log_ids: list[int]
) -> str:
    entity = _entity_from_payload(payload)
    if not entity:
        return "no_entity"

    if event_type in {WEBHOOK_PAYMENT_CAPTURED, WEBHOOK_ORDER_PAID}:
        return _webhook_payment_captured(db, entity, payload, email_log_ids)
    if event_type == WEBHOOK_PAYMENT_FAILED:
        return _webhook_payment_failed(db, entity)
    if event_type in {WEBHOOK_REFUND_PROCESSED, WEBHOOK_REFUND_FAILED}:
        return _webhook_refund(db, event_type, entity)
    return "ignored"


def _find_payment_for_entity(db: Session, entity: dict[str, Any]) -> Payment | None:
    razorpay_order_id = entity.get("order_id") or entity.get("id")
    if razorpay_order_id:
        payment = db.scalar(
            select(Payment).where(Payment.razorpay_order_id == razorpay_order_id)
        )
        if payment is not None:
            return payment

    payment_id = entity.get("payment_id") or entity.get("id")
    if payment_id:
        return db.scalar(select(Payment).where(Payment.razorpay_payment_id == payment_id))
    return None


def _webhook_payment_captured(
    db: Session,
    entity: dict[str, Any],
    payload: dict[str, Any],
    email_log_ids: list[int],
) -> str:
    payment = _find_payment_for_entity(db, entity)
    if payment is None:
        logger.warning("webhook_payment_unmatched", extra={"entity_id": entity.get("id")})
        return "unmatched"

    order = db.get(Order, payment.order_id)
    if order is None:
        return "unmatched"

    amount = int(entity.get("amount", 0))
    if amount and amount != order.total_paise:
        logger.error(
            "webhook_amount_mismatch",
            extra={
                "order_number": order.order_number,
                "expected_paise": order.total_paise,
                "received_paise": amount,
            },
        )
        return "amount_mismatch"

    payment_id = entity.get("id") if entity.get("order_id") else entity.get("payment_id")
    if not payment_id:
        return "no_payment_id"

    _mark_paid(
        db,
        order,
        payment,
        payment_id=str(payment_id),
        method_detail=entity.get("method"),
        signature=None,
        # The webhook is authenticated by its own signature over the whole body.
        signature_verified=True,
        raw=payload,
        source="webhook",
    )

    # The customer may have closed the tab, so this is often the only chance to
    # send the confirmation. The idempotency key stops a duplicate if the browser
    # confirms as well.
    from app.services import notifications

    customer = db.get(User, order.user_id)
    if customer is not None:
        queued = notifications.send_order_confirmation(db, order, customer)
        if queued is not None:
            email_log_ids.append(queued.id)

    return "paid"


def _webhook_payment_failed(db: Session, entity: dict[str, Any]) -> str:
    payment = _find_payment_for_entity(db, entity)
    if payment is None:
        return "unmatched"

    order = db.get(Order, payment.order_id)
    if order is None:
        return "unmatched"

    if payment.status == PaymentStatus.PAID:
        # A later failure notice must never undo a captured payment.
        logger.info(
            "webhook_failure_after_capture_ignored",
            extra={"order_number": order.order_number},
        )
        return "already_paid"

    _mark_failed(
        db,
        order,
        payment,
        payment_id=entity.get("id"),
        error_code=entity.get("error_code"),
        error_description=entity.get("error_description"),
        source="webhook",
    )
    return "failed"


def _webhook_refund(db: Session, event_type: str, entity: dict[str, Any]) -> str:
    payment_id = entity.get("payment_id")
    if not payment_id:
        return "no_payment_id"

    payment = db.scalar(select(Payment).where(Payment.razorpay_payment_id == payment_id))
    if payment is None:
        return "unmatched"

    order = db.get(Order, payment.order_id)
    if order is None:
        return "unmatched"

    amount = int(entity.get("amount", 0))

    if event_type == WEBHOOK_REFUND_FAILED:
        payment.refund_status = "failed"
        payment.refund_failure_reason = "Razorpay reported the refund as failed."
        db.flush()
        logger.error("refund_failed", extra={"order_number": order.order_number})
        return "refund_failed"

    payment.refund_id = entity.get("id") or payment.refund_id
    payment.refund_status = "processed"
    payment.refunded_paise = max(payment.refunded_paise, amount)
    payment.refunded_at = payment.refunded_at or _now()
    payment.status = PaymentStatus.REFUNDED

    order.refunded_paise = min(max(order.refunded_paise, amount), order.total_paise)
    order.payment_status = PaymentStatus.REFUNDED
    db.flush()

    logger.info(
        "refund_processed",
        extra={"order_number": order.order_number, "amount_paise": amount},
    )
    return "refunded"


# --- Housekeeping ----------------------------------------------------------


def expire_pending_payments(
    db: Session, *, older_than_minutes: int = PENDING_PAYMENT_TTL_MINUTES
) -> list[str]:
    """Release stock held by online orders that were never paid for.

    Run on a schedule. Without this, a customer who opens Checkout and walks away
    keeps items off the shelf indefinitely.
    """
    cutoff = _now() - timedelta(minutes=older_than_minutes)

    stale = db.scalars(
        select(Order).where(
            Order.status.in_([OrderStatus.PENDING_PAYMENT, OrderStatus.PAYMENT_FAILED]),
            Order.created_at < cutoff,
        )
    ).all()

    expired: list[str] = []
    for order in stale:
        order_service.restore_stock(db, order, reason="payment_abandoned")
        order.cancellation_reason = "Payment was not completed in time."
        order_service.apply_status(
            db,
            order,
            OrderStatus.CANCELLED,
            note="Cancelled automatically because the payment was not completed.",
        )
        expired.append(order.order_number)

    if expired:
        logger.info("pending_payments_expired", extra={"order_numbers": expired})
    return expired
