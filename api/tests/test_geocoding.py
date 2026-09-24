"""Distance maths, the offline pincode table, and provider fallback behaviour."""

from __future__ import annotations

import pytest
from sqlalchemy.orm import Session

from app.models import StoreSettings
from app.services.geocoding import (
    PINCODE_CENTROIDS,
    ChainGeocoder,
    GeocodingUnavailable,
    PincodeCentroidGeocoder,
    StaticGeocoder,
    haversine_km,
)
from app.services.serviceability import (
    address_to_text,
    check_address,
    distance_from_store_km,
    evaluate_coordinates,
)

# The store, in Dwaraka Nagar.
STORE_LAT, STORE_LON = 17.7231, 83.3012


class TestHaversine:
    def test_zero_distance(self) -> None:
        assert haversine_km(STORE_LAT, STORE_LON, STORE_LAT, STORE_LON) == 0

    def test_is_symmetric(self) -> None:
        there = haversine_km(STORE_LAT, STORE_LON, 17.74, 83.335)
        back = haversine_km(17.74, 83.335, STORE_LAT, STORE_LON)

        assert there == pytest.approx(back)

    def test_mvp_colony_is_about_four_km_away(self) -> None:
        # MVP Colony, a well-known Vizag locality near the store.
        distance = haversine_km(STORE_LAT, STORE_LON, 17.7400, 83.3350)

        assert 3.5 < distance < 5.0

    def test_anakapalle_is_far_outside_the_radius(self) -> None:
        distance = haversine_km(STORE_LAT, STORE_LON, *PINCODE_CENTROIDS["531001"][:2])

        assert distance > 30

    def test_one_degree_of_latitude_is_about_111_km(self) -> None:
        assert haversine_km(17.0, 83.0, 18.0, 83.0) == pytest.approx(111.2, abs=0.5)


class TestPincodeCentroidGeocoder:
    def test_resolves_a_known_vizag_pincode(self) -> None:
        result = PincodeCentroidGeocoder().geocode(
            address_text="Flat 302, MVP Colony", pincode="530017"
        )

        assert result is not None
        assert result.source == "pincode_centroid"
        assert result.latitude == pytest.approx(17.74, abs=0.01)
        assert "MVP Colony" in (result.formatted_address or "")

    def test_reads_the_pincode_out_of_the_address_text(self) -> None:
        result = PincodeCentroidGeocoder().geocode(
            address_text="Beach Road, Visakhapatnam 530017"
        )

        assert result is not None

    def test_unknown_pincode_returns_none(self) -> None:
        assert (
            PincodeCentroidGeocoder().geocode(address_text="Somewhere", pincode="110001") is None
        )

    def test_precision_is_reported_as_a_centroid(self) -> None:
        result = PincodeCentroidGeocoder().geocode(address_text="x", pincode="530020")

        assert result is not None
        assert result.is_precise is False


class TestChainGeocoder:
    def test_uses_the_first_provider_that_answers(self) -> None:
        primary = StaticGeocoder({"530017": (17.74, 83.335)})
        secondary = StaticGeocoder({"530017": (0.0, 0.0)})

        result = ChainGeocoder(primary, secondary).geocode(
            address_text="x", pincode="530017"
        )

        assert result is not None
        assert result.latitude == 17.74
        assert secondary.calls == []

    def test_falls_through_when_the_first_provider_has_no_match(self) -> None:
        primary = StaticGeocoder({})
        secondary = StaticGeocoder({"530017": (17.74, 83.335)})

        result = ChainGeocoder(primary, secondary).geocode(
            address_text="x", pincode="530017"
        )

        assert result is not None
        assert result.latitude == 17.74

    def test_falls_through_when_the_first_provider_is_down(self) -> None:
        down = StaticGeocoder(raise_unavailable=True)
        backup = StaticGeocoder({"530017": (17.74, 83.335)})

        result = ChainGeocoder(down, backup).geocode(address_text="x", pincode="530017")

        assert result is not None
        assert backup.calls  # the fallback was actually consulted

    def test_returns_none_when_every_provider_fails(self) -> None:
        result = ChainGeocoder(
            StaticGeocoder(raise_unavailable=True), StaticGeocoder(raise_unavailable=True)
        ).geocode(address_text="x", pincode="530017")

        assert result is None

    def test_a_lone_failing_provider_raises_nothing_upstream(self) -> None:
        """A provider outage must not surface as a 500 to the customer."""
        assert (
            ChainGeocoder(StaticGeocoder(raise_unavailable=True)).geocode(
                address_text="x", pincode="530017"
            )
            is None
        )


