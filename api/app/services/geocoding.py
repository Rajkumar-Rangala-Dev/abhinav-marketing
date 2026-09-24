"""Turning a written address into coordinates, and coordinates into a distance.

Geocoding is behind a small port with three implementations:

* `GoogleMapsGeocoder` - the real thing, used when an API key is configured.
* `PincodeCentroidGeocoder` - an offline table of Visakhapatnam pincode centres.
  It keeps development and CI working without a key or a network call, and acts
  as the fallback when Google is unreachable or returns nothing.
* `StaticGeocoder` - scripted answers for tests.

Distance is straight-line (haversine) from the store's coordinates. Road
distance is always longer, so this is slightly optimistic; the radius is
configurable and admin can override serviceability on a borderline address.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from math import asin, cos, radians, sin, sqrt
from typing import Protocol

import httpx

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

EARTH_RADIUS_KM = 6371.0088

GOOGLE_GEOCODE_URL = "https://maps.googleapis.com/maps/api/geocode/json"
GEOCODE_TIMEOUT_SECONDS = 6.0


@dataclass(frozen=True)
class Geocoded:
    """A resolved location.

    `precision` mirrors Google's `location_type`: "ROOFTOP" is an exact building,
    "APPROXIMATE" usually means the pincode or locality centre. `pincode_centroid`
    is our own offline fallback.
    """

    latitude: float
    longitude: float
    source: str
    precision: str
    formatted_address: str | None = None

    @property
    def is_precise(self) -> bool:
        return self.precision in {"ROOFTOP", "RANGE_INTERPOLATED"}


class GeocodingUnavailable(Exception):
    """The provider could not be reached or refused the request.

    Distinct from "no match": the address might be fine, we just could not check.
    """


class Geocoder(Protocol):
    def geocode(self, *, address_text: str, pincode: str | None = None) -> Geocoded | None:
        """Resolve an address, or return None when nothing matched."""


# --- Distance --------------------------------------------------------------


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance between two points, in kilometres."""
    phi1, phi2 = radians(lat1), radians(lat2)
    delta_phi = phi2 - phi1
    delta_lambda = radians(lon2 - lon1)

    a = sin(delta_phi / 2) ** 2 + cos(phi1) * cos(phi2) * sin(delta_lambda / 2) ** 2
    return 2 * EARTH_RADIUS_KM * asin(sqrt(a))


# --- Offline pincode table -------------------------------------------------

#: Approximate centres of Visakhapatnam-area pincodes. Good enough to decide
#: serviceability and to price a delivery tier when Google is not available.
PINCODE_CENTROIDS: dict[str, tuple[float, float, str]] = {
    "530001": (17.7041, 83.2977, "Visakhapatnam GPO / One Town"),
    "530002": (17.7080, 83.3050, "Maharanipeta"),
    "530003": (17.7280, 83.2960, "Akkayyapalem"),
    "530004": (17.7350, 83.2830, "Kancharapalem"),
    "530005": (17.7590, 83.2170, "Gopalapatnam"),
    "530007": (17.6900, 83.2100, "Gajuwaka"),
    "530008": (17.6850, 83.2500, "Malkapuram"),
    "530009": (17.7000, 83.2700, "Naval Base"),
    "530011": (17.7420, 83.2560, "Marripalem"),
    "530012": (17.7460, 83.2320, "NAD Junction"),
    "530013": (17.6300, 83.1800, "Ukkunagaram / Steel Plant"),
    "530014": (17.7660, 83.2470, "Simhachalam"),
    "530016": (17.7370, 83.3160, "Seethammadhara"),
    "530017": (17.7400, 83.3350, "MVP Colony"),
    "530018": (17.6820, 83.2050, "Old Gajuwaka"),
    "530020": (17.7250, 83.3060, "Dwaraka Nagar"),
    "530022": (17.6750, 83.2300, "Sriharipuram"),
    "530024": (17.8000, 83.1900, "Pendurthi"),
    "530026": (17.8100, 83.3600, "Madhurawada"),
    "530027": (17.7550, 83.3260, "Arilova"),
    "530029": (17.8250, 83.3760, "PM Palem"),
    "530032": (17.7830, 83.2170, "Vepagunta"),
    "530040": (17.9100, 83.4100, "Anandapuram"),
    "530041": (17.8200, 83.3700, "Kommadi"),
    "530043": (17.7900, 83.3600, "Yendada"),
    "530045": (17.7830, 83.3830, "Rushikonda"),
    "530046": (17.7700, 83.3620, "Sagar Nagar"),
    "530051": (17.7580, 83.2900, "Chinagadili"),
    "530053": (17.6600, 83.2000, "Vadlapudi"),
    # Nearby towns, deliberately included so a customer there gets a clear
    # "too far" answer rather than "we could not find your address".
    "531001": (17.6900, 83.0000, "Anakapalle"),
    "531162": (17.8900, 83.4500, "Bheemunipatnam"),
    "531163": (17.8930, 83.4470, "Bheemili"),
}


