"""Order placement, history, tracking and customer cancellation (COD path)."""

from __future__ import annotations

import re
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import (
    Address,
    CartItem,
    Order,
    OrderStatus,
    Product,
    ProductVariant,
    StoreSettings,
    Unit,
    User,
)
from app.services import order_service
from app.services.pricing import available_slots
from tests.test_auth import auth_header

ORDERS = "/api/v1/orders"
CART = "/api/v1/cart"


@pytest.fixture
def pack(db: Session, product: Product) -> ProductVariant:
    """A Rs 250 pack with 20 in stock, comfortably over the Rs 200 minimum."""
    variant = ProductVariant(
        product_id=product.id,
        label="1 kg",
        sku="ORD-1KG",
        unit=Unit.KILOGRAM,
        unit_value=1,
        price_paise=25000,
        mrp_paise=30000,
        stock_qty=20,
    )
    db.add(variant)
    db.flush()
    return variant


@pytest.fixture
def slot_value(db: Session, store_settings: StoreSettings) -> str:
    """The first delivery slot currently on offer."""
    return available_slots(store_settings)[0].value


@pytest.fixture
def ready_cart(
    client: TestClient, customer: User, pack: ProductVariant
) -> ProductVariant:
    client.post(
        f"{CART}/items",
        json={"variant_id": pack.id, "qty": 2},
        headers=auth_header(customer),
    )
    return pack


def order_body(address: Address, slot_value: str, **overrides) -> dict:
    body = {
        "address_id": address.id,
        "delivery_slot": slot_value,
        "payment_method": "cod",
    }
    body.update(overrides)
    return body


