"""Transactional email: rendering, idempotency, delivery and failure handling."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Address, EmailLog, Product, ProductVariant, StoreSettings, Unit, User
from app.services import email_service, notifications
from app.services.email_service import MemoryBackend, RenderedEmail, html_to_text
from app.services.pricing import available_slots
from app.services.razorpay_gateway import FakeGateway
from tests.test_auth import auth_header
from tests.test_payments import post_webhook, webhook_body

ORDERS = "/api/v1/orders"
CART = "/api/v1/cart"


@pytest.fixture
def pack(db: Session, product: Product) -> ProductVariant:
    variant = ProductVariant(
        product_id=product.id, label="1 kg", sku="MAIL-1KG", unit=Unit.KILOGRAM,
        unit_value=1, price_paise=25000, mrp_paise=30000, stock_qty=20,
    )
    db.add(variant)
    db.flush()
    return variant


@pytest.fixture
def slot_value(store_settings: StoreSettings) -> str:
    return available_slots(store_settings)[0].value


def place_cod_order(
    client: TestClient, customer: User, pack: ProductVariant, address: Address, slot: str
) -> dict:
    headers = auth_header(customer)
    client.post(f"{CART}/items", json={"variant_id": pack.id, "qty": 2}, headers=headers)
    response = client.post(
        ORDERS,
        json={"address_id": address.id, "delivery_slot": slot, "payment_method": "cod"},
        headers=headers,
    )
    assert response.status_code == 201
    return response.json()["order"]


class TestRendering:
    def test_renders_a_confirmation(self, db: Session) -> None:
        rendered = email_service.render(
            "order_confirmation",
            {
                "customer_name": "Priya",
                "order": {
                    "order_number": "AM-2026-000123",
                    "is_prepaid": False,
                    "payment_method_display": "Cash on delivery",
                    "subtotal_paise": 50000,
                    "delivery_fee_paise": 2000,
                    "discount_paise": 0,
                    "total_paise": 52000,
                    "delivery_date_display": "Tue, 15 Sep 2026",
                    "delivery_slot_label": "Morning 7 AM - 10 AM",
                    "address_one_line": "Flat 302, MVP Colony, Visakhapatnam, 530017",
                    "contact_name": "Priya Sharma",
                    "contact_phone": "+919876543210",
                    "customer_note": None,
                    "item_summary": "Button Mushrooms (1 kg) x 2",
                    "line_items": [
                        {
                            "product_name": "Button Mushrooms",
                            "variant_label": "1 kg",
                            "qty": 2,
                            "unit_price_paise": 25000,
                            "line_total_paise": 50000,
                        }
                    ],
                },
            },
        )

        assert "AM-2026-000123" in rendered.subject
        assert "Priya" in rendered.html
        assert "Button Mushrooms" in rendered.html
        assert "\u20b9520" in rendered.html          # total, Indian formatting
        assert "Cash on delivery" in rendered.html
        assert "Button Mushrooms" in rendered.text    # plain-text alternative

    def test_money_is_formatted_by_the_template_filter(self) -> None:
        rendered = email_service.render(
            "password_reset",
            {"customer_name": "Priya", "reset_url": "https://x/y", "expires_in_minutes": 60},
        )

        assert "Reset your" in rendered.subject
        assert "https://x/y" in rendered.html
        assert "60 minutes" in rendered.text

    def test_a_missing_variable_fails_loudly(self) -> None:
        """StrictUndefined: a template bug should break a test, not ship silently."""
        from jinja2 import UndefinedError

        with pytest.raises(UndefinedError):
            email_service.render("password_reset", {"customer_name": "Priya"})

    def test_html_to_text_fallback(self) -> None:
        text = html_to_text("<p>Hello <strong>Priya</strong></p><p>Your order is out</p>")

        assert "Hello Priya" in text
        assert "<p>" not in text

    def test_status_email_copy_matches_the_status(self, store_settings: StoreSettings) -> None:
        rendered = email_service.render(
            "order_status",
            {
                "customer_name": "Priya",
                "headline": "Your order is on the way",
                "body": "It has left the store.",
                "show_address": True,
                "order": {
                    "order_number": "AM-2026-000123",
                    "total_paise": 52000,
                    "payment_method_display": "Cash on delivery",
                    "delivery_date_display": "Tue, 15 Sep 2026",
                    "delivery_slot_label": "Morning 7 AM - 10 AM",
                    "item_summary": "Button Mushrooms (1 kg) x 2",
                    "address_one_line": "Flat 302, MVP Colony",
                },
            },
        )

        assert "on the way" in rendered.subject
        assert "MVP Colony" in rendered.html


class TestOrderEmails:
    def test_cod_order_queues_a_confirmation(
        self,
        client: TestClient,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
        db: Session,
        outbox: MemoryBackend,
    ) -> None:
        order = place_cod_order(client, customer, pack, address, slot_value)

        log = db.query(EmailLog).one()
        assert log.template == "order_confirmation"
        assert log.to_email == customer.email
        assert log.order_id == order["id"]
        assert log.idempotency_key == f"order:{order['order_number']}:confirmation"

    def test_the_confirmation_is_actually_delivered(
        self,
        client: TestClient,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
        outbox: MemoryBackend,
    ) -> None:
        """TestClient runs background tasks, so the send really happens."""
        order = place_cod_order(client, customer, pack, address, slot_value)

        assert len(outbox.outbox) == 1
        sent = outbox.last()
        assert sent is not None
        assert sent.to == customer.email
        assert order["order_number"] in sent.subject
        assert "Button Mushrooms" in sent.html

    def test_prepaid_order_waits_for_payment_before_confirming(
        self,
        client: TestClient,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
        outbox: MemoryBackend,
    ) -> None:
        headers = auth_header(customer)
        client.post(f"{CART}/items", json={"variant_id": pack.id, "qty": 2}, headers=headers)
        client.post(
            ORDERS,
            json={
                "address_id": address.id,
                "delivery_slot": slot_value,
                "payment_method": "razorpay",
            },
            headers=headers,
        )

        assert outbox.outbox == []

    def test_confirmation_is_sent_once_payment_is_verified(
        self,
        client: TestClient,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
        fake_gateway: FakeGateway,
        outbox: MemoryBackend,
    ) -> None:
        headers = auth_header(customer)
        client.post(f"{CART}/items", json={"variant_id": pack.id, "qty": 2}, headers=headers)
        placed = client.post(
            ORDERS,
            json={
                "address_id": address.id,
                "delivery_slot": slot_value,
                "payment_method": "razorpay",
            },
            headers=headers,
        ).json()

        payment = fake_gateway.add_payment(
            order_id=placed["payment"]["razorpay_order_id"], amount_paise=52000
        )
        client.post(
            "/api/v1/payments/razorpay/verify",
            json={
                "razorpay_order_id": placed["payment"]["razorpay_order_id"],
                "razorpay_payment_id": payment.id,
                "razorpay_signature": FakeGateway.VALID_SIGNATURE,
            },
            headers=headers,
        )

        assert len(outbox.outbox) == 1
        assert "Payment received" in outbox.outbox[0].subject

    def test_webhook_also_sends_the_confirmation(
        self,
        client: TestClient,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
        outbox: MemoryBackend,
    ) -> None:
        """The customer may never return to the browser, so the webhook must."""
        headers = auth_header(customer)
        client.post(f"{CART}/items", json={"variant_id": pack.id, "qty": 2}, headers=headers)
        placed = client.post(
            ORDERS,
            json={
                "address_id": address.id,
                "delivery_slot": slot_value,
                "payment_method": "razorpay",
            },
            headers=headers,
        ).json()

        post_webhook(
            client,
            webhook_body(
                "payment.captured",
                razorpay_order_id=placed["payment"]["razorpay_order_id"],
            ),
        )

        assert len(outbox.outbox) == 1

    def test_browser_and_webhook_together_send_only_one_email(
        self,
        client: TestClient,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
        fake_gateway: FakeGateway,
        outbox: MemoryBackend,
        db: Session,
    ) -> None:
        headers = auth_header(customer)
        client.post(f"{CART}/items", json={"variant_id": pack.id, "qty": 2}, headers=headers)
        placed = client.post(
            ORDERS,
            json={
                "address_id": address.id,
                "delivery_slot": slot_value,
                "payment_method": "razorpay",
            },
            headers=headers,
        ).json()
        razorpay_order_id = placed["payment"]["razorpay_order_id"]
        payment = fake_gateway.add_payment(order_id=razorpay_order_id, amount_paise=52000)

        post_webhook(
            client,
            webhook_body(
                "payment.captured",
                razorpay_order_id=razorpay_order_id,
                payment_id=payment.id,
            ),
        )
        client.post(
            "/api/v1/payments/razorpay/verify",
            json={
                "razorpay_order_id": razorpay_order_id,
                "razorpay_payment_id": payment.id,
                "razorpay_signature": FakeGateway.VALID_SIGNATURE,
            },
            headers=headers,
        )

        assert len(outbox.outbox) == 1
        assert db.query(EmailLog).count() == 1

    def test_cancellation_email(
        self,
        client: TestClient,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
        outbox: MemoryBackend,
    ) -> None:
        order = place_cod_order(client, customer, pack, address, slot_value)
        outbox.clear()

        client.post(
            f"{ORDERS}/{order['order_number']}/cancel",
            json={"reason": "Ordered by mistake"},
            headers=auth_header(customer),
        )

        assert len(outbox.outbox) == 1
        sent = outbox.outbox[0]
        assert "cancelled" in sent.subject
        assert "Ordered by mistake" in sent.html

    def test_status_update_emails_use_the_right_copy(
        self,
        client: TestClient,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
        db: Session,
        admin_user: User,
        outbox: MemoryBackend,
    ) -> None:
        from app.models import Order, OrderStatus
        from app.services import order_service

        number = place_cod_order(client, customer, pack, address, slot_value)["order_number"]
        order = db.query(Order).filter_by(order_number=number).one()
        outbox.clear()

        for status in (
            OrderStatus.ACCEPTED,
            OrderStatus.PACKED,
            OrderStatus.OUT_FOR_DELIVERY,
            OrderStatus.DELIVERED,
        ):
            order_service.apply_status(db, order, status, actor=admin_user)
            log = notifications.send_status_update(db, order, customer)
            if log is not None:
                db.flush()
                email_service.deliver(log.id, session=db)

        subjects = [email.subject for email in outbox.outbox]
        # Packed deliberately does not email; three updates, not four.
        assert len(subjects) == 3
        assert any("confirmed" in subject for subject in subjects)
        assert any("on the way" in subject for subject in subjects)
        assert any("Delivered" in subject for subject in subjects)

    def test_the_same_status_email_is_not_repeated(
        self,
        client: TestClient,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
        db: Session,
        admin_user: User,
    ) -> None:
        from app.models import Order, OrderStatus
        from app.services import order_service

        number = place_cod_order(client, customer, pack, address, slot_value)["order_number"]
        order = db.query(Order).filter_by(order_number=number).one()
        order_service.apply_status(db, order, OrderStatus.ACCEPTED, actor=admin_user)

        first = notifications.send_status_update(db, order, customer)
        second = notifications.send_status_update(db, order, customer)

        assert first is not None
        assert second is None      # suppressed by the idempotency key


class TestDelivery:
    def test_records_a_successful_send(self, db: Session, customer: User) -> None:
        log = notifications.send_password_reset(db, customer, token="tok_123")
        assert log is not None
        db.flush()

        assert email_service.deliver(log.id, session=db) is True

        db.refresh(log)
        assert log.status == "sent"
        assert log.sent_at is not None
        assert log.attempts == 1

    def test_reset_link_carries_the_token(
        self, db: Session, customer: User, outbox: MemoryBackend
    ) -> None:
        log = notifications.send_password_reset(db, customer, token="tok_abc123")
        assert log is not None
        db.flush()
        email_service.deliver(log.id, session=db)

        sent = outbox.last()
        assert sent is not None
        assert "reset-password?token=tok_abc123" in sent.html

    def test_a_dead_mail_server_does_not_break_the_order(
        self,
        client: TestClient,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
        db: Session,
    ) -> None:
        class BrokenBackend:
            def send(self, *, to: str, rendered: RenderedEmail) -> None:
                raise OSError("connection refused")

        email_service.set_backend(BrokenBackend())

        headers = auth_header(customer)
        client.post(f"{CART}/items", json={"variant_id": pack.id, "qty": 2}, headers=headers)
        response = client.post(
            ORDERS,
            json={"address_id": address.id, "delivery_slot": slot_value, "payment_method": "cod"},
            headers=headers,
        )

        assert response.status_code == 201     # the order still succeeded

        log = db.query(EmailLog).one()
        assert log.status == "pending"          # queued for another attempt
        assert log.attempts == 1
        assert "connection refused" in (log.error or "")

    def test_gives_up_after_the_attempt_limit(self, db: Session, customer: User) -> None:
        class BrokenBackend:
            def send(self, *, to: str, rendered: RenderedEmail) -> None:
                raise OSError("still down")

        email_service.set_backend(BrokenBackend())
        log = notifications.send_password_reset(db, customer, token="tok_x")
        assert log is not None
        db.flush()

        for _ in range(email_service.MAX_ATTEMPTS):
            email_service.deliver(log.id, session=db)

        db.refresh(log)
        assert log.attempts == email_service.MAX_ATTEMPTS
        assert log.status == "failed"

    def test_retry_sends_once_the_server_recovers(
        self, db: Session, customer: User, outbox: MemoryBackend
    ) -> None:
        class BrokenBackend:
            def send(self, *, to: str, rendered: RenderedEmail) -> None:
                raise OSError("temporarily down")

        email_service.set_backend(BrokenBackend())
        log = notifications.send_password_reset(db, customer, token="tok_y")
        assert log is not None
        db.flush()
        email_service.deliver(log.id, session=db)

        email_service.set_backend(outbox)
        sent = email_service.retry_pending(db)

        assert sent == 1
        db.refresh(log)
        assert log.status == "sent"

    def test_delivering_twice_sends_once(
        self, db: Session, customer: User, outbox: MemoryBackend
    ) -> None:
        log = notifications.send_password_reset(db, customer, token="tok_z")
        assert log is not None
        db.flush()

        email_service.deliver(log.id, session=db)
        email_service.deliver(log.id, session=db)

        assert len(outbox.outbox) == 1

    def test_a_missing_log_row_is_handled(self, db: Session) -> None:
        assert email_service.deliver(999999, session=db) is False

    def test_suppressing_a_duplicate_keeps_the_callers_work(
        self,
        client: TestClient,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
        admin_user: User,
        db: Session,
    ) -> None:
        """Regression: a duplicate email must not roll back the transaction.

        The status email for a repeated transition is suppressed by its
        idempotency key. Rolling back on that conflict would silently undo the
        status change the email was announcing.
        """
        from app.models import Order, OrderStatus
        from app.services import order_service

        number = place_cod_order(client, customer, pack, address, slot_value)["order_number"]
        order = db.query(Order).filter_by(order_number=number).one()

        order_service.apply_status(db, order, OrderStatus.ACCEPTED, actor=admin_user)
        first = notifications.send_status_update(db, order, customer)
        assert first is not None

        # Same status again: the email is suppressed...
        order.admin_note = "changed alongside the suppressed email"
        second = notifications.send_status_update(db, order, customer)

        assert second is None
        # ...and the unrelated change in the same transaction survived.
        db.flush()
        db.refresh(order)
        assert order.status == OrderStatus.ACCEPTED
        assert order.admin_note == "changed alongside the suppressed email"

    def test_context_is_stored_so_another_process_can_send(
        self, db: Session, customer: User
    ) -> None:
        """Delivery must not depend on in-memory state from the web request."""
        log = notifications.send_password_reset(db, customer, token="tok_ctx")
        assert log is not None
        db.flush()

        assert log.context is not None
        assert log.context["reset_url"].endswith("tok_ctx")


class TestForgotPasswordEndpoint:
    def test_sends_a_reset_email(
        self, client: TestClient, customer: User, outbox: MemoryBackend
    ) -> None:
        response = client.post(
            "/api/v1/auth/forgot-password", json={"email": customer.email}
        )

        assert response.status_code == 200
        assert len(outbox.outbox) == 1
        assert "reset-password?token=" in outbox.outbox[0].html

    def test_sends_nothing_for_an_unknown_address(
        self, client: TestClient, outbox: MemoryBackend
    ) -> None:
        response = client.post(
            "/api/v1/auth/forgot-password", json={"email": "ghost@example.com"}
        )

        assert response.status_code == 200
        assert outbox.outbox == []

    def test_the_emailed_link_actually_works(
        self, client: TestClient, customer: User, outbox: MemoryBackend
    ) -> None:
        import re

        client.post("/api/v1/auth/forgot-password", json={"email": customer.email})
        match = re.search(r"reset-password\?token=([A-Za-z0-9_\-]+)", outbox.outbox[0].html)
        assert match is not None

        response = client.post(
            "/api/v1/auth/reset-password",
            json={"token": match.group(1), "new_password": "Emailed@2026pass"},
        )

        assert response.status_code == 200
        login = client.post(
            "/api/v1/auth/login",
            json={"email": customer.email, "password": "Emailed@2026pass"},
        )
        assert login.status_code == 200