class TestAddressToText:
    def test_joins_the_parts_that_are_present(self) -> None:
        text = address_to_text(
            line1="Flat 302, Sai Residency",
            line2="Beach Road",
            area="MVP Colony",
            pincode="530017",
        )

        assert text == (
            "Flat 302, Sai Residency, Beach Road, MVP Colony, Visakhapatnam, "
            "Andhra Pradesh, 530017"
        )

    def test_skips_blank_parts(self) -> None:
        text = address_to_text(line1="Flat 302", line2="   ", pincode="530017")

        assert "  " not in text
        assert text.count(",,") == 0


class TestEvaluateCoordinates:
    def test_inside_the_radius_is_serviceable(self, store_settings: StoreSettings) -> None:
        result = evaluate_coordinates(store_settings, latitude=17.7400, longitude=83.3350)

        assert result.is_serviceable is True
        assert result.reason_code == "serviceable"
        assert "we deliver here" in result.message.lower()

    def test_quotes_the_delivery_fee_for_that_distance(
        self, store_settings: StoreSettings
    ) -> None:
        result = evaluate_coordinates(store_settings, latitude=17.7400, longitude=83.3350)

        assert result.delivery_fee_paise == 2000   # about 4 km, so the Rs 20 tier

    def test_outside_the_radius_is_refused_with_the_distance(
        self, store_settings: StoreSettings
    ) -> None:
        result = evaluate_coordinates(store_settings, latitude=17.6900, longitude=83.0000)

        assert result.is_serviceable is False
        assert result.reason_code == "outside_delivery_area"
        assert "outside our 20 km delivery area" in result.message
        assert result.delivery_fee_paise is None

    def test_exactly_on_the_radius_is_serviceable(self, store_settings: StoreSettings) -> None:
        """The boundary is inclusive: 20.00 km is in, not out."""
        store_settings.service_radius_km = 4.05
        result = evaluate_coordinates(store_settings, latitude=17.7400, longitude=83.3350)
        distance = result.distance_km
        assert distance is not None

        store_settings.service_radius_km = distance
        on_the_line = evaluate_coordinates(store_settings, latitude=17.7400, longitude=83.3350)
        assert on_the_line.is_serviceable is True

        store_settings.service_radius_km = distance - 0.01
        just_outside = evaluate_coordinates(store_settings, latitude=17.7400, longitude=83.3350)
        assert just_outside.is_serviceable is False

    def test_distance_is_measured_from_the_configured_store_location(
        self, store_settings: StoreSettings
    ) -> None:
        store_settings.store_latitude = 17.7400
        store_settings.store_longitude = 83.3350

        assert distance_from_store_km(store_settings, 17.7400, 83.3350) == 0

    def test_radius_change_takes_effect_immediately(
        self, store_settings: StoreSettings
    ) -> None:
        far = {"latitude": 17.9100, "longitude": 83.4100}   # Anandapuram, ~24 km

        assert evaluate_coordinates(store_settings, **far).is_serviceable is False

        store_settings.service_radius_km = 30
        assert evaluate_coordinates(store_settings, **far).is_serviceable is True