class TestPlaceCodOrder:
    def test_creates_the_order(
        self,
        client: TestClient,
        customer: User,
        ready_cart: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        response = client.post(
            ORDERS, json=order_body(address, slot_value), headers=auth_header(customer)
        )

        assert response.status_code == 201
        body = response.json()
        assert body["requires_payment"] is False
        assert body["payment"] is None

        order = body["order"]
        assert order["status"] == "placed"
        assert order["payment_method"] == "cod"
        assert order["payment_status"] == "pending"
        assert order["subtotal_paise"] == 50000
        assert order["delivery_fee_paise"] == 2000     # 4.2 km
        assert order["total_paise"] == 52000

    def test_order_number_is_human_readable(
        self,
        client: TestClient,
        customer: User,
        ready_cart: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        body = client.post(
            ORDERS, json=order_body(address, slot_value), headers=auth_header(customer)
        ).json()

        assert re.fullmatch(r"AM-\d{4}-\d{6}", body["order"]["order_number"])

    def test_snapshots_the_items(
        self,
        client: TestClient,
        customer: User,
        ready_cart: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        body = client.post(
            ORDERS, json=order_body(address, slot_value), headers=auth_header(customer)
        ).json()

        item = body["order"]["items"][0]
        assert item["product_name"] == "Button Mushrooms"
        assert item["variant_label"] == "1 kg"
        assert item["sku"] == "ORD-1KG"
        assert item["unit_price_paise"] == 25000
        assert item["qty"] == 2
        assert item["line_total_paise"] == 50000

    def test_snapshots_the_address(
        self,
        client: TestClient,
        customer: User,
        ready_cart: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        body = client.post(
            ORDERS, json=order_body(address, slot_value), headers=auth_header(customer)
        ).json()

        order = body["order"]
        assert order["contact_name"] == "Test Customer"
        assert order["address_area"] == "MVP Colony"
        assert order["address_pincode"] == "530017"
        assert order["distance_km"] == 4.2

    def test_item_snapshot_survives_a_later_price_change(
        self,
        client: TestClient,
        customer: User,
        ready_cart: ProductVariant,
        address: Address,
        slot_value: str,
        db: Session,
    ) -> None:
        number = client.post(
            ORDERS, json=order_body(address, slot_value), headers=auth_header(customer)
        ).json()["order"]["order_number"]

        ready_cart.price_paise = 40000
        ready_cart.mrp_paise = 45000
        db.flush()

        order = client.get(f"{ORDERS}/{number}", headers=auth_header(customer)).json()
        assert order["items"][0]["unit_price_paise"] == 25000
        assert order["total_paise"] == 52000

    def test_records_the_delivery_slot(
        self,
        client: TestClient,
        customer: User,
        ready_cart: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        body = client.post(
            ORDERS, json=order_body(address, slot_value), headers=auth_header(customer)
        ).json()

        expected_date, expected_key = slot_value.split(":")
        assert body["order"]["delivery_date"] == expected_date
        assert body["order"]["delivery_slot_key"] == expected_key
        assert body["order"]["delivery_slot_label"]

    def test_decrements_stock(
        self,
        client: TestClient,
        customer: User,
        ready_cart: ProductVariant,
        address: Address,
        slot_value: str,
        db: Session,
    ) -> None:
        client.post(ORDERS, json=order_body(address, slot_value), headers=auth_header(customer))

        db.refresh(ready_cart)
        assert ready_cart.stock_qty == 18

    def test_empties_the_cart(
        self,
        client: TestClient,
        customer: User,
        ready_cart: ProductVariant,
        address: Address,
        slot_value: str,
        db: Session,
    ) -> None:
        client.post(ORDERS, json=order_body(address, slot_value), headers=auth_header(customer))

        assert db.query(CartItem).count() == 0

    def test_starts_the_tracking_timeline(
        self,
        client: TestClient,
        customer: User,
        ready_cart: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        body = client.post(
            ORDERS, json=order_body(address, slot_value), headers=auth_header(customer)
        ).json()

        timeline = body["order"]["timeline"]
        assert len(timeline) == 1
        assert timeline[0]["status"] == "placed"
        assert timeline[0]["label"] == "Order placed"

    def test_stores_a_customer_note(
        self,
        client: TestClient,
        customer: User,
        ready_cart: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        body = client.post(
            ORDERS,
            json=order_body(address, slot_value, customer_note="Ring the bell twice"),
            headers=auth_header(customer),
        ).json()

        assert body["order"]["customer_note"] == "Ring the bell twice"

    def test_requires_authentication(
        self, client: TestClient, address: Address, slot_value: str
    ) -> None:
        assert client.post(ORDERS, json=order_body(address, slot_value)).status_code == 401


class TestPlacementRefusals:
    def test_empty_cart(
        self, client: TestClient, customer: User, address: Address, slot_value: str
    ) -> None:
        response = client.post(
            ORDERS, json=order_body(address, slot_value), headers=auth_header(customer)
        )

        assert response.status_code == 422
        assert response.json()["error"]["code"] == "cart_empty"

    def test_below_the_minimum_order(
        self,
        client: TestClient,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
        db: Session,
    ) -> None:
        pack.price_paise = 5000
        db.flush()
        client.post(
            f"{CART}/items", json={"variant_id": pack.id, "qty": 1}, headers=auth_header(customer)
        )

        response = client.post(
            ORDERS, json=order_body(address, slot_value), headers=auth_header(customer)
        )

        assert response.status_code == 409
        assert response.json()["error"]["code"] == "below_minimum_order"

    def test_unserviceable_address(
        self,
        client: TestClient,
        customer: User,
        ready_cart: ProductVariant,
        slot_value: str,
        db: Session,
    ) -> None:
        far = Address(
            user_id=customer.id,
            label="Village",
            contact_name="Test Customer",
            contact_phone="+919876543210",
            line1="Main Road",
            city="Anakapalle",
            state="Andhra Pradesh",
            pincode="531001",
            distance_km=32.1,
            is_serviceable=False,
        )
        db.add(far)
        db.flush()

        response = client.post(
            ORDERS, json=order_body(far, slot_value), headers=auth_header(customer)
        )

        assert response.status_code == 422
        assert response.json()["error"]["code"] == "address_not_serviceable"

    def test_someone_elses_address(
        self,
        client: TestClient,
        other_customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        headers = auth_header(other_customer)
        client.post(f"{CART}/items", json={"variant_id": pack.id, "qty": 2}, headers=headers)

        response = client.post(ORDERS, json=order_body(address, slot_value), headers=headers)

        assert response.status_code == 404
        assert response.json()["error"]["code"] == "address_not_found"

    def test_malformed_slot(
        self, client: TestClient, customer: User, ready_cart: ProductVariant, address: Address
    ) -> None:
        response = client.post(
            ORDERS,
            json=order_body(address, "tomorrow morning"),
            headers=auth_header(customer),
        )

        assert response.status_code == 422

    def test_slot_that_was_never_offered(
        self, client: TestClient, customer: User, ready_cart: ProductVariant, address: Address
    ) -> None:
        response = client.post(
            ORDERS,
            json=order_body(address, "2020-01-01:morning"),
            headers=auth_header(customer),
        )

        assert response.status_code == 422
        assert response.json()["error"]["code"] == "invalid_delivery_slot"

    def test_unknown_slot_key(
        self,
        client: TestClient,
        customer: User,
        ready_cart: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        day = slot_value.split(":")[0]

        response = client.post(
            ORDERS, json=order_body(address, f"{day}:midnight"), headers=auth_header(customer)
        )

        assert response.status_code == 422
        assert response.json()["error"]["code"] == "invalid_delivery_slot"

    def test_slot_beyond_the_booking_window(
        self,
        client: TestClient,
        customer: User,
        ready_cart: ProductVariant,
        address: Address,
    ) -> None:
        far_off = (date.today() + timedelta(days=60)).isoformat()

        response = client.post(
            ORDERS,
            json=order_body(address, f"{far_off}:morning"),
            headers=auth_header(customer),
        )

        assert response.status_code == 422

    def test_store_closed(
        self,
        client: TestClient,
        customer: User,
        ready_cart: ProductVariant,
        address: Address,
        slot_value: str,
        store_settings: StoreSettings,
    ) -> None:
        store_settings.is_store_open = False
        store_settings.closed_message = "Closed for Sankranti."

        response = client.post(
            ORDERS, json=order_body(address, slot_value), headers=auth_header(customer)
        )

        assert response.status_code == 409
        assert response.json()["error"]["code"] == "store_closed"
        assert "Sankranti" in response.json()["error"]["message"]

    def test_cod_disabled(
        self,
        client: TestClient,
        customer: User,
        ready_cart: ProductVariant,
        address: Address,
        slot_value: str,
        store_settings: StoreSettings,
    ) -> None:
        store_settings.cod_enabled = False

        response = client.post(
            ORDERS, json=order_body(address, slot_value), headers=auth_header(customer)
        )

        assert response.status_code == 422
        assert response.json()["error"]["code"] == "cod_unavailable"

    def test_cod_above_its_ceiling(
        self,
        client: TestClient,
        customer: User,
        ready_cart: ProductVariant,
        address: Address,
        slot_value: str,
        store_settings: StoreSettings,
    ) -> None:
        store_settings.cod_max_order_paise = 30000     # this order totals Rs 520

        response = client.post(
            ORDERS, json=order_body(address, slot_value), headers=auth_header(customer)
        )

        assert response.status_code == 422
        assert response.json()["error"]["code"] == "cod_limit_exceeded"

    def test_stock_sold_out_after_the_item_was_added(
        self,
        client: TestClient,
        customer: User,
        ready_cart: ProductVariant,
        address: Address,
        slot_value: str,
        db: Session,
    ) -> None:
        ready_cart.stock_qty = 0
        db.flush()

        response = client.post(
            ORDERS, json=order_body(address, slot_value), headers=auth_header(customer)
        )

        assert response.status_code == 409
        assert response.json()["error"]["code"] == "item_unavailable"

    def test_stock_reduced_below_the_requested_quantity(
        self,
        client: TestClient,
        customer: User,
        ready_cart: ProductVariant,
        address: Address,
        slot_value: str,
        db: Session,
    ) -> None:
        """Refuse rather than quietly delivering less than was ordered."""
        ready_cart.stock_qty = 1
        db.flush()

        response = client.post(
            ORDERS, json=order_body(address, slot_value), headers=auth_header(customer)
        )

        assert response.status_code == 409
        assert "Only 1" in response.json()["error"]["message"]

    def test_a_refused_order_leaves_nothing_behind(
        self,
        client: TestClient,
        customer: User,
        ready_cart: ProductVariant,
        address: Address,
        slot_value: str,
        db: Session,
    ) -> None:
        ready_cart.stock_qty = 0
        db.flush()

        client.post(ORDERS, json=order_body(address, slot_value), headers=auth_header(customer))

        assert db.query(Order).count() == 0
        assert db.query(CartItem).count() == 1     # cart is untouched


class TestOrderHistory:
    def _place(
        self, client: TestClient, customer: User, pack: ProductVariant, address: Address, slot: str
    ) -> str:
        headers = auth_header(customer)
        client.post(f"{CART}/items", json={"variant_id": pack.id, "qty": 2}, headers=headers)
        response = client.post(ORDERS, json=order_body(address, slot), headers=headers)
        assert response.status_code == 201
        return response.json()["order"]["order_number"]

    def test_lists_your_orders(
        self,
        client: TestClient,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        self._place(client, customer, pack, address, slot_value)

        response = client.get(ORDERS, headers=auth_header(customer))

        assert response.status_code == 200
        body = response.json()
        assert body["meta"]["total_items"] == 1
        assert body["items"][0]["summary_line"] == "Button Mushrooms 1 kg"

    def test_newest_first(
        self,
        client: TestClient,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        first = self._place(client, customer, pack, address, slot_value)
        second = self._place(client, customer, pack, address, slot_value)

        listed = client.get(ORDERS, headers=auth_header(customer)).json()["items"]

        assert [item["order_number"] for item in listed] == [second, first]

    def test_does_not_leak_other_customers_orders(
        self,
        client: TestClient,
        customer: User,
        other_customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        self._place(client, customer, pack, address, slot_value)

        theirs = client.get(ORDERS, headers=auth_header(other_customer)).json()

        assert theirs["items"] == []

    def test_paginates(
        self,
        client: TestClient,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        for _ in range(3):
            self._place(client, customer, pack, address, slot_value)

        page = client.get(
            ORDERS, params={"page": 2, "page_size": 2}, headers=auth_header(customer)
        ).json()

        assert len(page["items"]) == 1
        assert page["meta"]["has_previous"] is True

    def test_active_only_filter(
        self,
        client: TestClient,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        number = self._place(client, customer, pack, address, slot_value)
        client.post(f"{ORDERS}/{number}/cancel", json={}, headers=auth_header(customer))

        active = client.get(
            ORDERS, params={"active_only": True}, headers=auth_header(customer)
        ).json()

        assert active["items"] == []

    def test_reads_one_order_by_number(
        self,
        client: TestClient,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        number = self._place(client, customer, pack, address, slot_value)

        response = client.get(f"{ORDERS}/{number}", headers=auth_header(customer))

        assert response.status_code == 200
        assert response.json()["order_number"] == number
        assert response.json()["is_active"] is True

    def test_another_customer_cannot_read_it(
        self,
        client: TestClient,
        customer: User,
        other_customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        number = self._place(client, customer, pack, address, slot_value)

        response = client.get(f"{ORDERS}/{number}", headers=auth_header(other_customer))

        assert response.status_code == 404
        assert response.json()["error"]["code"] == "order_not_found"

    def test_an_admin_can_read_any_order(
        self,
        client: TestClient,
        customer: User,
        admin_user: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        number = self._place(client, customer, pack, address, slot_value)

        response = client.get(f"{ORDERS}/{number}", headers=auth_header(admin_user))

        assert response.status_code == 200

    def test_unknown_number_is_404(self, client: TestClient, customer: User) -> None:
        response = client.get(f"{ORDERS}/AM-2026-999999", headers=auth_header(customer))

        assert response.status_code == 404


class TestCustomerCancellation:
    def _place(
        self, client: TestClient, customer: User, pack: ProductVariant, address: Address, slot: str
    ) -> str:
        headers = auth_header(customer)
        client.post(f"{CART}/items", json={"variant_id": pack.id, "qty": 2}, headers=headers)
        return client.post(ORDERS, json=order_body(address, slot), headers=headers).json()[
            "order"
        ]["order_number"]

    def test_cancels_a_newly_placed_order(
        self,
        client: TestClient,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        number = self._place(client, customer, pack, address, slot_value)

        response = client.post(
            f"{ORDERS}/{number}/cancel",
            json={"reason": "Ordered by mistake"},
            headers=auth_header(customer),
        )

        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "cancelled"
        assert body["cancellation_reason"] == "Ordered by mistake"
        assert body["can_customer_cancel"] is False

    def test_puts_the_stock_back(
        self,
        client: TestClient,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
        db: Session,
    ) -> None:
        number = self._place(client, customer, pack, address, slot_value)
        db.refresh(pack)
        assert pack.stock_qty == 18

        client.post(f"{ORDERS}/{number}/cancel", json={}, headers=auth_header(customer))

        db.refresh(pack)
        assert pack.stock_qty == 20

    def test_adds_a_timeline_entry(
        self,
        client: TestClient,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        number = self._place(client, customer, pack, address, slot_value)

        body = client.post(
            f"{ORDERS}/{number}/cancel", json={}, headers=auth_header(customer)
        ).json()

        assert [event["status"] for event in body["timeline"]] == ["placed", "cancelled"]

    def test_cannot_cancel_twice(
        self,
        client: TestClient,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        number = self._place(client, customer, pack, address, slot_value)
        headers = auth_header(customer)
        client.post(f"{ORDERS}/{number}/cancel", json={}, headers=headers)

        response = client.post(f"{ORDERS}/{number}/cancel", json={}, headers=headers)

        assert response.status_code == 409
        assert response.json()["error"]["code"] == "cancellation_not_allowed"

    def test_cancelling_twice_does_not_inflate_stock(
        self,
        client: TestClient,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
        db: Session,
    ) -> None:
        number = self._place(client, customer, pack, address, slot_value)
        headers = auth_header(customer)
        client.post(f"{ORDERS}/{number}/cancel", json={}, headers=headers)
        client.post(f"{ORDERS}/{number}/cancel", json={}, headers=headers)

        db.refresh(pack)
        assert pack.stock_qty == 20

    def test_cannot_cancel_once_the_shop_has_accepted(
        self,
        client: TestClient,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
        db: Session,
        admin_user: User,
    ) -> None:
        number = self._place(client, customer, pack, address, slot_value)
        order = db.query(Order).filter_by(order_number=number).one()
        order_service.apply_status(db, order, OrderStatus.ACCEPTED, actor=admin_user)
        db.flush()

        response = client.post(
            f"{ORDERS}/{number}/cancel", json={}, headers=auth_header(customer)
        )

        assert response.status_code == 409
        assert "call the store" in response.json()["error"]["message"]

    def test_cannot_cancel_someone_elses_order(
        self,
        client: TestClient,
        customer: User,
        other_customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
    ) -> None:
        number = self._place(client, customer, pack, address, slot_value)

        response = client.post(
            f"{ORDERS}/{number}/cancel", json={}, headers=auth_header(other_customer)
        )

        assert response.status_code == 404


class TestStatusMachine:
    """The transition rules, exercised through the service the admin will use."""

    def _order(
        self, client: TestClient, customer: User, pack: ProductVariant, address: Address, slot: str,
        db: Session,
    ) -> Order:
        headers = auth_header(customer)
        client.post(f"{CART}/items", json={"variant_id": pack.id, "qty": 2}, headers=headers)
        number = client.post(ORDERS, json=order_body(address, slot), headers=headers).json()[
            "order"
        ]["order_number"]
        return db.query(Order).filter_by(order_number=number).one()

    def test_walks_the_happy_path(
        self,
        client: TestClient,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
        db: Session,
        admin_user: User,
    ) -> None:
        order = self._order(client, customer, pack, address, slot_value, db)

        for status in (
            OrderStatus.ACCEPTED,
            OrderStatus.PACKED,
            OrderStatus.OUT_FOR_DELIVERY,
            OrderStatus.DELIVERED,
        ):
            order_service.apply_status(db, order, status, actor=admin_user)

        assert order.status == OrderStatus.DELIVERED
        assert order.accepted_at is not None
        assert order.packed_at is not None
        assert order.out_for_delivery_at is not None
        assert order.delivered_at is not None
        assert order.closed_at is not None

    def test_refuses_to_skip_the_queue(
        self,
        client: TestClient,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
        db: Session,
        admin_user: User,
    ) -> None:
        from app.core.errors import ConflictError

        order = self._order(client, customer, pack, address, slot_value, db)

        with pytest.raises(ConflictError) as excinfo:
            order_service.apply_status(db, order, OrderStatus.DELIVERED, actor=admin_user)

        assert excinfo.value.code == "invalid_status_transition"

    def test_refuses_to_move_a_delivered_order(
        self,
        client: TestClient,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
        db: Session,
        admin_user: User,
    ) -> None:
        from app.core.errors import ConflictError

        order = self._order(client, customer, pack, address, slot_value, db)
        for status in (
            OrderStatus.ACCEPTED,
            OrderStatus.PACKED,
            OrderStatus.OUT_FOR_DELIVERY,
            OrderStatus.DELIVERED,
        ):
            order_service.apply_status(db, order, status, actor=admin_user)

        with pytest.raises(ConflictError):
            order_service.apply_status(db, order, OrderStatus.CANCELLED, actor=admin_user)

    def test_every_change_is_recorded(
        self,
        client: TestClient,
        customer: User,
        pack: ProductVariant,
        address: Address,
        slot_value: str,
        db: Session,
        admin_user: User,
    ) -> None:
        order = self._order(client, customer, pack, address, slot_value, db)
        order_service.apply_status(db, order, OrderStatus.ACCEPTED, actor=admin_user)
        order_service.apply_status(db, order, OrderStatus.PACKED, actor=admin_user)

        db.refresh(order)
        assert [event.to_status for event in order.status_events] == [
            OrderStatus.PLACED,
            OrderStatus.ACCEPTED,
            OrderStatus.PACKED,
        ]
        assert order.status_events[-1].changed_by_user_id == admin_user.id


class TestOrderNumber:
    def test_pads_to_six_digits(self) -> None:
        from datetime import datetime, timezone

        when = datetime(2026, 9, 14, tzinfo=timezone.utc)

        assert order_service.build_order_number(1, when=when) == "AM-2026-000001"
        assert order_service.build_order_number(123456, when=when) == "AM-2026-123456"

    def test_uses_the_year(self) -> None:
        from datetime import datetime, timezone

        when = datetime(2027, 1, 1, tzinfo=timezone.utc)

        assert order_service.build_order_number(7, when=when).startswith("AM-2027-")
