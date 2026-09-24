"""Cart endpoints: adding, updating, quoting against an address, and merging."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Address, CartItem, Product, ProductVariant, Unit, User
from tests.test_auth import auth_header

CART = "/api/v1/cart"
QUOTE = f"{CART}/quote"


@pytest.fixture
def packs(db: Session, product: Product) -> dict[str, ProductVariant]:
    """Rs 45 (60 in stock) and Rs 99 (40 in stock)."""
    small = ProductVariant(
        product_id=product.id, label="200 g", sku="C-200", unit=Unit.GRAM,
        unit_value=200, price_paise=4500, mrp_paise=5500, stock_qty=60,
    )
    large = ProductVariant(
        product_id=product.id, label="500 g", sku="C-500", unit=Unit.GRAM,
        unit_value=500, price_paise=9900, mrp_paise=12000, stock_qty=40,
    )
    db.add_all([small, large])
    db.flush()
    return {"small": small, "large": large}


@pytest.fixture
def far_address(db: Session, customer: User) -> Address:
    """Anakapalle: outside the 20 km radius."""
    address = Address(
        user_id=customer.id,
        label="Village",
        contact_name="Test Customer",
        contact_phone="+919876543210",
        line1="Main Road",
        city="Anakapalle",
        state="Andhra Pradesh",
        pincode="531001",
        latitude=17.69,
        longitude=83.0,
        distance_km=32.1,
        is_serviceable=False,
    )
    db.add(address)
    db.flush()
    return address


def add_to_cart(client: TestClient, headers: dict, variant: ProductVariant, qty: int = 1):
    """Add a pack to the cart and return the response."""
    return client.post(
        CART + "/items", json={"variant_id": variant.id, "qty": qty}, headers=headers
    )


def codes(body: dict) -> set[str]:
    return {blocker["code"] for blocker in body["blockers"]}


class TestViewCart:
    def test_new_cart_is_empty(self, client: TestClient, customer: User) -> None:
        response = client.get(CART, headers=auth_header(customer))

        assert response.status_code == 200
        body = response.json()
        assert body["lines"] == []
        assert body["subtotal_paise"] == 0
        assert body["item_count"] == 0
        assert "cart_empty" in codes(body)

    def test_requires_authentication(self, client: TestClient) -> None:
        assert client.get(CART).status_code == 401

    def test_no_delivery_fee_before_an_address_is_chosen(
        self, client: TestClient, customer: User, packs: dict
    ) -> None:
        headers = auth_header(customer)
        add_to_cart(client, headers, packs["large"], 3)

        body = client.get(CART, headers=headers).json()

        assert body["delivery_fee_paise"] == 0
        assert body["distance_km"] is None
        assert "address_required" not in codes(body)


class TestAddItem:
    def test_adds_a_line_and_returns_the_priced_cart(
        self, client: TestClient, customer: User, packs: dict
    ) -> None:
        response = client.post(
            CART + "/items",
            json={"variant_id": packs["small"].id, "qty": 2},
            headers=auth_header(customer),
        )

        assert response.status_code == 201
        body = response.json()
        assert len(body["lines"]) == 1
        line = body["lines"][0]
        assert line["qty"] == 2
        assert line["unit_price_paise"] == 4500
        assert line["line_total_paise"] == 9000
        assert line["savings_paise"] == 2000     # Rs 55 MRP less Rs 45, twice
        assert body["subtotal_paise"] == 9000

    def test_defaults_to_one(self, client: TestClient, customer: User, packs: dict) -> None:
        body = client.post(
            CART + "/items", json={"variant_id": packs["small"].id}, headers=auth_header(customer)
        ).json()

        assert body["lines"][0]["qty"] == 1

    def test_adding_the_same_pack_again_tops_up_the_quantity(
        self, client: TestClient, customer: User, packs: dict
    ) -> None:
        headers = auth_header(customer)
        add_to_cart(client, headers, packs["small"], 2)

        body = client.post(
            CART + "/items", json={"variant_id": packs["small"].id, "qty": 3}, headers=headers
        ).json()

        assert len(body["lines"]) == 1
        assert body["lines"][0]["qty"] == 5

    def test_different_packs_are_separate_lines(
        self, client: TestClient, customer: User, packs: dict
    ) -> None:
        headers = auth_header(customer)
        client.post(CART + "/items", json={"variant_id": packs["small"].id}, headers=headers)

        body = client.post(
            CART + "/items", json={"variant_id": packs["large"].id}, headers=headers
        ).json()

        assert len(body["lines"]) == 2

    def test_caps_at_the_available_stock(
        self, client: TestClient, customer: User, packs: dict, db: Session
    ) -> None:
        packs["small"].stock_qty = 3
        db.flush()

        body = client.post(
            CART + "/items",
            json={"variant_id": packs["small"].id, "qty": 10},
            headers=auth_header(customer),
        ).json()

        assert body["lines"][0]["qty"] == 3

    def test_caps_at_the_per_order_maximum(
        self, client: TestClient, customer: User, packs: dict, db: Session
    ) -> None:
        packs["small"].max_order_qty = 4
        db.flush()

        body = client.post(
            CART + "/items",
            json={"variant_id": packs["small"].id, "qty": 10},
            headers=auth_header(customer),
        ).json()

        assert body["lines"][0]["qty"] == 4

    def test_refuses_when_already_holding_everything_available(
        self, client: TestClient, customer: User, packs: dict, db: Session
    ) -> None:
        packs["small"].stock_qty = 2
        db.flush()
        headers = auth_header(customer)
        add_to_cart(client, headers, packs["small"], 2)

        response = client.post(
            CART + "/items", json={"variant_id": packs["small"].id, "qty": 1}, headers=headers
        )

        assert response.status_code == 409
        assert response.json()["error"]["code"] == "quantity_unavailable"

    def test_refuses_a_sold_out_pack(
        self, client: TestClient, customer: User, packs: dict, db: Session
    ) -> None:
        packs["small"].stock_qty = 0
        db.flush()

        response = client.post(
            CART + "/items",
            json={"variant_id": packs["small"].id},
            headers=auth_header(customer),
        )

        assert response.status_code == 409
        assert response.json()["error"]["code"] == "out_of_stock"

    def test_refuses_a_withdrawn_pack(
        self, client: TestClient, customer: User, packs: dict, db: Session
    ) -> None:
        packs["small"].is_active = False
        db.flush()

        response = client.post(
            CART + "/items",
            json={"variant_id": packs["small"].id},
            headers=auth_header(customer),
        )

        assert response.status_code == 409
        assert response.json()["error"]["code"] == "item_unavailable"

    def test_unknown_variant_is_404(self, client: TestClient, customer: User) -> None:
        response = client.post(
            CART + "/items", json={"variant_id": 999999}, headers=auth_header(customer)
        )

        assert response.status_code == 404

    def test_rejects_a_zero_quantity(
        self, client: TestClient, customer: User, packs: dict
    ) -> None:
        response = client.post(
            CART + "/items",
            json={"variant_id": packs["small"].id, "qty": 0},
            headers=auth_header(customer),
        )

        assert response.status_code == 422

    def test_carts_are_per_customer(
        self, client: TestClient, customer: User, other_customer: User, packs: dict
    ) -> None:
        client.post(
            CART + "/items", json={"variant_id": packs["small"].id}, headers=auth_header(customer)
        )

        theirs = client.get(CART, headers=auth_header(other_customer)).json()

        assert theirs["lines"] == []


class TestUpdateAndRemove:
    def test_sets_an_exact_quantity(
        self, client: TestClient, customer: User, packs: dict
    ) -> None:
        headers = auth_header(customer)
        add_to_cart(client, headers, packs["small"], 2)

        body = client.patch(
            f"{CART}/items/{packs['small'].id}", json={"qty": 5}, headers=headers
        ).json()

        assert body["lines"][0]["qty"] == 5
        assert body["subtotal_paise"] == 22500

    def test_zero_removes_the_line(
        self, client: TestClient, customer: User, packs: dict
    ) -> None:
        headers = auth_header(customer)
        add_to_cart(client, headers, packs["small"], 2)

        body = client.patch(
            f"{CART}/items/{packs['small'].id}", json={"qty": 0}, headers=headers
        ).json()

        assert body["lines"] == []

    def test_refuses_more_than_is_available(
        self, client: TestClient, customer: User, packs: dict, db: Session
    ) -> None:
        packs["small"].stock_qty = 3
        db.flush()
        headers = auth_header(customer)
        add_to_cart(client, headers, packs["small"], 2)

        response = client.patch(
            f"{CART}/items/{packs['small'].id}", json={"qty": 9}, headers=headers
        )

        assert response.status_code == 409
        assert response.json()["error"]["details"]["available_qty"] == 3

    def test_updating_an_item_not_in_the_cart_is_404(
        self, client: TestClient, customer: User, packs: dict
    ) -> None:
        response = client.patch(
            f"{CART}/items/{packs['small'].id}", json={"qty": 2}, headers=auth_header(customer)
        )

        assert response.status_code == 404

    def test_removes_an_item(self, client: TestClient, customer: User, packs: dict) -> None:
        headers = auth_header(customer)
        client.post(CART + "/items", json={"variant_id": packs["small"].id}, headers=headers)

        body = client.delete(f"{CART}/items/{packs['small'].id}", headers=headers).json()

        assert body["lines"] == []

    def test_empties_the_whole_cart(
        self, client: TestClient, customer: User, packs: dict
    ) -> None:
        headers = auth_header(customer)
        client.post(CART + "/items", json={"variant_id": packs["small"].id}, headers=headers)
        client.post(CART + "/items", json={"variant_id": packs["large"].id}, headers=headers)

        assert client.delete(CART, headers=headers).status_code == 200
        assert client.get(CART, headers=headers).json()["lines"] == []

    def test_cannot_touch_another_customers_cart(
        self, client: TestClient, customer: User, other_customer: User, packs: dict
    ) -> None:
        client.post(
            CART + "/items", json={"variant_id": packs["small"].id}, headers=auth_header(customer)
        )

        response = client.patch(
            f"{CART}/items/{packs['small'].id}",
            json={"qty": 9},
            headers=auth_header(other_customer),
        )

        assert response.status_code == 404


class TestLivePricing:
    def test_price_change_is_picked_up_on_the_next_read(
        self, client: TestClient, customer: User, packs: dict, db: Session
    ) -> None:
        headers = auth_header(customer)
        add_to_cart(client, headers, packs["small"], 2)

        packs["small"].price_paise = 5000
        packs["small"].mrp_paise = 6000
        db.flush()

        body = client.get(CART, headers=headers).json()

        assert body["lines"][0]["unit_price_paise"] == 5000
        assert body["subtotal_paise"] == 10000

    def test_selling_out_after_adding_is_flagged_not_hidden(
        self, client: TestClient, customer: User, packs: dict, db: Session
    ) -> None:
        headers = auth_header(customer)
        add_to_cart(client, headers, packs["small"], 2)

        packs["small"].stock_qty = 0
        db.flush()

        body = client.get(CART, headers=headers).json()

        assert body["lines"][0]["issue"] == "out_of_stock"
        assert body["lines"][0]["qty"] == 0
        assert body["subtotal_paise"] == 0
        assert "item_unavailable" in codes(body)

    def test_partial_stock_reduces_the_line_and_warns(
        self, client: TestClient, customer: User, packs: dict, db: Session
    ) -> None:
        headers = auth_header(customer)
        add_to_cart(client, headers, packs["small"], 5)

        packs["small"].stock_qty = 2
        db.flush()

        body = client.get(CART, headers=headers).json()
        line = body["lines"][0]

        assert line["requested_qty"] == 5
        assert line["qty"] == 2
        assert line["issue"] == "reduced"
        assert "item_unavailable" in codes(body)


class TestQuote:
    def _fill(self, client: TestClient, headers: dict, packs: dict, qty: int = 3) -> None:
        client.post(
            CART + "/items", json={"variant_id": packs["large"].id, "qty": qty}, headers=headers
        )

    def test_quote_against_a_nearby_address(
        self, client: TestClient, customer: User, packs: dict, address: Address
    ) -> None:
        headers = auth_header(customer)
        self._fill(client, headers, packs)

        response = client.post(QUOTE, json={"address_id": address.id}, headers=headers)

        assert response.status_code == 200
        body = response.json()
        assert body["subtotal_paise"] == 29700
        assert body["delivery_fee_paise"] == 2000     # 4.2 km, cheapest tier
        assert body["total_paise"] == 31700
        assert body["distance_km"] == 4.2
        assert body["can_checkout"] is True
        assert body["blockers"] == []

    def test_quote_waives_the_fee_above_the_threshold(
        self, client: TestClient, customer: User, packs: dict, address: Address
    ) -> None:
        headers = auth_header(customer)
        self._fill(client, headers, packs, qty=9)     # Rs 891

        body = client.post(QUOTE, json={"address_id": address.id}, headers=headers).json()

        assert body["delivery_fee_waived"] is True
        assert body["delivery_fee_paise"] == 0
        assert body["total_paise"] == 89100

    def test_quote_reports_the_gap_to_free_delivery(
        self, client: TestClient, customer: User, packs: dict, address: Address
    ) -> None:
        headers = auth_header(customer)
        self._fill(client, headers, packs, qty=5)     # Rs 495

        body = client.post(QUOTE, json={"address_id": address.id}, headers=headers).json()

        assert body["amount_to_free_delivery_paise"] == 30500

    def test_quote_blocks_an_unserviceable_address(
        self, client: TestClient, customer: User, packs: dict, far_address: Address
    ) -> None:
        headers = auth_header(customer)
        self._fill(client, headers, packs)

        body = client.post(QUOTE, json={"address_id": far_address.id}, headers=headers).json()

        assert body["can_checkout"] is False
        assert "address_not_serviceable" in codes(body)

    def test_quote_without_an_address_asks_for_one(
        self, client: TestClient, customer: User, packs: dict
    ) -> None:
        headers = auth_header(customer)
        self._fill(client, headers, packs)

        body = client.post(QUOTE, json={}, headers=headers).json()

        assert "address_required" in codes(body)
        assert body["can_checkout"] is False

    def test_quote_blocks_below_the_minimum_order(
        self, client: TestClient, customer: User, packs: dict, address: Address
    ) -> None:
        headers = auth_header(customer)
        client.post(CART + "/items", json={"variant_id": packs["small"].id}, headers=headers)

        body = client.post(QUOTE, json={"address_id": address.id}, headers=headers).json()

        assert body["meets_minimum"] is False
        assert body["shortfall_paise"] == 15500
        assert "below_minimum_order" in codes(body)

    def test_quote_rejects_someone_elses_address(
        self,
        client: TestClient,
        customer: User,
        other_customer: User,
        packs: dict,
        address: Address,
    ) -> None:
        headers = auth_header(other_customer)
        self._fill(client, headers, packs)

        response = client.post(QUOTE, json={"address_id": address.id}, headers=headers)

        assert response.status_code == 404
        assert response.json()["error"]["code"] == "address_not_found"

    def test_quote_blocks_when_the_store_is_closed(
        self, client: TestClient, customer: User, packs: dict, address: Address, store_settings
    ) -> None:
        headers = auth_header(customer)
        self._fill(client, headers, packs)
        store_settings.is_store_open = False

        body = client.post(QUOTE, json={"address_id": address.id}, headers=headers).json()

        assert "store_closed" in codes(body)
        assert body["can_checkout"] is False

    def test_quote_lists_the_payment_methods_on_offer(
        self, client: TestClient, customer: User, packs: dict, address: Address
    ) -> None:
        headers = auth_header(customer)
        self._fill(client, headers, packs)

        body = client.post(QUOTE, json={"address_id": address.id}, headers=headers).json()

        assert body["available_payment_methods"] == ["razorpay", "cod"]


class TestMergeGuestCart:
    def test_merges_browser_lines_into_the_account_cart(
        self, client: TestClient, customer: User, packs: dict
    ) -> None:
        response = client.post(
            CART + "/merge",
            json={"lines": [{"variant_id": packs["small"].id, "qty": 2}]},
            headers=auth_header(customer),
        )

        assert response.status_code == 200
        assert response.json()["lines"][0]["qty"] == 2

    def test_keeps_the_larger_quantity_by_default(
        self, client: TestClient, customer: User, packs: dict
    ) -> None:
        headers = auth_header(customer)
        add_to_cart(client, headers, packs["small"], 5)

        body = client.post(
            CART + "/merge",
            json={"lines": [{"variant_id": packs["small"].id, "qty": 2}]},
            headers=headers,
        ).json()

        assert body["lines"][0]["qty"] == 5

    def test_can_add_the_quantities_together(
        self, client: TestClient, customer: User, packs: dict
    ) -> None:
        headers = auth_header(customer)
        add_to_cart(client, headers, packs["small"], 5)

        body = client.post(
            CART + "/merge",
            json={"lines": [{"variant_id": packs["small"].id, "qty": 2}], "strategy": "sum"},
            headers=headers,
        ).json()

        assert body["lines"][0]["qty"] == 7

    def test_merge_respects_available_stock(
        self, client: TestClient, customer: User, packs: dict, db: Session
    ) -> None:
        packs["small"].stock_qty = 3
        db.flush()

        body = client.post(
            CART + "/merge",
            json={"lines": [{"variant_id": packs["small"].id, "qty": 9}]},
            headers=auth_header(customer),
        ).json()

        assert body["lines"][0]["qty"] == 3

    def test_merge_skips_items_that_have_gone(
        self, client: TestClient, customer: User, packs: dict, db: Session
    ) -> None:
        packs["small"].stock_qty = 0
        db.flush()

        body = client.post(
            CART + "/merge",
            json={
                "lines": [
                    {"variant_id": packs["small"].id, "qty": 1},
                    {"variant_id": packs["large"].id, "qty": 2},
                ]
            },
            headers=auth_header(customer),
        ).json()

        assert [line["variant_id"] for line in body["lines"]] == [packs["large"].id]

    def test_merge_ignores_unknown_variants(
        self, client: TestClient, customer: User, packs: dict
    ) -> None:
        response = client.post(
            CART + "/merge",
            json={"lines": [{"variant_id": 999999, "qty": 1}]},
            headers=auth_header(customer),
        )

        assert response.status_code == 200
        assert response.json()["lines"] == []

    def test_merging_an_empty_list_is_harmless(
        self, client: TestClient, customer: User, packs: dict
    ) -> None:
        headers = auth_header(customer)
        add_to_cart(client, headers, packs["small"], 2)

        body = client.post(CART + "/merge", json={"lines": []}, headers=headers).json()

        assert body["lines"][0]["qty"] == 2


class TestGuestPreview:
    """Pricing a browser-held cart, before the visitor has an account."""

    def test_prices_guest_lines_without_signing_in(
        self, client: TestClient, packs: dict
    ) -> None:
        response = client.post(
            f"{CART}/preview",
            json={"lines": [{"variant_id": packs["large"].id, "qty": 3}]},
        )

        assert response.status_code == 200
        body = response.json()
        assert body["subtotal_paise"] == 29700
        assert body["item_count"] == 3
        assert body["delivery_fee_paise"] == 0      # no address yet
        assert "address_required" not in codes(body)

    def test_warns_below_the_minimum_order(self, client: TestClient, packs: dict) -> None:
        body = client.post(
            f"{CART}/preview", json={"lines": [{"variant_id": packs["small"].id, "qty": 1}]}
        ).json()

        assert body["meets_minimum"] is False
        assert "below_minimum_order" in codes(body)

    def test_skips_items_that_have_left_the_catalog(
        self, client: TestClient, packs: dict, db: Session
    ) -> None:
        packs["small"].is_active = False
        db.flush()

        body = client.post(
            f"{CART}/preview",
            json={
                "lines": [
                    {"variant_id": packs["small"].id, "qty": 1},
                    {"variant_id": packs["large"].id, "qty": 2},
                ]
            },
        ).json()

        assert [line["variant_id"] for line in body["lines"]] == [packs["large"].id]

    def test_ignores_unknown_variants(self, client: TestClient, packs: dict) -> None:
        body = client.post(
            f"{CART}/preview", json={"lines": [{"variant_id": 999999, "qty": 1}]}
        ).json()

        assert body["lines"] == []
        assert "cart_empty" in codes(body)

    def test_saves_nothing(self, client: TestClient, packs: dict, db: Session) -> None:
        client.post(
            f"{CART}/preview", json={"lines": [{"variant_id": packs["large"].id, "qty": 2}]}
        )

        assert db.query(CartItem).count() == 0


class TestDeliveryOptions:
    def test_lists_dates_and_slots(self, client: TestClient, customer: User) -> None:
        response = client.get(f"{CART}/delivery-options", headers=auth_header(customer))

        assert response.status_code == 200
        body = response.json()
        assert body["cutoff_time"] == "20:00"
        assert body["same_day_delivery"] is False
        assert len(body["slots"]) > 0
        assert {slot["slot_key"] for slot in body["slots"]} == {"morning", "evening"}

    def test_slot_values_are_round_trippable(
        self, client: TestClient, customer: User
    ) -> None:
        body = client.get(f"{CART}/delivery-options", headers=auth_header(customer)).json()
        first = body["slots"][0]

        assert first["value"] == f"{first['date']}:{first['slot_key']}"

    def test_requires_authentication(self, client: TestClient) -> None:
        assert client.get(f"{CART}/delivery-options").status_code == 401


class TestCartPersistence:
    def test_cart_survives_across_requests(
        self, client: TestClient, customer: User, packs: dict, db: Session
    ) -> None:
        headers = auth_header(customer)
        add_to_cart(client, headers, packs["small"], 2)

        assert db.query(CartItem).count() == 1
        assert client.get(CART, headers=headers).json()["lines"][0]["qty"] == 2
