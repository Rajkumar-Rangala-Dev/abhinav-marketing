"""Public store info: the settings the storefront's content pages quote."""

from __future__ import annotations

from datetime import time

from fastapi.testclient import TestClient

from app.models import StoreSettings

STORE = "/api/v1/store"


def test_store_info_is_public(client: TestClient, store_settings: StoreSettings) -> None:
    """No token required: policy pages are rendered for anonymous visitors."""
    response = client.get(STORE)

    assert response.status_code == 200
    body = response.json()
    assert body["store_name"] == store_settings.store_name
    assert body["service_radius_km"] == store_settings.service_radius_km


def test_store_info_reports_the_live_pricing_rules(
    client: TestClient, db, store_settings: StoreSettings
) -> None:
    """The page must quote what checkout charges, not a hard-coded table."""
    store_settings.min_order_paise = 25000
    store_settings.free_delivery_threshold_paise = 90000
    store_settings.delivery_fee_tiers = [
        {"max_km": 8.0, "fee_paise": 3000, "label": "Up to 8 km"},
        {"max_km": 18.0, "fee_paise": 5500, "label": "8 to 18 km"},
    ]
    db.flush()

    body = client.get(STORE).json()

    assert body["min_order_paise"] == 25000
    assert body["free_delivery_threshold_paise"] == 90000
    assert [tier["fee_paise"] for tier in body["delivery_fee_tiers"]] == [3000, 5500]


def test_fee_tiers_come_back_nearest_first(
    client: TestClient, db, store_settings: StoreSettings
) -> None:
    """Stored out of order, returned in order, so the table renders as-is."""
    store_settings.delivery_fee_tiers = [
        {"max_km": 20.0, "fee_paise": 6000},
        {"max_km": 5.0, "fee_paise": 2000},
        {"max_km": 10.0, "fee_paise": 4000},
    ]
    db.flush()

    tiers = client.get(STORE).json()["delivery_fee_tiers"]

    assert [tier["max_km"] for tier in tiers] == [5.0, 10.0, 20.0]


def test_slots_and_cutoff_are_exposed(
    client: TestClient, db, store_settings: StoreSettings
) -> None:
    store_settings.order_cutoff_time = time(19, 30)
    store_settings.delivery_slots = [
        {"key": "morning", "label": "Morning 7 AM - 10 AM", "start": "07:00", "end": "10:00"},
    ]
    db.flush()

    body = client.get(STORE).json()

    assert body["order_cutoff_time"] == "19:30:00"
    assert [slot["key"] for slot in body["delivery_slots"]] == ["morning"]


def test_closed_message_only_appears_while_closed(
    client: TestClient, db, store_settings: StoreSettings
) -> None:
    """Hidden while open, so the storefront cannot show a stale closed banner."""
    store_settings.is_store_open = True
    store_settings.closed_message = "Back on Monday."
    db.flush()

    assert client.get(STORE).json()["closed_message"] is None

    store_settings.is_store_open = False
    db.flush()

    body = client.get(STORE).json()
    assert body["is_store_open"] is False
    assert body["closed_message"] == "Back on Monday."


def test_store_info_hides_internal_fields(
    client: TestClient, store_settings: StoreSettings
) -> None:
    """The store's own coordinates are not a customer's business."""
    body = client.get(STORE).json()

    for field in ("store_latitude", "store_longitude", "id", "updated_at"):
        assert field not in body


def test_payment_switches_are_reported(
    client: TestClient, db, store_settings: StoreSettings
) -> None:
    """The delivery-area page tells customers which methods are usable."""
    store_settings.cod_enabled = False
    store_settings.online_payment_enabled = True
    db.flush()

    body = client.get(STORE).json()

    assert body["cod_enabled"] is False
    assert body["online_payment_enabled"] is True
