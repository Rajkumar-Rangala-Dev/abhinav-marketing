"""Razorpay, behind a port.

Everything that talks to Razorpay goes through `PaymentGateway`, so the order and
refund logic can be tested exhaustively against `FakeGateway` without a network
call or a live key. `RazorpayGateway` is the real adapter.

Amounts are integer paise throughout, which is also Razorpay's own unit.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Protocol

from app.core.config import settings
from app.core.errors import ExternalServiceError
from app.core.logging import get_logger
from app.core.security import verify_hmac_sha256

logger = get_logger(__name__)


@dataclass(frozen=True)
class GatewayOrder:
    """A Razorpay order: the thing Checkout is opened against."""

    id: str
    amount_paise: int
    currency: str
    status: str
    receipt: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class GatewayPayment:
    """A payment as Razorpay sees it."""

    id: str
    order_id: str | None
    amount_paise: int
    currency: str
    status: str
    method: str | None = None
    email: str | None = None
    contact: str | None = None
    error_code: str | None = None
    error_description: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def is_successful(self) -> bool:
        return self.status in {"captured", "authorized"}


@dataclass(frozen=True)
class GatewayRefund:
    id: str
    payment_id: str
    amount_paise: int
    status: str
    raw: dict[str, Any] = field(default_factory=dict)


class PaymentGateway(Protocol):
    def create_order(
        self, *, amount_paise: int, receipt: str, notes: dict[str, str]
    ) -> GatewayOrder: ...

    def fetch_payment(self, payment_id: str) -> GatewayPayment: ...

    def verify_checkout_signature(
        self, *, order_id: str, payment_id: str, signature: str
    ) -> bool: ...

    def verify_webhook_signature(self, *, body: bytes, signature: str) -> bool: ...

    def refund(
        self, *, payment_id: str, amount_paise: int, notes: dict[str, str]
    ) -> GatewayRefund: ...


# --- Real adapter ----------------------------------------------------------


class RazorpayGateway:
    """Adapter over the official razorpay SDK."""

    def __init__(self, key_id: str, key_secret: str, webhook_secret: str = "") -> None:
        import razorpay

        self._key_id = key_id
        self._key_secret = key_secret
        self._webhook_secret = webhook_secret
        self._client = razorpay.Client(auth=(key_id, key_secret))

    def create_order(
        self, *, amount_paise: int, receipt: str, notes: dict[str, str]
    ) -> GatewayOrder:
        try:
            payload = self._client.order.create(
                {
                    "amount": amount_paise,
                    "currency": "INR",
                    "receipt": receipt,
                    "notes": notes,
                    # Capture automatically: we are not doing delayed capture, so
                    # an authorised payment should settle without a second call.
                    "payment_capture": 1,
                }
            )
        except Exception as exc:  # the SDK raises several unrelated types
            logger.error("razorpay_order_create_failed", extra={"error": str(exc)})
            raise ExternalServiceError(
                "We could not start the payment. Please try again, or choose cash on delivery.",
                code="payment_gateway_error",
            ) from exc

        return GatewayOrder(
            id=payload["id"],
            amount_paise=int(payload["amount"]),
            currency=payload.get("currency", "INR"),
            status=payload.get("status", "created"),
            receipt=payload.get("receipt"),
            raw=payload,
        )

    def fetch_payment(self, payment_id: str) -> GatewayPayment:
        try:
            payload = self._client.payment.fetch(payment_id)
        except Exception as exc:
            logger.error(
                "razorpay_payment_fetch_failed",
                extra={"payment_id": payment_id, "error": str(exc)},
            )
            raise ExternalServiceError(
                "We could not confirm the payment with Razorpay. Please try again.",
                code="payment_gateway_error",
            ) from exc

        return _to_payment(payload)

    def verify_checkout_signature(
        self, *, order_id: str, payment_id: str, signature: str
    ) -> bool:
        # Razorpay signs "<order_id>|<payment_id>" with the API key secret.
        message = f"{order_id}|{payment_id}".encode()
        return verify_hmac_sha256(message, signature, self._key_secret)

    def verify_webhook_signature(self, *, body: bytes, signature: str) -> bool:
        # The webhook is signed with the webhook secret, not the API secret, and
        # over the exact raw bytes of the body.
        return verify_hmac_sha256(body, signature, self._webhook_secret)

    def refund(
        self, *, payment_id: str, amount_paise: int, notes: dict[str, str]
    ) -> GatewayRefund:
        try:
            payload = self._client.payment.refund(
                payment_id,
                {"amount": amount_paise, "speed": "normal", "notes": notes},
            )
        except Exception as exc:
            logger.error(
                "razorpay_refund_failed",
                extra={"payment_id": payment_id, "error": str(exc)},
            )
            raise ExternalServiceError(
                "The refund could not be started with Razorpay. Please retry it.",
                code="refund_gateway_error",
            ) from exc

        return GatewayRefund(
            id=payload["id"],
            payment_id=payment_id,
            amount_paise=int(payload.get("amount", amount_paise)),
            status=payload.get("status", "pending"),
            raw=payload,
        )


def _to_payment(payload: dict[str, Any]) -> GatewayPayment:
    return GatewayPayment(
        id=payload["id"],
        order_id=payload.get("order_id"),
        amount_paise=int(payload.get("amount", 0)),
        currency=payload.get("currency", "INR"),
        status=payload.get("status", "created"),
        method=payload.get("method"),
        email=payload.get("email"),
        contact=payload.get("contact"),
        error_code=payload.get("error_code"),
        error_description=payload.get("error_description"),
        raw=payload,
    )


# --- Test double -----------------------------------------------------------


class FakeGateway:
    """In-memory gateway for tests and for local development without keys.

    Signatures are accepted when they equal `"valid-signature"`, which keeps the
    tests readable while still exercising both the accept and reject branches.
    """

    VALID_SIGNATURE = "valid-signature"

    def __init__(self, *, fail_create: bool = False, fail_refund: bool = False) -> None:
        self.fail_create = fail_create
        self.fail_refund = fail_refund
        self.orders: dict[str, GatewayOrder] = {}
        self.payments: dict[str, GatewayPayment] = {}
        self.refunds: list[GatewayRefund] = []
        self._counter = 0

    def _next(self, prefix: str) -> str:
        self._counter += 1
        return f"{prefix}_{self._counter:012d}"

    def create_order(
        self, *, amount_paise: int, receipt: str, notes: dict[str, str]
    ) -> GatewayOrder:
        if self.fail_create:
            raise ExternalServiceError(
                "We could not start the payment. Please try again, or choose cash on delivery.",
                code="payment_gateway_error",
            )
        order = GatewayOrder(
            id=self._next("order"),
            amount_paise=amount_paise,
            currency="INR",
            status="created",
            receipt=receipt,
            raw={"notes": notes},
        )
        self.orders[order.id] = order
        return order

    def add_payment(
        self,
        *,
        order_id: str,
        amount_paise: int,
        status: str = "captured",
        method: str = "upi",
        error_code: str | None = None,
        error_description: str | None = None,
    ) -> GatewayPayment:
        """Simulate the customer paying (or failing to)."""
        payment = GatewayPayment(
            id=self._next("pay"),
            order_id=order_id,
            amount_paise=amount_paise,
            currency="INR",
            status=status,
            method=method,
            error_code=error_code,
            error_description=error_description,
            raw={},
        )
        self.payments[payment.id] = payment
        return payment

    def fetch_payment(self, payment_id: str) -> GatewayPayment:
        payment = self.payments.get(payment_id)
        if payment is None:
            raise ExternalServiceError(
                "We could not confirm the payment with Razorpay. Please try again.",
                code="payment_gateway_error",
            )
        return payment

    def verify_checkout_signature(
        self, *, order_id: str, payment_id: str, signature: str
    ) -> bool:
        return signature == self.VALID_SIGNATURE

    def verify_webhook_signature(self, *, body: bytes, signature: str) -> bool:
        return signature == self.VALID_SIGNATURE

    def refund(
        self, *, payment_id: str, amount_paise: int, notes: dict[str, str]
    ) -> GatewayRefund:
        if self.fail_refund:
            raise ExternalServiceError(
                "The refund could not be started with Razorpay. Please retry it.",
                code="refund_gateway_error",
            )
        refund = GatewayRefund(
            id=self._next("rfnd"),
            payment_id=payment_id,
            amount_paise=amount_paise,
            status="processed",
            raw={"notes": notes},
        )
        self.refunds.append(refund)
        return refund


class UnconfiguredGateway:
    """Stands in when no keys are set, so the app boots and says why clearly."""

    _MESSAGE = (
        "Online payment is not set up yet. Please choose cash on delivery, "
        "or contact the store."
    )

    def _fail(self):
        raise ExternalServiceError(self._MESSAGE, code="payments_not_configured")

    def create_order(self, **_kwargs) -> GatewayOrder:
        self._fail()

    def fetch_payment(self, _payment_id: str) -> GatewayPayment:
        self._fail()

    def verify_checkout_signature(self, **_kwargs) -> bool:
        return False

    def verify_webhook_signature(self, **_kwargs) -> bool:
        return False

    def refund(self, **_kwargs) -> GatewayRefund:
        self._fail()


@lru_cache
def get_gateway() -> PaymentGateway:
    if settings.razorpay_configured:
        return RazorpayGateway(
            settings.razorpay_key_id,
            settings.razorpay_key_secret,
            settings.razorpay_webhook_secret,
        )
    logger.warning("razorpay_not_configured_online_payment_disabled")
    return UnconfiguredGateway()
