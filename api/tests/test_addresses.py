"""Address book endpoints and the serviceability check they depend on."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Address, User
from tests.test_auth import auth_header

ADDRESSES = "/api/v1/addresses"
CHECK = f"{ADDRESSES}/check-serviceability"


def check_payload(pincode: str, **overrides) -> dict:
    """Minimal body for the serviceability endpoint."""
    body = {"line1": "Flat 302, Sai Residency", "pincode": pincode}
    body.update(overrides)
    return body


def payload(**overrides) -> dict:
    base = {
        "label": "Home",
        "contact_name": "Priya Sharma",
        "contact_phone": "9876543210",
        "line1": "Flat 302, Sai Residency",
        "line2": "Beach Road",
        "area": "MVP Colony",
        "city": "Visakhapatnam",
        "state": "Andhra Pradesh",
        "pincode": "530017",
    }
    base.update(overrides)
    return base


class TestServiceabilityCheck:
    def test_nearby_vizag_address_is_serviceable(self, client: TestClient) -> None:
        response = client.post(CHECK, json={"line1": "Flat 302", "pincode": "530017"})

        assert response.status_code == 200
        body = response.json()
        assert body["is_serviceable"] is True
        assert body["reason_code"] == "serviceable"
        assert 3.5 < body["distance_km"] < 5.0
        assert body["radius_km"] == 20.0

    def test_quotes_the_fee_for_the_nearest_tier(self, client: TestClient) -> None:
        body = client.post(CHECK, json=check_payload("530017")).json()

        assert body["delivery_fee_paise"] == 2000

    def test_middle_tier_address(self, client: TestClient) -> None:
        body = client.post(CHECK, json=check_payload("530046")).json()

        assert body["is_serviceable"] is True
        assert 5 < body["distance_km"] <= 10
        assert body["delivery_fee_paise"] == 4000

    def test_outer_tier_address(self, client: TestClient) -> None:
        body = client.post(CHECK, json=check_payload("530026")).json()

        assert body["is_serviceable"] is True
        assert 10 < body["distance_km"] <= 20
        assert body["delivery_fee_paise"] == 6000

    def test_address_beyond_twenty_km_is_refused(self, client: TestClient) -> None:
        response = client.post(CHECK, json={"line1": "Main Road", "pincode": "531001"})

        assert response.status_code == 200
        body = response.json()
        assert body["is_serviceable"] is False
        assert body["reason_code"] == "outside_delivery_area"
        assert body["delivery_fee_paise"] is None
        assert "outside our 20 km delivery area" in body["message"]

    def test_just_outside_the_radius_is_refused(self, client: TestClient) -> None:
        """Anandapuram at ~24 km is the realistic near-miss case."""
        body = client.post(CHECK, json=check_payload("530040")).json()

        assert body["is_serviceable"] is False
        assert 20 < body["distance_km"] < 30

    def test_unknown_address_is_reported_as_unverified(self, client: TestClient) -> None:
        body = client.post(CHECK, json=check_payload("999999")).json()

        assert body["is_serviceable"] is False
        assert body["reason_code"] == "address_not_found"
        assert body["distance_km"] is None

    def test_returns_the_resolved_coordinates(self, client: TestClient) -> None:
        body = client.post(CHECK, json=check_payload("530017")).json()

        assert body["latitude"] == 17.74
        assert body["longitude"] == 83.335

    def test_rejects_a_malformed_pincode(self, client: TestClient) -> None:
        assert client.post(CHECK, json=check_payload("5301")).status_code == 422
        assert client.post(CHECK, json=check_payload("abcdef")).status_code == 422

    def test_does_not_require_signing_in(self, client: TestClient) -> None:
        """A visitor should be able to check the area before creating an account."""
        assert client.post(CHECK, json=check_payload("530017")).status_code == 200

    def test_saves_nothing(self, client: TestClient, db: Session) -> None:
        client.post(CHECK, json=check_payload("530017"))

        assert db.query(Address).count() == 0


class TestCreateAddress:
    def test_saves_a_serviceable_address(self, client: TestClient, customer: User) -> None:
        response = client.post(ADDRESSES, json=payload(), headers=auth_header(customer))

        assert response.status_code == 201
        body = response.json()
        assert body["is_serviceable"] is True
        assert body["pincode"] == "530017"
        assert body["contact_phone"] == "+919876543210"
        assert 3.5 < body["distance_km"] < 5.0
        assert "we deliver here" in body["serviceability_note"].lower()

    def test_records_where_the_coordinates_came_from(
        self, client: TestClient, customer: User
    ) -> None:
        body = client.post(ADDRESSES, json=payload(), headers=auth_header(customer)).json()

        assert body["latitude"] == 17.74
        assert body["geocode_precision"] == "ROOFTOP"

    def test_first_address_becomes_the_default(
        self, client: TestClient, customer: User
    ) -> None:
        body = client.post(ADDRESSES, json=payload(), headers=auth_header(customer)).json()

        assert body["is_default"] is True

    def test_second_address_is_not_default_unless_asked(
        self, client: TestClient, customer: User
    ) -> None:
        headers = auth_header(customer)
        client.post(ADDRESSES, json=payload(), headers=headers)

        second = client.post(
            ADDRESSES, json=payload(label="Work", line1="Office 5, CMR Central"), headers=headers
        ).json()

        assert second["is_default"] is False

    def test_marking_a_new_address_default_demotes_the_old_one(
        self, client: TestClient, customer: User
    ) -> None:
        headers = auth_header(customer)
        first = client.post(ADDRESSES, json=payload(), headers=headers).json()

        client.post(
            ADDRESSES,
            json=payload(label="Work", line1="Office 5, CMR Central", is_default=True),
            headers=headers,
        )

        refreshed = client.get(f"{ADDRESSES}/{first['id']}", headers=headers).json()
        assert refreshed["is_default"] is False

    def test_unserviceable_address_is_still_saved_but_flagged(
        self, client: TestClient, customer: User
    ) -> None:
        response = client.post(
            ADDRESSES,
            json=payload(pincode="531001", area="Anakapalle"),
            headers=auth_header(customer),
        )

        assert response.status_code == 201
        assert response.json()["is_serviceable"] is False
        assert "outside our" in response.json()["serviceability_note"]

    def test_requires_authentication(self, client: TestClient) -> None:
        assert client.post(ADDRESSES, json=payload()).status_code == 401

    def test_rejects_a_bad_phone_number(self, client: TestClient, customer: User) -> None:
        response = client.post(
            ADDRESSES, json=payload(contact_phone="12345"), headers=auth_header(customer)
        )

        assert response.status_code == 422

    def test_rejects_a_too_short_line1(self, client: TestClient, customer: User) -> None:
        response = client.post(
            ADDRESSES, json=payload(line1="A"), headers=auth_header(customer)
        )

        assert response.status_code == 422

    def test_collapses_untidy_whitespace(self, client: TestClient, customer: User) -> None:
        body = client.post(
            ADDRESSES,
            json=payload(contact_name="  Priya    Sharma  "),
            headers=auth_header(customer),
        ).json()

        assert body["contact_name"] == "Priya Sharma"

    def test_enforces_the_address_limit(self, client: TestClient, customer: User) -> None:
        headers = auth_header(customer)
        for index in range(10):
            assert (
                client.post(
                    ADDRESSES, json=payload(line1=f"House {index} on Main Road"), headers=headers
                ).status_code
                == 201
            )

        response = client.post(
            ADDRESSES, json=payload(line1="One too many"), headers=headers
        )

        assert response.status_code == 422
        assert response.json()["error"]["code"] == "address_limit_reached"


class TestListAndGet:
    def test_lists_only_your_own_addresses(
        self, client: TestClient, customer: User, other_customer: User, db: Session
    ) -> None:
        client.post(ADDRESSES, json=payload(), headers=auth_header(customer))
        client.post(
            ADDRESSES,
            json=payload(contact_name="Someone Else"),
            headers=auth_header(other_customer),
        )

        mine = client.get(ADDRESSES, headers=auth_header(customer)).json()

        assert len(mine) == 1
        assert mine[0]["contact_name"] == "Priya Sharma"

    def test_default_address_comes_first(self, client: TestClient, customer: User) -> None:
        headers = auth_header(customer)
        client.post(ADDRESSES, json=payload(label="Home"), headers=headers)
        second = client.post(
            ADDRESSES,
            json=payload(label="Work", line1="Office 5, CMR Central", is_default=True),
            headers=headers,
        ).json()

        listed = client.get(ADDRESSES, headers=headers).json()

        assert listed[0]["id"] == second["id"]

    def test_cannot_read_another_customers_address(
        self, client: TestClient, customer: User, other_customer: User
    ) -> None:
        created = client.post(ADDRESSES, json=payload(), headers=auth_header(customer)).json()

        response = client.get(
            f"{ADDRESSES}/{created['id']}", headers=auth_header(other_customer)
        )

        assert response.status_code == 404
        assert response.json()["error"]["code"] == "address_not_found"

    def test_unknown_id_is_404(self, client: TestClient, customer: User) -> None:
        assert client.get(f"{ADDRESSES}/999999", headers=auth_header(customer)).status_code == 404


class TestUpdateAddress:
    def test_updates_contact_details_without_regeocoding(
        self, client: TestClient, customer: User, static_geocoder
    ) -> None:
        headers = auth_header(customer)
        created = client.post(ADDRESSES, json=payload(), headers=headers).json()
        calls_before = len(static_geocoder.calls)

        response = client.patch(
            f"{ADDRESSES}/{created['id']}",
            json={"contact_name": "Priya S", "label": "Amma's place"},
            headers=headers,
        )

        assert response.status_code == 200
        assert response.json()["contact_name"] == "Priya S"
        assert len(static_geocoder.calls) == calls_before   # location unchanged

    def test_moving_the_address_regeocodes_it(
        self, client: TestClient, customer: User
    ) -> None:
        headers = auth_header(customer)
        created = client.post(ADDRESSES, json=payload(), headers=headers).json()
        assert created["is_serviceable"] is True

        response = client.patch(
            f"{ADDRESSES}/{created['id']}",
            json={"pincode": "531001", "area": "Anakapalle"},
            headers=headers,
        )

        assert response.status_code == 200
        assert response.json()["is_serviceable"] is False
        assert response.json()["distance_km"] > 20

    def test_moving_closer_makes_it_serviceable_again(
        self, client: TestClient, customer: User
    ) -> None:
        headers = auth_header(customer)
        created = client.post(
            ADDRESSES, json=payload(pincode="531001"), headers=headers
        ).json()

        response = client.patch(
            f"{ADDRESSES}/{created['id']}", json={"pincode": "530017"}, headers=headers
        )

        assert response.json()["is_serviceable"] is True

    def test_cannot_update_another_customers_address(
        self, client: TestClient, customer: User, other_customer: User
    ) -> None:
        created = client.post(ADDRESSES, json=payload(), headers=auth_header(customer)).json()

        response = client.patch(
            f"{ADDRESSES}/{created['id']}",
            json={"contact_name": "Hijacked"},
            headers=auth_header(other_customer),
        )

        assert response.status_code == 404

    def test_rejects_an_invalid_pincode(self, client: TestClient, customer: User) -> None:
        headers = auth_header(customer)
        created = client.post(ADDRESSES, json=payload(), headers=headers).json()

        response = client.patch(
            f"{ADDRESSES}/{created['id']}", json={"pincode": "12"}, headers=headers
        )

        assert response.status_code == 422


class TestDefaultAndRecheck:
    def test_sets_the_default_address(self, client: TestClient, customer: User) -> None:
        headers = auth_header(customer)
        client.post(ADDRESSES, json=payload(), headers=headers)
        second = client.post(
            ADDRESSES, json=payload(label="Work", line1="Office 5, CMR Central"), headers=headers
        ).json()

        response = client.post(f"{ADDRESSES}/{second['id']}/default", headers=headers)

        assert response.status_code == 200
        assert response.json()["is_default"] is True
        assert client.get(ADDRESSES, headers=headers).json()[0]["id"] == second["id"]

    def test_recheck_picks_up_a_wider_radius(
        self, client: TestClient, customer: User, db: Session, store_settings
    ) -> None:
        headers = auth_header(customer)
        created = client.post(
            ADDRESSES, json=payload(pincode="530040", area="Anandapuram"), headers=headers
        ).json()
        assert created["is_serviceable"] is False

        store_settings.service_radius_km = 30
        db.flush()

        response = client.post(f"{ADDRESSES}/{created['id']}/recheck", headers=headers)

        assert response.status_code == 200
        assert response.json()["is_serviceable"] is True
        assert client.get(f"{ADDRESSES}/{created['id']}", headers=headers).json()[
            "is_serviceable"
        ] is True

    def test_admin_override_survives_a_recheck(
        self, client: TestClient, customer: User, db: Session
    ) -> None:
        """A borderline address the shop agreed to serve must not silently flip back."""
        headers = auth_header(customer)
        created = client.post(
            ADDRESSES, json=payload(pincode="530040"), headers=headers
        ).json()

        address = db.get(Address, created["id"])
        assert address is not None
        address.admin_override = True
        address.is_serviceable = True
        db.flush()

        client.post(f"{ADDRESSES}/{created['id']}/recheck", headers=headers)

        db.refresh(address)
        assert address.is_serviceable is True

    def test_moving_an_overridden_address_clears_the_override(
        self, client: TestClient, customer: User, db: Session
    ) -> None:
        headers = auth_header(customer)
        created = client.post(ADDRESSES, json=payload(), headers=headers).json()
        address = db.get(Address, created["id"])
        assert address is not None
        address.admin_override = True
        db.flush()

        client.patch(
            f"{ADDRESSES}/{created['id']}", json={"pincode": "531001"}, headers=headers
        )

        db.refresh(address)
        assert address.admin_override is False
        assert address.is_serviceable is False


class TestDeleteAddress:
    def test_removes_the_address_from_the_list(
        self, client: TestClient, customer: User
    ) -> None:
        headers = auth_header(customer)
        created = client.post(ADDRESSES, json=payload(), headers=headers).json()

        assert client.delete(f"{ADDRESSES}/{created['id']}", headers=headers).status_code == 200
        assert client.get(ADDRESSES, headers=headers).json() == []

    def test_keeps_the_row_for_order_history(
        self, client: TestClient, customer: User, db: Session
    ) -> None:
        headers = auth_header(customer)
        created = client.post(ADDRESSES, json=payload(), headers=headers).json()

        client.delete(f"{ADDRESSES}/{created['id']}", headers=headers)

        address = db.get(Address, created["id"])
        assert address is not None
        assert address.is_deleted is True

    def test_promotes_another_address_to_default(
        self, client: TestClient, customer: User
    ) -> None:
        headers = auth_header(customer)
        first = client.post(ADDRESSES, json=payload(), headers=headers).json()
        client.post(
            ADDRESSES, json=payload(label="Work", line1="Office 5, CMR Central"), headers=headers
        )

        client.delete(f"{ADDRESSES}/{first['id']}", headers=headers)

        remaining = client.get(ADDRESSES, headers=headers).json()
        assert len(remaining) == 1
        assert remaining[0]["is_default"] is True

    def test_cannot_delete_another_customers_address(
        self, client: TestClient, customer: User, other_customer: User
    ) -> None:
        created = client.post(ADDRESSES, json=payload(), headers=auth_header(customer)).json()

        response = client.delete(
            f"{ADDRESSES}/{created['id']}", headers=auth_header(other_customer)
        )

        assert response.status_code == 404

    def test_deleted_address_frees_a_slot(self, client: TestClient, customer: User) -> None:
        headers = auth_header(customer)
        ids = [
            client.post(
                ADDRESSES, json=payload(line1=f"House {i} on Main Road"), headers=headers
            ).json()["id"]
            for i in range(10)
        ]

        client.delete(f"{ADDRESSES}/{ids[0]}", headers=headers)

        replacement = client.post(
            ADDRESSES, json=payload(line1="Replacement house"), headers=headers
        )
        assert replacement.status_code == 201