class PincodeCentroidGeocoder:
    """Resolves an address to the centre of its pincode, offline."""

    source = "pincode_centroid"

    def geocode(self, *, address_text: str, pincode: str | None = None) -> Geocoded | None:
        code = (pincode or self._extract_pincode(address_text) or "").strip()
        match = PINCODE_CENTROIDS.get(code)
        if match is None:
            return None

        latitude, longitude, area = match
        return Geocoded(
            latitude=latitude,
            longitude=longitude,
            source=self.source,
            precision="pincode_centroid",
            formatted_address=f"{area}, Visakhapatnam {code}",
        )

    @staticmethod
    def _extract_pincode(text: str) -> str | None:
        import re

        match = re.search(r"\b(\d{6})\b", text or "")
        return match.group(1) if match else None


class GoogleMapsGeocoder:
    """Google Geocoding API, restricted to Indian addresses."""

    source = "google_maps"

    def __init__(self, api_key: str, *, timeout: float = GEOCODE_TIMEOUT_SECONDS) -> None:
        self._api_key = api_key
        self._timeout = timeout

    def geocode(self, *, address_text: str, pincode: str | None = None) -> Geocoded | None:
        components = ["country:IN"]
        if pincode:
            components.append(f"postal_code:{pincode}")

        params = {
            "address": address_text,
            "key": self._api_key,
            "components": "|".join(components),
            "region": "in",
        }

        try:
            response = httpx.get(GOOGLE_GEOCODE_URL, params=params, timeout=self._timeout)
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("geocoding_request_failed", extra={"error": str(exc)})
            raise GeocodingUnavailable("Could not reach the address lookup service.") from exc

        status = payload.get("status")

        if status == "ZERO_RESULTS":
            return None

        if status in {"OVER_QUERY_LIMIT", "OVER_DAILY_LIMIT", "REQUEST_DENIED", "UNKNOWN_ERROR"}:
            logger.error(
                "geocoding_provider_error",
                # "message" is reserved on LogRecord; using it raises a KeyError.
                extra={"provider_status": status, "provider_message": payload.get("error_message")},
            )
            raise GeocodingUnavailable("The address lookup service is unavailable.")

        results = payload.get("results") or []
        if status != "OK" or not results:
            return None

        best = results[0]
        geometry = best.get("geometry") or {}
        location = geometry.get("location") or {}
        latitude, longitude = location.get("lat"), location.get("lng")

        if latitude is None or longitude is None:
            return None

        return Geocoded(
            latitude=float(latitude),
            longitude=float(longitude),
            source=self.source,
            precision=geometry.get("location_type") or "APPROXIMATE",
            formatted_address=best.get("formatted_address"),
        )


class ChainGeocoder:
    """Try each geocoder in order.

    A provider outage falls through to the next one rather than failing the
    request, because a customer should still be able to save an address and
    place an order when Google is having a bad day.
    """

    def __init__(self, *geocoders: Geocoder) -> None:
        self._geocoders = geocoders

    def geocode(self, *, address_text: str, pincode: str | None = None) -> Geocoded | None:
        last_error: GeocodingUnavailable | None = None

        for geocoder in self._geocoders:
            try:
                result = geocoder.geocode(address_text=address_text, pincode=pincode)
            except GeocodingUnavailable as exc:
                last_error = exc
                continue
            if result is not None:
                return result

        if last_error is not None:
            logger.info("geocoding_fell_through_all_providers")
        return None


class StaticGeocoder:
    """Scripted geocoder for tests and local development.

    `results` maps a pincode to (latitude, longitude). Anything not listed
    returns None; set `raise_unavailable` to simulate a provider outage.
    """

    source = "static"

    def __init__(
        self,
        results: dict[str, tuple[float, float]] | None = None,
        *,
        raise_unavailable: bool = False,
        precision: str = "ROOFTOP",
    ) -> None:
        self.results = results or {}
        self.raise_unavailable = raise_unavailable
        self.precision = precision
        self.calls: list[tuple[str, str | None]] = []

    def geocode(self, *, address_text: str, pincode: str | None = None) -> Geocoded | None:
        self.calls.append((address_text, pincode))
        if self.raise_unavailable:
            raise GeocodingUnavailable("Simulated provider outage.")

        match = self.results.get((pincode or "").strip())
        if match is None:
            return None

        return Geocoded(
            latitude=match[0],
            longitude=match[1],
            source=self.source,
            precision=self.precision,
            formatted_address=f"Test address, {pincode}",
        )


@lru_cache
def get_geocoder() -> Geocoder:
    """The geocoder the app uses, chosen from configuration."""
    fallback = PincodeCentroidGeocoder()
    if settings.google_maps_api_key:
        return ChainGeocoder(GoogleMapsGeocoder(settings.google_maps_api_key), fallback)

    logger.info("geocoding_using_offline_fallback_only")
    return fallback
