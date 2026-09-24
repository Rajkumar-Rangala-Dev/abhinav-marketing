"""Online payment: Checkout, signature verification, webhooks, expiry.

The awkward cases are the ones that matter here: a tampered signature, a webhook
that arrives twice, a webhook that arrives *before* the browser confirms, and a
customer who opens Checkout then walks away.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import (
    Address,
    Order,
    OrderStatus,
    Payment,
    PaymentStatus,
    Product,
    ProductVariant,
    StoreSettings,
    Unit,
    User,
    WebhookEvent,
)
from app.services import payment_service
from app.services.pricing import available_slots
from app.services.razorpay_gateway import FakeGateway
from tests.test_auth import auth_header

ORDERS = "/api/v1/orders"
CART = "/api/v1/cart"
VERIFY = "/api/v1/payments/razorpay/verify"
CREATE = "/api/v1/payments/razorpay/order"
WEBHOOK = "/api/v1/webhooks/razorpay"


@pytest.fixture
def pack(db: Session, product: Product) -> ProductVariant:
    variant = ProductVariant(
        product_id=product.id, label="1 kg", sku="PAY-1KG", unit=Unit.KILOGRAM,
        unit_value=1, price_paise=25000, stock_qty=20,
    )
    db.add(variant)
    db.flush()
    return variant


@pytest.fixture
def slot_value(store_settings: StoreSettings) -> str:
    return available_slots(store_settings)[0].value


@pytest.fixture
def prepaid_order(
    client: TestClient,
    customer: User,
    pack: ProductVariant,
    address: Address,
    slot_value: str,
) -> dict:
    """An order awaiting online payment, with its Checkout parameters."""
    headers = auth_header(customer)
    client.post(f"{CART}/items", json={"variant_id": pack.id, "qty": 2}, headers=headers)
    response = client.post(
        ORDERS,
        json={
            "address_id": address.id,
            "delivery_slot": slot_value,
            "payment_method": "razorpay",
        },
        headers=headers,
    )
    assert response.status_code == 201
    return response.json()


def webhook_body(
    event: str,
    *,
    razorpay_order_id: str | None = None,
    payment_id: str = "pay_test_001",
    amount_paise: int = 52000,
    method: str = "upi",
    error_code: str | None = None,
    error_description: str | None = None,
) -> dict:
    entity: dict = {
        "id": payment_id,
        "amount": amount_paise,
        "currency": "INR",
        "status": "captured" if event == "payment.captured" else "failed",
        "method": method,
    }
    if razorpay_order_id:
        entity["order_id"] = razorpay_order_id
    if error_code:
        entity["error_code"] = error_code
        entity["error_description"] = error_description

    return {"event": event, "payload": {"payment": {"entity": entity}}}


def post_webhook(client: TestClient, payload: dict, *, signature: str | None = None):
    """Send a webhook with a raw body, since the signature covers exact bytes."""
    body = json.dumps(payload)
    return client.post(
        WEBHOOK,
        content=body,
        headers={
            "Content-Type": "application/json",
            "X-Razorpay-Signature": signature or FakeGateway.VALID_SIGNATURE,
        },
    )


class TestPlacingAPrepaidOrder:
    def test_order_awaits_payment(self, prepaid_order: dict) -> None:
        assert prepaid_order["requires_payment"] is True
        assert prepaid_order["order"]["status"] == "pending_payment"
        assert prepaid_order["order"]["payment_status"] == "pending"

    def test_returns_checkout_parameters(self, prepaid_order: dict) -> None:
        payment = prepaid_order["payment"]

        assert payment["razorpay_order_id"].startswith("order_")
        assert payment["amount_paise"] == 52000
        assert payment["currency"] == "INR"
        assert payment["description"] == f"Order {prepaid_order['order']['order_number']}"
        assert payment["notes"]["order_number"] == prepaid_order["order"]["order_number"]

    def test_prefills_the_customers_details(
        self, prepaid_order: dict, customer: User
    ) -> None:
        payment = prepaid_order["payment"]

        assert payment["prefill_email"] == customer.email
        assert payment["prefill_contact"] == "+919876543210"

    def test_holds_the_stock_while_payment_is_pending(
        self, prepaid_order: dict, pack: ProductVariant, db: Session
    ) -> None:
        """Otherwise the customer loses their items mid-payment."""
        db.refresh(pack)
        assert pack.stock_qty == 18

    def test_records_a_pending_payment_row(
        self, prepaid_order: dict, db: Session
    ) -> None:
        payment = db.query(Payment).one()

        assert payment.status == PaymentStatus.PENDING
        assert payment.amount_paise == 52000
        assert payment.razorpay_payment_id is None

    def test_timeline_says_awaiting_payment(self, prepaid_order: dict) -> None:
        timeline = prepaid_order["order"]["timeline"]

        assert timeline[0]["status"] == "pending_payment"

    def test_gateway_failure_is_reported_kindly(
        self,
        db: Session,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
        static_geocoder,
    ) -> None:
        from app.core.db import get_db
        from app.core.deps import gateway_provider, geocoder_provider
        from app.main import create_app

        app = create_app()
        app.dependency_overrides[get_db] = lambda: db
        app.dependency_overrides[geocoder_provider] = lambda: static_geocoder
        app.dependency_overrides[gateway_provider] = lambda: FakeGateway(fail_create=True)

        with TestClient(app, raise_server_exceptions=False) as broken:
            headers = auth_header(customer)
            broken.post(
                f"{CART}/items", json={"variant_id": pack.id, "qty": 2}, headers=headers
            )
            response = broken.post(
                ORDERS,
                json={
                    "address_id": address.id,
                    "delivery_slot": slot_value,
                    "payment_method": "razorpay",
                },
                headers=headers,
            )

        assert response.status_code == 502
        assert response.json()["error"]["code"] == "payment_gateway_error"
        assert "cash on delivery" in response.json()["error"]["message"]


class TestVerifyCheckoutPayment:
    def _pay(
        self, fake_gateway: FakeGateway, prepaid_order: dict, **overrides
    ):
        return fake_gateway.add_payment(
            order_id=prepaid_order["payment"]["razorpay_order_id"],
            amount_paise=overrides.pop("amount_paise", 52000),
            **overrides,
        )

    def test_confirms_the_order(
        self,
        client: TestClient,
        customer: User,
        prepaid_order: dict,
        fake_gateway: FakeGateway,
    ) -> None:
        payment = self._pay(fake_gateway, prepaid_order)

        response = client.post(
            VERIFY,
            json={
                "razorpay_order_id": prepaid_order["payment"]["razorpay_order_id"],
                "razorpay_payment_id": payment.id,
                "razorpay_signature": FakeGateway.VALID_SIGNATURE,
            },
            headers=auth_header(customer),
        )

        assert response.status_code == 200
        order = response.json()["order"]
        assert order["status"] == "placed"
        assert order["payment_status"] == "paid"
        assert "confirmed" in response.json()["message"]

    def test_records_the_payment_details(
        self,
        client: TestClient,
        customer: User,
        prepaid_order: dict,
        fake_gateway: FakeGateway,
        db: Session,
    ) -> None:
        payment = self._pay(fake_gateway, prepaid_order, method="card")

        client.post(
            VERIFY,
            json={
                "razorpay_order_id": prepaid_order["payment"]["razorpay_order_id"],
                "razorpay_payment_id": payment.id,
                "razorpay_signature": FakeGateway.VALID_SIGNATURE,
            },
            headers=auth_header(customer),
        )

        stored = db.query(Payment).one()
        assert stored.status == PaymentStatus.PAID
        assert stored.razorpay_payment_id == payment.id
        assert stored.signature_verified is True
        assert stored.payment_method_detail == "card"
        assert stored.paid_at is not None

    def test_adds_a_placed_event_to_the_timeline(
        self,
        client: TestClient,
        customer: User,
        prepaid_order: dict,
        fake_gateway: FakeGateway,
    ) -> None:
        payment = self._pay(fake_gateway, prepaid_order)

        body = client.post(
            VERIFY,
            json={
                "razorpay_order_id": prepaid_order["payment"]["razorpay_order_id"],
                "razorpay_payment_id": payment.id,
                "razorpay_signature": FakeGateway.VALID_SIGNATURE,
            },
            headers=auth_header(customer),
        ).json()

        assert [event["status"] for event in body["order"]["timeline"]] == [
            "pending_payment",
            "placed",
        ]

    def test_rejects_a_tampered_signature(
        self,
        client: TestClient,
        customer: User,
        prepaid_order: dict,
        fake_gateway: FakeGateway,
        db: Session,
    ) -> None:
        payment = self._pay(fake_gateway, prepaid_order)

        response = client.post(
            VERIFY,
            json={
                "razorpay_order_id": prepaid_order["payment"]["razorpay_order_id"],
                "razorpay_payment_id": payment.id,
                "razorpay_signature": "forged-signature",
            },
            headers=auth_header(customer),
        )

        assert response.status_code == 422
        assert response.json()["error"]["code"] == "signature_verification_failed"

        order = db.query(Order).one()
        assert order.status == OrderStatus.PENDING_PAYMENT
        assert order.payment_status != PaymentStatus.PAID

    def test_rejects_an_amount_mismatch(
        self,
        client: TestClient,
        customer: User,
        prepaid_order: dict,
        fake_gateway: FakeGateway,
        db: Session,
    ) -> None:
        """A valid signature over the wrong amount must not confirm the order."""
        payment = self._pay(fake_gateway, prepaid_order, amount_paise=100)

        response = client.post(
            VERIFY,
            json={
                "razorpay_order_id": prepaid_order["payment"]["razorpay_order_id"],
                "razorpay_payment_id": payment.id,
                "razorpay_signature": FakeGateway.VALID_SIGNATURE,
            },
            headers=auth_header(customer),
        )

        assert response.status_code == 422
        assert response.json()["error"]["code"] == "payment_amount_mismatch"
        assert db.query(Order).one().payment_status != PaymentStatus.PAID

    def test_records_a_failed_payment(
        self,
        client: TestClient,
        customer: User,
        prepaid_order: dict,
        fake_gateway: FakeGateway,
    ) -> None:
        payment = self._pay(
            fake_gateway,
            prepaid_order,
            status="failed",
            error_code="BAD_REQUEST_ERROR",
            error_description="Your payment was declined by the bank.",
        )

        response = client.post(
            VERIFY,
            json={
                "razorpay_order_id": prepaid_order["payment"]["razorpay_order_id"],
                "razorpay_payment_id": payment.id,
                "razorpay_signature": FakeGateway.VALID_SIGNATURE,
            },
            headers=auth_header(customer),
        )

        assert response.status_code == 200
        assert response.json()["order"]["status"] == "payment_failed"
        assert "did not go through" in response.json()["message"]

    def test_verifying_twice_is_harmless(
        self,
        client: TestClient,
        customer: User,
        prepaid_order: dict,
        fake_gateway: FakeGateway,
        db: Session,
    ) -> None:
        payment = self._pay(fake_gateway, prepaid_order)
        body = {
            "razorpay_order_id": prepaid_order["payment"]["razorpay_order_id"],
            "razorpay_payment_id": payment.id,
            "razorpay_signature": FakeGateway.VALID_SIGNATURE,
        }
        headers = auth_header(customer)

        client.post(VERIFY, json=body, headers=headers)
        second = client.post(VERIFY, json=body, headers=headers)

        assert second.status_code == 200
        order = db.query(Order).one()
        assert order.status == OrderStatus.PLACED
        # Exactly one "placed" event, not two.
        assert [e.to_status for e in order.status_events].count(OrderStatus.PLACED) == 1

    def test_unknown_razorpay_order_is_404(
        self, client: TestClient, customer: User
    ) -> None:
        response = client.post(
            VERIFY,
            json={
                "razorpay_order_id": "order_does_not_exist",
                "razorpay_payment_id": "pay_x",
                "razorpay_signature": FakeGateway.VALID_SIGNATURE,
            },
            headers=auth_header(customer),
        )

        assert response.status_code == 404
        assert response.json()["error"]["code"] == "payment_not_found"

    def test_cannot_confirm_someone_elses_payment(
        self,
        client: TestClient,
        other_customer: User,
        prepaid_order: dict,
        fake_gateway: FakeGateway,
    ) -> None:
        payment = self._pay(fake_gateway, prepaid_order)

        response = client.post(
            VERIFY,
            json={
                "razorpay_order_id": prepaid_order["payment"]["razorpay_order_id"],
                "razorpay_payment_id": payment.id,
                "razorpay_signature": FakeGateway.VALID_SIGNATURE,
            },
            headers=auth_header(other_customer),
        )

        assert response.status_code == 404
        assert response.json()["error"]["code"] == "payment_not_found"

    def test_requires_authentication(self, client: TestClient, prepaid_order: dict) -> None:
        response = client.post(
            VERIFY,
            json={
                "razorpay_order_id": prepaid_order["payment"]["razorpay_order_id"],
                "razorpay_payment_id": "pay_x",
                "razorpay_signature": FakeGateway.VALID_SIGNATURE,
            },
        )

        assert response.status_code == 401


class TestReopeningCheckout:
    def test_reuses_the_same_razorpay_order(
        self, client: TestClient, customer: User, prepaid_order: dict
    ) -> None:
        response = client.post(
            CREATE,
            json={"order_number": prepaid_order["order"]["order_number"]},
            headers=auth_header(customer),
        )

        assert response.status_code == 200
        assert (
            response.json()["razorpay_order_id"]
            == prepaid_order["payment"]["razorpay_order_id"]
        )

    def test_refuses_once_paid(
        self,
        client: TestClient,
        customer: User,
        prepaid_order: dict,
        fake_gateway: FakeGateway,
    ) -> None:
        payment = fake_gateway.add_payment(
            order_id=prepaid_order["payment"]["razorpay_order_id"], amount_paise=52000
        )
        headers = auth_header(customer)
        client.post(
            VERIFY,
            json={
                "razorpay_order_id": prepaid_order["payment"]["razorpay_order_id"],
                "razorpay_payment_id": payment.id,
                "razorpay_signature": FakeGateway.VALID_SIGNATURE,
            },
            headers=headers,
        )

        response = client.post(
            CREATE, json={"order_number": prepaid_order["order"]["order_number"]}, headers=headers
        )

        assert response.status_code == 409
        assert response.json()["error"]["code"] == "already_paid"

    def test_refuses_for_a_cod_order(
        self,
        client: TestClient,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        headers = auth_header(customer)
        client.post(f"{CART}/items", json={"variant_id": pack.id, "qty": 2}, headers=headers)
        cod = client.post(
            ORDERS,
            json={
                "address_id": address.id,
                "delivery_slot": slot_value,
                "payment_method": "cod",
            },
            headers=headers,
        ).json()

        response = client.post(
            CREATE, json={"order_number": cod["order"]["order_number"]}, headers=headers
        )

        assert response.status_code == 422
        assert response.json()["error"]["code"] == "not_an_online_order"


class TestWebhook:
    def test_confirms_the_order(
        self, client: TestClient, prepaid_order: dict, db: Session
    ) -> None:
        payload = webhook_body(
            "payment.captured",
            razorpay_order_id=prepaid_order["payment"]["razorpay_order_id"],
        )

        response = post_webhook(client, payload)

        assert response.status_code == 200
        assert response.json()["status"] == "paid"

        order = db.query(Order).one()
        assert order.status == OrderStatus.PLACED
        assert order.payment_status == PaymentStatus.PAID

    def test_rejects_a_bad_signature(
        self, client: TestClient, prepaid_order: dict, db: Session
    ) -> None:
        payload = webhook_body(
            "payment.captured",
            razorpay_order_id=prepaid_order["payment"]["razorpay_order_id"],
        )

        response = post_webhook(client, payload, signature="forged")

        assert response.status_code == 422
        assert response.json()["error"]["code"] == "invalid_webhook_signature"
        assert db.query(Order).one().payment_status == PaymentStatus.PENDING

    def test_missing_signature_is_rejected(
        self, client: TestClient, prepaid_order: dict
    ) -> None:
        response = client.post(
            WEBHOOK,
            content=json.dumps(webhook_body("payment.captured")),
            headers={"Content-Type": "application/json"},
        )

        assert response.status_code == 422

    def test_repeat_delivery_is_acknowledged_not_reprocessed(
        self, client: TestClient, prepaid_order: dict, db: Session
    ) -> None:
        payload = webhook_body(
            "payment.captured",
            razorpay_order_id=prepaid_order["payment"]["razorpay_order_id"],
        )

        first = post_webhook(client, payload)
        second = post_webhook(client, payload)

        assert first.json()["status"] == "paid"
        assert second.json()["status"] == "duplicate"

        order = db.query(Order).one()
        assert [e.to_status for e in order.status_events].count(OrderStatus.PLACED) == 1

    def test_webhook_arriving_before_the_browser_confirms(
        self,
        client: TestClient,
        customer: User,
        prepaid_order: dict,
        fake_gateway: FakeGateway,
        db: Session,
    ) -> None:
        """The customer closed the tab; the webhook still confirms the order."""
        razorpay_order_id = prepaid_order["payment"]["razorpay_order_id"]
        gateway_payment = fake_gateway.add_payment(
            order_id=razorpay_order_id, amount_paise=52000
        )

        post_webhook(
            client,
            webhook_body(
                "payment.captured",
                razorpay_order_id=razorpay_order_id,
                payment_id=gateway_payment.id,
            ),
        )

        # ...and the browser call that arrives late is harmless.
        late = client.post(
            VERIFY,
            json={
                "razorpay_order_id": razorpay_order_id,
                "razorpay_payment_id": gateway_payment.id,
                "razorpay_signature": FakeGateway.VALID_SIGNATURE,
            },
            headers=auth_header(customer),
        )

        assert late.status_code == 200
        order = db.query(Order).one()
        assert order.status == OrderStatus.PLACED
        assert [e.to_status for e in order.status_events].count(OrderStatus.PLACED) == 1

    def test_amount_mismatch_is_refused(
        self, client: TestClient, prepaid_order: dict, db: Session
    ) -> None:
        payload = webhook_body(
            "payment.captured",
            razorpay_order_id=prepaid_order["payment"]["razorpay_order_id"],
            amount_paise=100,
        )

        response = post_webhook(client, payload)

        assert response.json()["status"] == "amount_mismatch"
        assert db.query(Order).one().payment_status == PaymentStatus.PENDING

    def test_payment_failed_event(
        self, client: TestClient, prepaid_order: dict, db: Session
    ) -> None:
        payload = webhook_body(
            "payment.failed",
            razorpay_order_id=prepaid_order["payment"]["razorpay_order_id"],
            error_code="GATEWAY_ERROR",
            error_description="The bank declined the payment.",
        )

        response = post_webhook(client, payload)

        assert response.json()["status"] == "failed"
        order = db.query(Order).one()
        assert order.status == OrderStatus.PAYMENT_FAILED

    def test_a_late_failure_never_undoes_a_capture(
        self, client: TestClient, prepaid_order: dict, db: Session
    ) -> None:
        razorpay_order_id = prepaid_order["payment"]["razorpay_order_id"]
        post_webhook(
            client,
            webhook_body(
                "payment.captured", razorpay_order_id=razorpay_order_id, payment_id="pay_ok"
            ),
        )

        response = post_webhook(
            client,
            webhook_body(
                "payment.failed", razorpay_order_id=razorpay_order_id, payment_id="pay_late"
            ),
        )

        assert response.json()["status"] == "already_paid"
        order = db.query(Order).one()
        assert order.payment_status == PaymentStatus.PAID
        assert order.status == OrderStatus.PLACED

    def test_unrelated_events_are_ignored(
        self, client: TestClient, prepaid_order: dict
    ) -> None:
        payload = {
            "event": "subscription.charged",
            "payload": {"payment": {"entity": {"id": "pay_zzz", "amount": 100}}},
        }

        response = post_webhook(client, payload)

        assert response.json()["status"] == "ignored"

    def test_unmatched_payment_is_reported_not_crashed(
        self, client: TestClient, prepaid_order: dict
    ) -> None:
        payload = webhook_body("payment.captured", razorpay_order_id="order_unknown")

        response = post_webhook(client, payload)

        assert response.status_code == 200
        assert response.json()["status"] == "unmatched"

    def test_malformed_body_is_rejected(self, client: TestClient) -> None:
        response = client.post(
            WEBHOOK,
            content="this is not json",
            headers={
                "Content-Type": "application/json",
                "X-Razorpay-Signature": FakeGateway.VALID_SIGNATURE,
            },
        )

        assert response.status_code == 422
        assert response.json()["error"]["code"] == "invalid_webhook_body"

    def test_events_are_recorded_for_reconciliation(
        self, client: TestClient, prepaid_order: dict, db: Session
    ) -> None:
        post_webhook(
            client,
            webhook_body(
                "payment.captured",
                razorpay_order_id=prepaid_order["payment"]["razorpay_order_id"],
            ),
        )

        event = db.query(WebhookEvent).one()
        assert event.event_type == "payment.captured"
        assert event.status == "processed"
        assert event.processed_at is not None

    def test_refund_processed_event(
        self, client: TestClient, prepaid_order: dict, db: Session
    ) -> None:
        razorpay_order_id = prepaid_order["payment"]["razorpay_order_id"]
        post_webhook(
            client,
            webhook_body(
                "payment.captured", razorpay_order_id=razorpay_order_id, payment_id="pay_ref"
            ),
        )

        refund_payload = {
            "event": "refund.processed",
            "payload": {
                "refund": {
                    "entity": {
                        "id": "rfnd_001",
                        "payment_id": "pay_ref",
                        "amount": 52000,
                        "status": "processed",
                    }
                }
            },
        }
        response = post_webhook(client, refund_payload)

        assert response.json()["status"] == "refunded"
        order = db.query(Order).one()
        assert order.payment_status == PaymentStatus.REFUNDED
        assert order.refunded_paise == 52000


class TestExpiringAbandonedPayments:
    def test_releases_stock_after_the_deadline(
        self, db: Session, prepaid_order: dict, pack: ProductVariant
    ) -> None:
        db.refresh(pack)
        assert pack.stock_qty == 18

        order = db.query(Order).one()
        order.created_at = datetime.now(timezone.utc) - timedelta(hours=2)
        db.flush()

        expired = payment_service.expire_pending_payments(db)

        assert expired == [order.order_number]
        db.refresh(pack)
        assert pack.stock_qty == 20
        db.refresh(order)
        assert order.status == OrderStatus.CANCELLED
        assert "not completed" in (order.cancellation_reason or "")

    def test_leaves_recent_orders_alone(
        self, db: Session, prepaid_order: dict, pack: ProductVariant
    ) -> None:
        expired = payment_service.expire_pending_payments(db)

        assert expired == []
        db.refresh(pack)
        assert pack.stock_qty == 18

    def test_leaves_paid_orders_alone(
        self, client: TestClient, prepaid_order: dict, db: Session
    ) -> None:
        post_webhook(
            client,
            webhook_body(
                "payment.captured",
                razorpay_order_id=prepaid_order["payment"]["razorpay_order_id"],
            ),
        )
        order = db.query(Order).one()
        order.created_at = datetime.now(timezone.utc) - timedelta(hours=2)
        db.flush()

        expired = payment_service.expire_pending_payments(db)

        assert expired == []
        db.refresh(order)
        assert order.status == OrderStatus.PLACED

    def test_stock_is_not_released_twice(
        self, db: Session, prepaid_order: dict, pack: ProductVariant
    ) -> None:
        order = db.query(Order).one()
        order.created_at = datetime.now(timezone.utc) - timedelta(hours=2)
        db.flush()

        payment_service.expire_pending_payments(db)
        payment_service.expire_pending_payments(db)

        db.refresh(pack)
        assert pack.stock_qty == 20