class TestCheckAddress:
    def test_serviceable_vizag_address(self, db: Session, store_settings: StoreSettings) -> None:
        result = check_address(
            db,
            address_text="Flat 302, MVP Colony, Visakhapatnam 530017",
            pincode="530017",
            geocoder=StaticGeocoder({"530017": (17.7400, 83.3350)}),
        )

        assert result.is_serviceable is True
        assert result.distance_km is not None and result.distance_km < 5

    def test_address_outside_the_area(self, db: Session, store_settings: StoreSettings) -> None:
        result = check_address(
            db,
            address_text="Main Road, Anakapalle 531001",
            pincode="531001",
            geocoder=StaticGeocoder({"531001": (17.6900, 83.0000)}),
        )

        assert result.is_serviceable is False
        assert result.reason_code == "outside_delivery_area"

    def test_unresolvable_address_is_reported_as_unverified(
        self, db: Session, store_settings: StoreSettings
    ) -> None:
        result = check_address(
            db,
            address_text="Nowhere at all",
            pincode="999999",
            geocoder=StaticGeocoder({}),
        )

        assert result.is_serviceable is False
        assert result.could_not_verify is True
        assert result.reason_code == "address_not_found"
        assert "could not locate" in result.message.lower()

    def test_provider_outage_does_not_raise(
        self, db: Session, store_settings: StoreSettings
    ) -> None:
        """A dead provider degrades to "could not verify", never a crash."""
        result = check_address(
            db,
            address_text="Flat 302, MVP Colony",
            pincode="530017",
            geocoder=ChainGeocoder(StaticGeocoder(raise_unavailable=True)),
        )

        assert result.could_not_verify is True

    def test_offline_fallback_resolves_real_vizag_pincodes(
        self, db: Session, store_settings: StoreSettings
    ) -> None:
        """With no Maps key configured, the pincode table still answers."""
        result = check_address(
            db,
            address_text="Sagar Nagar, Visakhapatnam 530046",
            pincode="530046",
            geocoder=PincodeCentroidGeocoder(),
        )

        assert result.is_serviceable is True
        assert result.geocoded is not None
        assert result.geocoded.source == "pincode_centroid"


class TestGoogleMapsGeocoderResponses:
    """The Google adapter, driven by recorded response payloads."""

    def _geocoder(self, monkeypatch: pytest.MonkeyPatch, payload: dict, status_code: int = 200):
        import httpx

        from app.services.geocoding import GoogleMapsGeocoder

        def fake_get(url: str, params: dict, timeout: float):  # noqa: ARG001
            # A Response needs its Request attached, otherwise raise_for_status
            # cannot build an error message and blows up.
            return httpx.Response(
                status_code, json=payload, request=httpx.Request("GET", url)
            )

        monkeypatch.setattr("app.services.geocoding.httpx.get", fake_get)
        return GoogleMapsGeocoder("test-key")

    def test_parses_a_rooftop_result(self, monkeypatch: pytest.MonkeyPatch) -> None:
        geocoder = self._geocoder(
            monkeypatch,
            {
                "status": "OK",
                "results": [
                    {
                        "formatted_address": "MVP Colony, Visakhapatnam, Andhra Pradesh 530017",
                        "geometry": {
                            "location": {"lat": 17.74, "lng": 83.335},
                            "location_type": "ROOFTOP",
                        },
                    }
                ],
            },
        )

        result = geocoder.geocode(address_text="MVP Colony", pincode="530017")

        assert result is not None
        assert result.latitude == 17.74
        assert result.is_precise is True
        assert result.source == "google_maps"

    def test_zero_results_is_no_match_not_an_error(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        geocoder = self._geocoder(monkeypatch, {"status": "ZERO_RESULTS", "results": []})

        assert geocoder.geocode(address_text="nowhere", pincode="530017") is None

    @pytest.mark.parametrize("status", ["OVER_QUERY_LIMIT", "REQUEST_DENIED", "UNKNOWN_ERROR"])
    def test_provider_errors_raise_unavailable(
        self, monkeypatch: pytest.MonkeyPatch, status: str
    ) -> None:
        geocoder = self._geocoder(monkeypatch, {"status": status, "error_message": "nope"})

        with pytest.raises(GeocodingUnavailable):
            geocoder.geocode(address_text="MVP Colony", pincode="530017")

    def test_network_failure_raises_unavailable(self, monkeypatch: pytest.MonkeyPatch) -> None:
        import httpx

        from app.services.geocoding import GoogleMapsGeocoder

        def boom(url: str, params: dict, timeout: float):  # noqa: ARG001
            raise httpx.ConnectTimeout("timed out")

        monkeypatch.setattr("app.services.geocoding.httpx.get", boom)

        with pytest.raises(GeocodingUnavailable):
            GoogleMapsGeocoder("test-key").geocode(address_text="x", pincode="530017")

    def test_result_without_coordinates_is_no_match(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        geocoder = self._geocoder(
            monkeypatch, {"status": "OK", "results": [{"geometry": {"location": {}}}]}
        )

        assert geocoder.geocode(address_text="x", pincode="530017") is None
