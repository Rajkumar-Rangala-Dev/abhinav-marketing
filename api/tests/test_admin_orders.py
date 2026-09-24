"""Admin order queue: accept, reject, advance, refund, dashboard, reports, settings."""

from __future__ import annotations

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import (
    Address,
    AdminAuditLog,
    Order,
    OrderStatus,
    Payment,
    Product,
    ProductVariant,
    StoreSettings,
    Unit,
    User,
)
from app.services.email_service import MemoryBackend
from app.services.pricing import available_slots
from app.services.razorpay_gateway import FakeGateway
from tests.test_auth import auth_header

ADMIN = "/api/v1/admin"
ORDERS = "/api/v1/orders"
CART = "/api/v1/cart"


@pytest.fixture
def pack(db: Session, product: Product) -> ProductVariant:
    variant = ProductVariant(
        product_id=product.id, label="1 kg", sku="ADM-1KG", unit=Unit.KILOGRAM,
        unit_value=1, price_paise=25000, stock_qty=20,
    )
    db.add(variant)
    db.flush()
    return variant


@pytest.fixture
def slot_value(store_settings: StoreSettings) -> str:
    return available_slots(store_settings)[0].value


def place_cod(
    client: TestClient,
    customer: User,
    pack: ProductVariant,
    address: Address,
    slot: str,
    qty: int = 2,
) -> str:
    headers = auth_header(customer)
    client.post(f"{CART}/items", json={"variant_id": pack.id, "qty": qty}, headers=headers)
    response = client.post(
        ORDERS,
        json={"address_id": address.id, "delivery_slot": slot, "payment_method": "cod"},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()["order"]["order_number"]


def place_prepaid(
    client: TestClient,
    customer: User,
    pack: ProductVariant,
    address: Address,
    slot: str,
    fake_gateway: FakeGateway,
) -> str:
    """A paid online order, confirmed through the browser verify path."""
    headers = auth_header(customer)
    client.post(f"{CART}/items", json={"variant_id": pack.id, "qty": 2}, headers=headers)
    placed = client.post(
        ORDERS,
        json={"address_id": address.id, "delivery_slot": slot, "payment_method": "razorpay"},
        headers=headers,
    ).json()

    razorpay_order_id = placed["payment"]["razorpay_order_id"]
    payment = fake_gateway.add_payment(order_id=razorpay_order_id, amount_paise=52000)
    verify = client.post(
        "/api/v1/payments/razorpay/verify",
        json={
            "razorpay_order_id": razorpay_order_id,
            "razorpay_payment_id": payment.id,
            "razorpay_signature": FakeGateway.VALID_SIGNATURE,
        },
        headers=headers,
    )
    assert verify.status_code == 200
    return placed["order"]["order_number"]


def advance(client: TestClient, admin: User, number: str, status: str, note: str | None = None):
    return client.post(
        f"{ADMIN}/orders/{number}/status",
        json={"status": status, "note": note},
        headers=auth_header(admin),
    )


class TestQueue:
    def test_lists_orders(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        number = place_cod(client, customer, pack, address, slot_value)

        response = client.get(f"{ADMIN}/orders", headers=auth_header(admin_user))

        assert response.status_code == 200
        item = response.json()["items"][0]
        assert item["order_number"] == number
        assert item["customer_email"] == customer.email
        assert item["address_pincode"] == "530017"
        assert item["distance_km"] == 4.2
        assert item["needs_attention"] is True     # newly placed

    def test_filters_by_status(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        number = place_cod(client, customer, pack, address, slot_value)
        client.post(f"{ADMIN}/orders/{number}/accept", json={}, headers=auth_header(admin_user))

        placed = client.get(
            f"{ADMIN}/orders", params={"status": "placed"}, headers=auth_header(admin_user)
        ).json()
        accepted = client.get(
            f"{ADMIN}/orders", params={"status": "accepted"}, headers=auth_header(admin_user)
        ).json()

        assert placed["items"] == []
        assert [o["order_number"] for o in accepted["items"]] == [number]

    def test_searches_by_order_number(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        number = place_cod(client, customer, pack, address, slot_value)

        response = client.get(
            f"{ADMIN}/orders", params={"q": number}, headers=auth_header(admin_user)
        )

        assert [o["order_number"] for o in response.json()["items"]] == [number]

    def test_searches_by_phone_and_pincode(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        place_cod(client, customer, pack, address, slot_value)
        headers = auth_header(admin_user)

        by_phone = client.get(f"{ADMIN}/orders", params={"q": "9876543210"}, headers=headers)
        by_pincode = client.get(f"{ADMIN}/orders", params={"q": "530017"}, headers=headers)

        assert len(by_phone.json()["items"]) == 1
        assert len(by_pincode.json()["items"]) == 1

    def test_filters_by_delivery_date(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        place_cod(client, customer, pack, address, slot_value)
        delivery_day = slot_value.split(":")[0]
        headers = auth_header(admin_user)

        match = client.get(
            f"{ADMIN}/orders", params={"delivery_date": delivery_day}, headers=headers
        )
        miss = client.get(
            f"{ADMIN}/orders", params={"delivery_date": "2020-01-01"}, headers=headers
        )

        assert len(match.json()["items"]) == 1
        assert miss.json()["items"] == []

    def test_counts_for_the_tabs(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        place_cod(client, customer, pack, address, slot_value)

        counts = client.get(f"{ADMIN}/orders/counts", headers=auth_header(admin_user)).json()

        assert counts["placed"] == 1
        assert counts["total_active"] == 1
        assert counts["delivered_today"] == 0

    def test_admin_can_open_any_order(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        number = place_cod(client, customer, pack, address, slot_value)

        response = client.get(f"{ADMIN}/orders/{number}", headers=auth_header(admin_user))

        assert response.status_code == 200
        assert response.json()["items"][0]["sku"] == "ADM-1KG"

    def test_unknown_order_is_404(self, client: TestClient, admin_user: User) -> None:
        response = client.get(f"{ADMIN}/orders/AM-2026-999999", headers=auth_header(admin_user))

        assert response.status_code == 404


class TestAccept:
    def test_accepts_an_order(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        number = place_cod(client, customer, pack, address, slot_value)

        response = client.post(
            f"{ADMIN}/orders/{number}/accept",
            json={"note": "Packing this morning"},
            headers=auth_header(admin_user),
        )

        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "accepted"
        assert body["accepted_at"] is not None
        assert [e["status"] for e in body["timeline"]] == ["placed", "accepted"]

    def test_emails_the_customer(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
        outbox: MemoryBackend,
    ) -> None:
        number = place_cod(client, customer, pack, address, slot_value)
        outbox.clear()

        client.post(f"{ADMIN}/orders/{number}/accept", json={}, headers=auth_header(admin_user))

        assert len(outbox.outbox) == 1
        assert "confirmed" in outbox.outbox[0].subject

    def test_customer_can_no_longer_cancel(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        number = place_cod(client, customer, pack, address, slot_value)
        client.post(f"{ADMIN}/orders/{number}/accept", json={}, headers=auth_header(admin_user))

        response = client.post(
            f"{ORDERS}/{number}/cancel", json={}, headers=auth_header(customer)
        )

        assert response.status_code == 409

    def test_cannot_accept_an_unpaid_online_order(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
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

        response = client.post(
            f"{ADMIN}/orders/{placed['order']['order_number']}/accept",
            json={},
            headers=auth_header(admin_user),
        )

        assert response.status_code == 409
        assert response.json()["error"]["code"] == "awaiting_payment"

    def test_cannot_accept_twice(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        number = place_cod(client, customer, pack, address, slot_value)
        headers = auth_header(admin_user)
        client.post(f"{ADMIN}/orders/{number}/accept", json={}, headers=headers)

        response = client.post(f"{ADMIN}/orders/{number}/accept", json={}, headers=headers)

        assert response.status_code == 409
        assert response.json()["error"]["code"] == "invalid_status_transition"


class TestReject:
    def test_rejects_with_a_reason(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        number = place_cod(client, customer, pack, address, slot_value)

        response = client.post(
            f"{ADMIN}/orders/{number}/reject",
            json={"reason": "Mushrooms did not arrive from the farm today"},
            headers=auth_header(admin_user),
        )

        assert response.status_code == 200
        assert response.json()["status"] == "rejected"
        assert response.json()["cancellation_reason"].startswith("Mushrooms did not")

    def test_requires_a_reason(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        number = place_cod(client, customer, pack, address, slot_value)

        response = client.post(
            f"{ADMIN}/orders/{number}/reject", json={}, headers=auth_header(admin_user)
        )

        assert response.status_code == 422

    def test_puts_the_stock_back(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
        db: Session,
    ) -> None:
        number = place_cod(client, customer, pack, address, slot_value)
        db.refresh(pack)
        assert pack.stock_qty == 18

        client.post(
            f"{ADMIN}/orders/{number}/reject",
            json={"reason": "Out of stock"},
            headers=auth_header(admin_user),
        )

        db.refresh(pack)
        assert pack.stock_qty == 20

    def test_emails_the_customer_with_the_reason(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
        outbox: MemoryBackend,
    ) -> None:
        number = place_cod(client, customer, pack, address, slot_value)
        outbox.clear()

        client.post(
            f"{ADMIN}/orders/{number}/reject",
            json={"reason": "The farm delivery failed"},
            headers=auth_header(admin_user),
        )

        assert len(outbox.outbox) == 1
        assert "declined" in outbox.outbox[0].subject
        assert "The farm delivery failed" in outbox.outbox[0].html

    def test_refunds_a_prepaid_order(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
        fake_gateway: FakeGateway,
        db: Session,
    ) -> None:
        number = place_prepaid(client, customer, pack, address, slot_value, fake_gateway)

        response = client.post(
            f"{ADMIN}/orders/{number}/reject",
            json={"reason": "Cannot deliver to that area today"},
            headers=auth_header(admin_user),
        )

        assert response.status_code == 200
        assert response.json()["refunded_paise"] == 52000
        assert response.json()["payment_status"] == "refunded"
        assert len(fake_gateway.refunds) == 1
        assert fake_gateway.refunds[0].amount_paise == 52000

    def test_refund_amount_is_mentioned_in_the_email(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
        fake_gateway: FakeGateway,
        outbox: MemoryBackend,
    ) -> None:
        number = place_prepaid(client, customer, pack, address, slot_value, fake_gateway)
        outbox.clear()

        client.post(
            f"{ADMIN}/orders/{number}/reject",
            json={"reason": "Sold out"},
            headers=auth_header(admin_user),
        )

        assert "\u20b9520" in outbox.outbox[0].html

    def test_a_cod_order_is_not_refunded(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
        fake_gateway: FakeGateway,
    ) -> None:
        number = place_cod(client, customer, pack, address, slot_value)

        client.post(
            f"{ADMIN}/orders/{number}/reject",
            json={"reason": "Out of stock"},
            headers=auth_header(admin_user),
        )

        assert fake_gateway.refunds == []


class TestAdvanceStatus:
    def test_walks_the_happy_path(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        number = place_cod(client, customer, pack, address, slot_value)
        client.post(f"{ADMIN}/orders/{number}/accept", json={}, headers=auth_header(admin_user))

        for status in ("packed", "out_for_delivery", "delivered"):
            response = advance(client, admin_user, number, status)
            assert response.status_code == 200, response.text
            assert response.json()["status"] == status

    def test_records_each_timestamp(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        number = place_cod(client, customer, pack, address, slot_value)
        client.post(f"{ADMIN}/orders/{number}/accept", json={}, headers=auth_header(admin_user))
        for status in ("packed", "out_for_delivery", "delivered"):
            advance(client, admin_user, number, status)

        body = client.get(f"{ADMIN}/orders/{number}", headers=auth_header(admin_user)).json()
        assert body["packed_at"] is not None
        assert body["out_for_delivery_at"] is not None
        assert body["delivered_at"] is not None
        assert body["is_active"] is False

    def test_refuses_to_skip_a_step(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        number = place_cod(client, customer, pack, address, slot_value)
        client.post(f"{ADMIN}/orders/{number}/accept", json={}, headers=auth_header(admin_user))

        response = advance(client, admin_user, number, "delivered")

        assert response.status_code == 409
        assert response.json()["error"]["code"] == "invalid_status_transition"

    def test_refuses_a_status_that_is_not_settable_here(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        number = place_cod(client, customer, pack, address, slot_value)

        response = advance(client, admin_user, number, "accepted")

        assert response.status_code == 422
        assert response.json()["error"]["code"] == "status_not_settable"

    def test_delivered_cod_order_counts_as_paid(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
        db: Session,
    ) -> None:
        number = place_cod(client, customer, pack, address, slot_value)
        client.post(f"{ADMIN}/orders/{number}/accept", json={}, headers=auth_header(admin_user))
        for status in ("packed", "out_for_delivery"):
            advance(client, admin_user, number, status)

        body = advance(client, admin_user, number, "delivered").json()

        assert body["payment_status"] == "paid"
        payment = db.query(Payment).filter_by(provider="cash").one()
        assert payment.amount_paise == 52000
        assert payment.paid_at is not None

    def test_failed_delivery_can_be_retried(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        number = place_cod(client, customer, pack, address, slot_value)
        client.post(f"{ADMIN}/orders/{number}/accept", json={}, headers=auth_header(admin_user))
        advance(client, admin_user, number, "packed")
        advance(client, admin_user, number, "out_for_delivery")

        failed = advance(client, admin_user, number, "failed_delivery", "Nobody at home")
        retried = advance(client, admin_user, number, "out_for_delivery", "Trying again")

        assert failed.json()["status"] == "failed_delivery"
        assert retried.json()["status"] == "out_for_delivery"

    def test_admin_cancellation_restores_stock_and_refunds(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
        fake_gateway: FakeGateway,
        db: Session,
    ) -> None:
        number = place_prepaid(client, customer, pack, address, slot_value, fake_gateway)
        client.post(f"{ADMIN}/orders/{number}/accept", json={}, headers=auth_header(admin_user))
        db.refresh(pack)
        assert pack.stock_qty == 18

        response = advance(client, admin_user, number, "cancelled", "Van broke down")

        assert response.status_code == 200
        assert response.json()["status"] == "cancelled"
        assert response.json()["refunded_paise"] == 52000
        db.refresh(pack)
        assert pack.stock_qty == 20

    def test_notes_appear_on_the_customer_timeline(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        number = place_cod(client, customer, pack, address, slot_value)
        client.post(f"{ADMIN}/orders/{number}/accept", json={}, headers=auth_header(admin_user))
        advance(client, admin_user, number, "packed", "Packed with extra ice")

        body = client.get(f"{ORDERS}/{number}", headers=auth_header(customer)).json()
        notes = [event["note"] for event in body["timeline"]]
        assert "Packed with extra ice" in notes


class TestRefunds:
    def test_refunds_in_full_by_default(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
        fake_gateway: FakeGateway,
    ) -> None:
        number = place_prepaid(client, customer, pack, address, slot_value, fake_gateway)

        response = client.post(
            f"{ADMIN}/orders/{number}/refund",
            json={"reason": "Goodwill"},
            headers=auth_header(admin_user),
        )

        assert response.status_code == 200
        assert response.json()["refunded_paise"] == 52000
        assert fake_gateway.refunds[0].amount_paise == 52000

    def test_refunds_a_partial_amount(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
        fake_gateway: FakeGateway,
    ) -> None:
        number = place_prepaid(client, customer, pack, address, slot_value, fake_gateway)

        response = client.post(
            f"{ADMIN}/orders/{number}/refund",
            json={"amount_paise": 20000, "reason": "One item was short"},
            headers=auth_header(admin_user),
        )

        assert response.json()["refunded_paise"] == 20000
        assert fake_gateway.refunds[0].amount_paise == 20000

    def test_refuses_more_than_was_paid(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
        fake_gateway: FakeGateway,
    ) -> None:
        number = place_prepaid(client, customer, pack, address, slot_value, fake_gateway)

        response = client.post(
            f"{ADMIN}/orders/{number}/refund",
            json={"amount_paise": 999999},
            headers=auth_header(admin_user),
        )

        assert response.status_code == 422
        assert response.json()["error"]["code"] == "refund_exceeds_payment"

    def test_refuses_a_second_full_refund(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
        fake_gateway: FakeGateway,
    ) -> None:
        number = place_prepaid(client, customer, pack, address, slot_value, fake_gateway)
        headers = auth_header(admin_user)
        client.post(f"{ADMIN}/orders/{number}/refund", json={}, headers=headers)

        response = client.post(f"{ADMIN}/orders/{number}/refund", json={}, headers=headers)

        assert response.status_code == 409
        assert response.json()["error"]["code"] == "nothing_to_refund"
        assert len(fake_gateway.refunds) == 1

    def test_refuses_for_a_cash_order(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        number = place_cod(client, customer, pack, address, slot_value)

        response = client.post(
            f"{ADMIN}/orders/{number}/refund", json={}, headers=auth_header(admin_user)
        )

        assert response.status_code == 422
        assert response.json()["error"]["code"] == "not_an_online_order"

    def test_a_gateway_failure_is_reported(
        self,
        db: Session,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
        fake_gateway: FakeGateway,
        static_geocoder,
        email_deliverer,
    ) -> None:
        from app.core.db import get_db
        from app.core.deps import (
            email_deliverer_provider,
            gateway_provider,
            geocoder_provider,
        )
        from app.main import create_app

        app = create_app()
        app.dependency_overrides[get_db] = lambda: db
        app.dependency_overrides[geocoder_provider] = lambda: static_geocoder
        app.dependency_overrides[gateway_provider] = lambda: fake_gateway
        app.dependency_overrides[email_deliverer_provider] = lambda: email_deliverer

        with TestClient(app, raise_server_exceptions=False) as local:
            number = place_prepaid(local, customer, pack, address, slot_value, fake_gateway)
            fake_gateway.fail_refund = True

            response = local.post(
                f"{ADMIN}/orders/{number}/refund", json={}, headers=auth_header(admin_user)
            )

        assert response.status_code == 502
        assert response.json()["error"]["code"] == "refund_gateway_error"


class TestDashboard:
    def test_reports_the_day(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        place_cod(client, customer, pack, address, slot_value)

        stats = client.get(f"{ADMIN}/dashboard", headers=auth_header(admin_user)).json()

        assert stats["orders_today"] == 1
        assert stats["revenue_today_paise"] == 52000
        assert stats["pending_acceptance"] == 1
        assert stats["active_orders"] == 1
        assert stats["is_store_open"] is True

    def test_counts_low_and_out_of_stock(
        self,
        client: TestClient,
        admin_user: User,
        pack: ProductVariant,
        variant_factory,
        db: Session,
    ) -> None:
        pack.stock_qty = 2
        variant_factory(label="gone", sku="GONE-1", stock_qty=0)
        db.flush()

        stats = client.get(f"{ADMIN}/dashboard", headers=auth_header(admin_user)).json()

        assert stats["low_stock_count"] == 1
        assert stats["out_of_stock_count"] == 1

    def test_cancelled_orders_do_not_count_as_revenue(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        number = place_cod(client, customer, pack, address, slot_value)
        client.post(f"{ORDERS}/{number}/cancel", json={}, headers=auth_header(customer))

        stats = client.get(f"{ADMIN}/dashboard", headers=auth_header(admin_user)).json()

        assert stats["revenue_today_paise"] == 0
        assert stats["orders_today"] == 1


class TestSalesReport:
    def test_totals_the_range(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        place_cod(client, customer, pack, address, slot_value)

        report = client.get(f"{ADMIN}/reports/sales", headers=auth_header(admin_user)).json()

        assert report["order_count"] == 1
        assert report["revenue_paise"] == 52000
        assert report["delivery_fee_paise"] == 2000
        assert report["cod_count"] == 1
        assert report["average_order_paise"] == 52000

    def test_lists_the_best_sellers(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        place_cod(client, customer, pack, address, slot_value, qty=3)

        report = client.get(f"{ADMIN}/reports/sales", headers=auth_header(admin_user)).json()

        top = report["top_products"][0]
        assert top["sku"] == "ADM-1KG"
        assert top["qty_sold"] == 3
        assert top["revenue_paise"] == 75000

    def test_excludes_cancelled_orders_from_revenue(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        number = place_cod(client, customer, pack, address, slot_value)
        client.post(f"{ORDERS}/{number}/cancel", json={}, headers=auth_header(customer))

        report = client.get(f"{ADMIN}/reports/sales", headers=auth_header(admin_user)).json()

        assert report["revenue_paise"] == 0
        assert report["cancelled_count"] == 1

    def test_rejects_a_backwards_range(self, client: TestClient, admin_user: User) -> None:
        response = client.get(
            f"{ADMIN}/reports/sales",
            params={"start_date": "2026-09-30", "end_date": "2026-09-01"},
            headers=auth_header(admin_user),
        )

        assert response.status_code == 422

    def test_rejects_a_range_over_a_year(self, client: TestClient, admin_user: User) -> None:
        response = client.get(
            f"{ADMIN}/reports/sales",
            params={"start_date": "2020-01-01", "end_date": "2026-01-01"},
            headers=auth_header(admin_user),
        )

        assert response.status_code == 422

    def test_csv_download(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        place_cod(client, customer, pack, address, slot_value)

        response = client.get(f"{ADMIN}/reports/sales.csv", headers=auth_header(admin_user))

        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/csv")
        assert "attachment; filename=" in response.headers["content-disposition"]
        body = response.text
        assert "Revenue (INR)" in body
        assert "520.00" in body          # rupees for the spreadsheet, not paise
        assert "ADM-1KG" in body


class TestSettings:
    def test_reads_the_defaults(self, client: TestClient, admin_user: User) -> None:
        settings = client.get(f"{ADMIN}/settings", headers=auth_header(admin_user)).json()

        assert settings["min_order_paise"] == 20000
        assert settings["service_radius_km"] == 20.0
        assert settings["order_cutoff_time"] == "20:00:00"
        assert len(settings["delivery_fee_tiers"]) == 3

    def test_updates_the_minimum_order(self, client: TestClient, admin_user: User) -> None:
        response = client.patch(
            f"{ADMIN}/settings", json={"min_order_paise": 30000}, headers=auth_header(admin_user)
        )

        assert response.status_code == 200
        assert response.json()["min_order_paise"] == 30000

    def test_new_fee_tiers_take_effect_immediately(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
    ) -> None:
        client.patch(
            f"{ADMIN}/settings",
            json={
                "delivery_fee_tiers": [
                    {"max_km": 6.0, "fee_paise": 1000},
                    {"max_km": 20.0, "fee_paise": 5000},
                ]
            },
            headers=auth_header(admin_user),
        )

        headers = auth_header(customer)
        client.post(f"{CART}/items", json={"variant_id": pack.id, "qty": 2}, headers=headers)
        quote = client.post(
            f"{CART}/quote", json={"address_id": address.id}, headers=headers
        ).json()

        assert quote["delivery_fee_paise"] == 1000     # 4.2 km falls in the new first tier

    def test_rejects_tiers_out_of_order(self, client: TestClient, admin_user: User) -> None:
        response = client.patch(
            f"{ADMIN}/settings",
            json={
                "delivery_fee_tiers": [
                    {"max_km": 20.0, "fee_paise": 5000},
                    {"max_km": 5.0, "fee_paise": 1000},
                ]
            },
            headers=auth_header(admin_user),
        )

        assert response.status_code == 422
        assert "nearest to furthest" in response.text

    def test_rejects_duplicate_tier_distances(
        self, client: TestClient, admin_user: User
    ) -> None:
        response = client.patch(
            f"{ADMIN}/settings",
            json={
                "delivery_fee_tiers": [
                    {"max_km": 5.0, "fee_paise": 1000},
                    {"max_km": 5.0, "fee_paise": 2000},
                ]
            },
            headers=auth_header(admin_user),
        )

        assert response.status_code == 422

    def test_updates_delivery_slots(self, client: TestClient, admin_user: User) -> None:
        response = client.patch(
            f"{ADMIN}/settings",
            json={
                "delivery_slots": [
                    {"key": "early", "label": "Early 6 AM - 8 AM", "start": "06:00", "end": "08:00"}
                ]
            },
            headers=auth_header(admin_user),
        )

        assert response.status_code == 200
        assert response.json()["delivery_slots"][0]["key"] == "early"

    def test_rejects_a_slot_that_ends_before_it_starts(
        self, client: TestClient, admin_user: User
    ) -> None:
        response = client.patch(
            f"{ADMIN}/settings",
            json={
                "delivery_slots": [
                    {"key": "bad", "label": "Backwards slot", "start": "18:00", "end": "09:00"}
                ]
            },
            headers=auth_header(admin_user),
        )

        assert response.status_code == 422

    def test_closing_the_store_blocks_checkout(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        client.post(f"{ADMIN}/settings/close", headers=auth_header(admin_user))

        headers = auth_header(customer)
        client.post(f"{CART}/items", json={"variant_id": pack.id, "qty": 2}, headers=headers)
        response = client.post(
            ORDERS,
            json={"address_id": address.id, "delivery_slot": slot_value, "payment_method": "cod"},
            headers=headers,
        )

        assert response.status_code == 409
        assert response.json()["error"]["code"] == "store_closed"

    def test_reopening_allows_checkout_again(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        admin_headers = auth_header(admin_user)
        client.post(f"{ADMIN}/settings/close", headers=admin_headers)
        client.post(f"{ADMIN}/settings/open", headers=admin_headers)

        assert place_cod(client, customer, pack, address, slot_value)

    def test_turning_off_cod_removes_it_from_the_quote(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
    ) -> None:
        client.patch(
            f"{ADMIN}/settings", json={"cod_enabled": False}, headers=auth_header(admin_user)
        )

        headers = auth_header(customer)
        client.post(f"{CART}/items", json={"variant_id": pack.id, "qty": 2}, headers=headers)
        quote = client.post(
            f"{CART}/quote", json={"address_id": address.id}, headers=headers
        ).json()

        assert quote["available_payment_methods"] == ["razorpay"]

    def test_a_wider_radius_makes_a_far_address_serviceable(
        self, client: TestClient, admin_user: User, customer: User
    ) -> None:
        headers = auth_header(customer)
        far = client.post(
            "/api/v1/addresses",
            json={
                "contact_name": "Test Customer",
                "contact_phone": "9876543210",
                "line1": "Main Road, Anandapuram",
                "pincode": "530040",
            },
            headers=headers,
        ).json()
        assert far["is_serviceable"] is False

        client.patch(
            f"{ADMIN}/settings",
            json={"service_radius_km": 30},
            headers=auth_header(admin_user),
        )
        rechecked = client.post(
            f"/api/v1/addresses/{far['id']}/recheck", headers=headers
        ).json()

        assert rechecked["is_serviceable"] is True

    def test_settings_changes_are_audited(
        self, client: TestClient, admin_user: User, db: Session
    ) -> None:
        client.patch(
            f"{ADMIN}/settings", json={"min_order_paise": 25000}, headers=auth_header(admin_user)
        )

        entry = db.query(AdminAuditLog).filter_by(action="settings.update").one()
        assert entry.before["min_order_paise"] == 20000
        assert entry.after["min_order_paise"] == 25000


class TestAbandonedPaymentMaintenance:
    def test_releases_stock_for_abandoned_online_orders(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
        db: Session,
    ) -> None:
        from datetime import datetime, timezone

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
        order = db.query(Order).one()
        order.created_at = datetime.now(timezone.utc) - timedelta(hours=3)
        db.flush()

        response = client.post(
            f"{ADMIN}/maintenance/expire-pending-payments", headers=auth_header(admin_user)
        )

        assert response.status_code == 200
        assert "1 abandoned order" in response.json()["message"]
        db.refresh(pack)
        assert pack.stock_qty == 20
        db.refresh(order)
        assert order.status == OrderStatus.CANCELLED

    def test_customers_cannot_run_maintenance(
        self, client: TestClient, customer: User
    ) -> None:
        response = client.post(
            f"{ADMIN}/maintenance/expire-pending-payments", headers=auth_header(customer)
        )

        assert response.status_code == 403
