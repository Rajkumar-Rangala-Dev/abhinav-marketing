"""The pricing rules: fee tiers, free-delivery waiver, minimum order, slots.

These are the numbers the business agreed to, so they are pinned exactly:
minimum order Rs 200, fee Rs 20 up to 5 km, Rs 40 for 5-10 km, Rs 60 for
10-20 km, free delivery above Rs 800.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

import pytest
from sqlalchemy.orm import Session

from app.models import Product, ProductVariant, StoreSettings, Unit
from app.services.pricing import (
    ADDRESS_NOT_SERVICEABLE,
    ADDRESS_REQUIRED,
    BELOW_MINIMUM,
    CART_EMPTY,
    ITEM_UNAVAILABLE,
    STORE_CLOSED,
    available_slots,
    compute_quote,
    delivery_fee_for,
    find_slot,
    price_line,
)


@pytest.fixture
def variants(db: Session, product: Product) -> dict[str, ProductVariant]:
    """Rs 45 (60 in stock) and Rs 99 (40 in stock) packs."""
    small = ProductVariant(
        product_id=product.id, label="200 g", sku="P-200", unit=Unit.GRAM,
        unit_value=200, price_paise=4500, mrp_paise=5500, stock_qty=60,
    )
    large = ProductVariant(
        product_id=product.id, label="500 g", sku="P-500", unit=Unit.GRAM,
        unit_value=500, price_paise=9900, mrp_paise=12000, stock_qty=40,
    )
    db.add_all([small, large])
    db.flush()
    return {"small": small, "large": large}


def blocker_codes(quote) -> set[str]:
    return {blocker.code for blocker in quote.blockers}


class TestPriceLine:
    def test_prices_from_the_live_variant(self, variants: dict) -> None:
        line = price_line(variants["small"], 3)

        assert line.unit_price_paise == 4500
        assert line.qty == 3
        assert line.line_total_paise == 13500
        assert line.issue is None

    def test_clamps_to_available_stock(self, db: Session, variants: dict) -> None:
        variants["small"].stock_qty = 2
        db.flush()

        line = price_line(variants["small"], 5)

        assert line.qty == 2
        assert line.requested_qty == 5
        assert line.issue == "reduced"

    def test_clamps_to_the_per_order_maximum(self, db: Session, variants: dict) -> None:
        variants["small"].max_order_qty = 4
        db.flush()

        line = price_line(variants["small"], 10)

        assert line.qty == 4
        assert line.issue == "reduced"

    def test_sold_out_variant_yields_zero_quantity(self, db: Session, variants: dict) -> None:
        variants["small"].stock_qty = 0
        db.flush()

        line = price_line(variants["small"], 2)

        assert line.qty == 0
        assert line.issue == "out_of_stock"
        assert line.is_deliverable is False

    def test_deactivated_variant_is_not_deliverable(self, db: Session, variants: dict) -> None:
        variants["small"].is_active = False
        db.flush()

        line = price_line(variants["small"], 1)

        assert line.issue == "out_of_stock"
        assert line.is_deliverable is False

    def test_tracks_the_mrp_saving(self, variants: dict) -> None:
        line = price_line(variants["small"], 2)

        # Rs 55 MRP against Rs 45 paid, twice over.
        assert line.mrp_total_paise == 11000
        assert line.line_total_paise == 9000


class TestDeliveryFeeTiers:
    @pytest.mark.parametrize(
        ("distance_km", "expected_paise"),
        [
            (0.0, 2000),
            (0.4, 2000),
            (4.99, 2000),
            (5.0, 2000),     # boundary belongs to the cheaper tier
            (5.01, 4000),
            (7.5, 4000),
            (9.99, 4000),
            (10.0, 4000),    # boundary belongs to the cheaper tier
            (10.01, 6000),
            (15.0, 6000),
            (19.99, 6000),
            (20.0, 6000),
        ],
    )
    def test_fee_by_distance(
        self, store_settings: StoreSettings, distance_km: float, expected_paise: int
    ) -> None:
        fee, waived = delivery_fee_for(
            store_settings, subtotal_paise=30000, distance_km=distance_km
        )

        assert fee == expected_paise
        assert waived is False

    def test_no_fee_when_the_distance_is_unknown(self, store_settings: StoreSettings) -> None:
        fee, waived = delivery_fee_for(store_settings, subtotal_paise=30000, distance_km=None)

        assert fee == 0
        assert waived is False

    def test_free_delivery_above_the_threshold(self, store_settings: StoreSettings) -> None:
        fee, waived = delivery_fee_for(store_settings, subtotal_paise=80000, distance_km=15.0)

        assert fee == 0
        assert waived is True

    def test_threshold_is_inclusive(self, store_settings: StoreSettings) -> None:
        """Exactly Rs 800 earns free delivery."""
        fee, waived = delivery_fee_for(store_settings, subtotal_paise=80000, distance_km=4.0)

        assert waived is True

    def test_one_paisa_below_the_threshold_still_pays(
        self, store_settings: StoreSettings
    ) -> None:
        fee, waived = delivery_fee_for(store_settings, subtotal_paise=79999, distance_km=4.0)

        assert fee == 2000
        assert waived is False

    def test_free_delivery_can_be_switched_off(self, store_settings: StoreSettings) -> None:
        store_settings.free_delivery_threshold_paise = None

        fee, waived = delivery_fee_for(store_settings, subtotal_paise=500000, distance_km=4.0)

        assert fee == 2000
        assert waived is False

    def test_admin_can_change_the_tiers(self, store_settings: StoreSettings) -> None:
        store_settings.delivery_fee_tiers = [
            {"max_km": 8.0, "fee_paise": 1500},
            {"max_km": 20.0, "fee_paise": 3500},
        ]

        assert delivery_fee_for(store_settings, subtotal_paise=30000, distance_km=7.0)[0] == 1500
        assert delivery_fee_for(store_settings, subtotal_paise=30000, distance_km=12.0)[0] == 3500


class TestComputeQuote:
    def test_totals_a_simple_order(
        self, store_settings: StoreSettings, variants: dict
    ) -> None:
        lines = [price_line(variants["large"], 3)]   # 3 x Rs 99 = Rs 297

        quote = compute_quote(
            store_settings, lines, distance_km=4.0, is_serviceable=True, address_selected=True
        )

        assert quote.subtotal_paise == 29700
        assert quote.delivery_fee_paise == 2000
        assert quote.total_paise == 31700
        assert quote.item_count == 3
        assert quote.can_checkout is True

    def test_reports_the_mrp_saving(
        self, store_settings: StoreSettings, variants: dict
    ) -> None:
        lines = [price_line(variants["large"], 3)]

        quote = compute_quote(
            store_settings, lines, distance_km=4.0, is_serviceable=True, address_selected=True
        )

        # Rs 120 MRP vs Rs 99 paid, three times.
        assert quote.savings_paise == 6300

    def test_free_delivery_zeroes_the_fee_and_says_so(
        self, store_settings: StoreSettings, variants: dict
    ) -> None:
        lines = [price_line(variants["large"], 9)]   # Rs 891, above Rs 800

        quote = compute_quote(
            store_settings, lines, distance_km=18.0, is_serviceable=True, address_selected=True
        )

        assert quote.delivery_fee_paise == 0
        assert quote.delivery_fee_waived is True
        assert quote.total_paise == quote.subtotal_paise

    def test_tells_the_customer_how_close_free_delivery_is(
        self, store_settings: StoreSettings, variants: dict
    ) -> None:
        lines = [price_line(variants["large"], 5)]   # Rs 495

        quote = compute_quote(
            store_settings, lines, distance_km=4.0, is_serviceable=True, address_selected=True
        )

        assert quote.amount_to_free_delivery_paise == 80000 - 49500

    def test_no_free_delivery_hint_for_an_empty_cart(
        self, store_settings: StoreSettings
    ) -> None:
        quote = compute_quote(store_settings, [], require_address=False)

        assert quote.amount_to_free_delivery_paise is None

    def test_blocks_below_the_minimum_order(
        self, store_settings: StoreSettings, variants: dict
    ) -> None:
        lines = [price_line(variants["small"], 2)]   # Rs 90, under Rs 200

        quote = compute_quote(
            store_settings, lines, distance_km=4.0, is_serviceable=True, address_selected=True
        )

        assert quote.meets_minimum is False
        assert quote.shortfall_paise == 20000 - 9000
        assert BELOW_MINIMUM in blocker_codes(quote)
        assert quote.can_checkout is False
        assert "\u20b9110" in next(
            b.message for b in quote.blockers if b.code == BELOW_MINIMUM
        )

    def test_exactly_the_minimum_is_allowed(
        self, db: Session, store_settings: StoreSettings, variants: dict
    ) -> None:
        variants["small"].price_paise = 20000
        # MRP must never sit below the selling price, so raise it too.
        variants["small"].mrp_paise = 22000
        db.flush()
        lines = [price_line(variants["small"], 1)]

        quote = compute_quote(
            store_settings, lines, distance_km=4.0, is_serviceable=True, address_selected=True
        )

        assert quote.meets_minimum is True
        assert quote.can_checkout is True

    def test_blocks_an_empty_cart(self, store_settings: StoreSettings) -> None:
        quote = compute_quote(store_settings, [], require_address=False)

        assert CART_EMPTY in blocker_codes(quote)
        assert quote.total_paise == 0

    def test_a_cart_whose_only_item_sold_out_names_the_item(
        self, db: Session, store_settings: StoreSettings, variants: dict
    ) -> None:
        """Not "your cart is empty": the customer can see the item on screen."""
        variants["small"].stock_qty = 0
        db.flush()

        quote = compute_quote(
            store_settings,
            [price_line(variants["small"], 2)],
            distance_km=4.0,
            is_serviceable=True,
            address_selected=True,
        )

        assert ITEM_UNAVAILABLE in blocker_codes(quote)
        assert CART_EMPTY not in blocker_codes(quote)
        assert "sold out" in next(
            b.message for b in quote.blockers if b.code == ITEM_UNAVAILABLE
        )

    def test_minimum_is_not_raised_when_nothing_is_deliverable(
        self, db: Session, store_settings: StoreSettings, variants: dict
    ) -> None:
        """One blocker per real problem; a shortfall on zero items is noise."""
        variants["small"].stock_qty = 0
        db.flush()

        quote = compute_quote(
            store_settings,
            [price_line(variants["small"], 2)],
            distance_km=4.0,
            is_serviceable=True,
            address_selected=True,
        )

        assert BELOW_MINIMUM not in blocker_codes(quote)

    def test_blocks_when_no_address_is_chosen(
        self, store_settings: StoreSettings, variants: dict
    ) -> None:
        lines = [price_line(variants["large"], 3)]

        quote = compute_quote(store_settings, lines, require_address=True)

        assert ADDRESS_REQUIRED in blocker_codes(quote)

    def test_cart_view_does_not_demand_an_address(
        self, store_settings: StoreSettings, variants: dict
    ) -> None:
        lines = [price_line(variants["large"], 3)]

        quote = compute_quote(store_settings, lines, require_address=False)

        assert ADDRESS_REQUIRED not in blocker_codes(quote)
        assert quote.delivery_fee_paise == 0
        assert quote.can_checkout is True

    def test_blocks_an_unserviceable_address(
        self, store_settings: StoreSettings, variants: dict
    ) -> None:
        lines = [price_line(variants["large"], 3)]

        quote = compute_quote(
            store_settings, lines, distance_km=32.0, is_serviceable=False, address_selected=True
        )

        assert ADDRESS_NOT_SERVICEABLE in blocker_codes(quote)

    def test_blocks_a_sold_out_item(
        self, db: Session, store_settings: StoreSettings, variants: dict
    ) -> None:
        variants["small"].stock_qty = 0
        db.flush()
        lines = [price_line(variants["large"], 3), price_line(variants["small"], 1)]

        quote = compute_quote(
            store_settings, lines, distance_km=4.0, is_serviceable=True, address_selected=True
        )

        assert ITEM_UNAVAILABLE in blocker_codes(quote)
        # The sold-out line is excluded from the money, but still reported.
        assert quote.subtotal_paise == 29700

    def test_blocks_a_reduced_quantity(
        self, db: Session, store_settings: StoreSettings, variants: dict
    ) -> None:
        variants["large"].stock_qty = 2
        db.flush()
        lines = [price_line(variants["large"], 5)]

        quote = compute_quote(
            store_settings, lines, distance_km=4.0, is_serviceable=True, address_selected=True
        )

        blocker = next(b for b in quote.blockers if b.code == ITEM_UNAVAILABLE)
        assert "Only 2" in blocker.message
        assert blocker.variant_id == variants["large"].id

    def test_blocks_everything_when_the_store_is_closed(
        self, store_settings: StoreSettings, variants: dict
    ) -> None:
        store_settings.is_store_open = False
        store_settings.closed_message = "Closed for Sankranti, back on the 17th."
        lines = [price_line(variants["large"], 3)]

        quote = compute_quote(
            store_settings, lines, distance_km=4.0, is_serviceable=True, address_selected=True
        )

        assert STORE_CLOSED in blocker_codes(quote)
        assert "Sankranti" in next(
            b.message for b in quote.blockers if b.code == STORE_CLOSED
        )

    def test_offers_both_payment_methods_by_default(
        self, store_settings: StoreSettings, variants: dict
    ) -> None:
        quote = compute_quote(
            store_settings,
            [price_line(variants["large"], 3)],
            distance_km=4.0,
            is_serviceable=True,
            address_selected=True,
        )

        assert [m.value for m in quote.available_payment_methods] == ["razorpay", "cod"]

    def test_cod_can_be_turned_off(
        self, store_settings: StoreSettings, variants: dict
    ) -> None:
        store_settings.cod_enabled = False

        quote = compute_quote(
            store_settings,
            [price_line(variants["large"], 3)],
            distance_km=4.0,
            is_serviceable=True,
            address_selected=True,
        )

        assert quote.cod_available is False
        assert [m.value for m in quote.available_payment_methods] == ["razorpay"]

    def test_cod_is_withdrawn_above_its_ceiling(
        self, store_settings: StoreSettings, variants: dict
    ) -> None:
        store_settings.cod_max_order_paise = 20000

        quote = compute_quote(
            store_settings,
            [price_line(variants["large"], 3)],   # Rs 297 total, above Rs 200
            distance_km=4.0,
            is_serviceable=True,
            address_selected=True,
        )

        assert quote.cod_available is False

    def test_several_blockers_are_all_reported(
        self, store_settings: StoreSettings, variants: dict
    ) -> None:
        store_settings.is_store_open = False
        lines = [price_line(variants["small"], 1)]   # Rs 45, below the minimum

        quote = compute_quote(store_settings, lines, require_address=True)

        assert {STORE_CLOSED, BELOW_MINIMUM, ADDRESS_REQUIRED} <= blocker_codes(quote)


class TestDeliverySlots:
    def test_offers_next_day_slots_before_the_cutoff(
        self, store_settings: StoreSettings
    ) -> None:
        now = datetime(2026, 9, 14, 10, 0)   # well before the 8 PM cutoff

        slots = available_slots(store_settings, now=now)

        assert slots[0].date == date(2026, 9, 15)
        assert {slot.slot_key for slot in slots} == {"morning", "evening"}

    def test_skips_a_day_after_the_cutoff(self, store_settings: StoreSettings) -> None:
        now = datetime(2026, 9, 14, 20, 30)   # after 8 PM

        slots = available_slots(store_settings, now=now)

        assert slots[0].date == date(2026, 9, 16)

    def test_the_cutoff_moment_itself_counts_as_late(
        self, store_settings: StoreSettings
    ) -> None:
        slots = available_slots(store_settings, now=datetime(2026, 9, 14, 20, 0))

        assert slots[0].date == date(2026, 9, 16)

    def test_a_minute_before_the_cutoff_is_still_next_day(
        self, store_settings: StoreSettings
    ) -> None:
        slots = available_slots(store_settings, now=datetime(2026, 9, 14, 19, 59))

        assert slots[0].date == date(2026, 9, 15)

    def test_admin_can_move_the_cutoff(self, store_settings: StoreSettings) -> None:
        store_settings.order_cutoff_time = time(14, 0)

        slots = available_slots(store_settings, now=datetime(2026, 9, 14, 15, 0))

        assert slots[0].date == date(2026, 9, 16)

    def test_offers_the_configured_number_of_days(
        self, store_settings: StoreSettings
    ) -> None:
        store_settings.max_delivery_days_ahead = 3

        slots = available_slots(store_settings, now=datetime(2026, 9, 14, 10, 0))

        assert len({slot.date for slot in slots}) == 3

    def test_same_day_delivery_offers_today(self, store_settings: StoreSettings) -> None:
        store_settings.same_day_delivery = True

        slots = available_slots(store_settings, now=datetime(2026, 9, 14, 6, 0))

        assert slots[0].date == date(2026, 9, 14)
        assert slots[0].is_available is True

    def test_same_day_slot_already_started_is_offered_but_disabled(
        self, store_settings: StoreSettings
    ) -> None:
        store_settings.same_day_delivery = True

        slots = available_slots(store_settings, now=datetime(2026, 9, 14, 8, 0))
        morning = next(s for s in slots if s.date == date(2026, 9, 14) and s.slot_key == "morning")

        assert morning.is_available is False
        assert morning.unavailable_reason is not None

    def test_slot_value_is_a_stable_identifier(self, store_settings: StoreSettings) -> None:
        slots = available_slots(store_settings, now=datetime(2026, 9, 14, 10, 0))

        assert slots[0].value == "2026-09-15:morning"

    def test_find_slot_locates_a_choice(self, store_settings: StoreSettings) -> None:
        now = datetime(2026, 9, 14, 10, 0)

        found = find_slot(
            store_settings, delivery_date=date(2026, 9, 15), slot_key="evening", now=now
        )

        assert found is not None
        assert found.label.startswith("Evening")

    def test_find_slot_rejects_an_unoffered_date(self, store_settings: StoreSettings) -> None:
        now = datetime(2026, 9, 14, 10, 0)

        assert find_slot(
            store_settings, delivery_date=date(2026, 9, 14), slot_key="morning", now=now
        ) is None

    def test_find_slot_rejects_an_unknown_slot_key(
        self, store_settings: StoreSettings
    ) -> None:
        now = datetime(2026, 9, 14, 10, 0)

        assert find_slot(
            store_settings, delivery_date=date(2026, 9, 15), slot_key="midnight", now=now
        ) is None

    def test_find_slot_rejects_a_date_beyond_the_window(
        self, store_settings: StoreSettings
    ) -> None:
        now = datetime(2026, 9, 14, 10, 0)
        far = (now + timedelta(days=30)).date()

        assert find_slot(
            store_settings, delivery_date=far, slot_key="morning", now=now
        ) is None
