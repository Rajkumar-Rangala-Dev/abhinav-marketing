"""Operational settings the shop owner edits from the admin console."""

from __future__ import annotations

from datetime import time
from typing import Any

from sqlalchemy import Boolean, CheckConstraint, Float, Integer, String, Text, Time
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, TimestampMixin

#: The store's own coordinates: Visakhapatnam. Distances are measured from here.
DEFAULT_STORE_LATITUDE = 17.7231
DEFAULT_STORE_LONGITUDE = 83.3012

#: Distance-based delivery fee tiers, cheapest first. `max_km` is inclusive.
DEFAULT_FEE_TIERS: list[dict[str, Any]] = [
    {"max_km": 5.0, "fee_paise": 2000, "label": "Up to 5 km"},
    {"max_km": 10.0, "fee_paise": 4000, "label": "5 to 10 km"},
    {"max_km": 20.0, "fee_paise": 6000, "label": "10 to 20 km"},
]

#: Delivery windows offered at checkout.
DEFAULT_SLOTS: list[dict[str, Any]] = [
    {"key": "morning", "label": "Morning 7 AM - 10 AM", "start": "07:00", "end": "10:00"},
    {"key": "evening", "label": "Evening 5 PM - 8 PM", "start": "17:00", "end": "20:00"},
]


class StoreSettings(Base, TimestampMixin):
    """Single-row configuration table (id is pinned to 1)."""

    __tablename__ = "store_settings"
    __table_args__ = (
        CheckConstraint("id = 1", name="single_row"),
        CheckConstraint("service_radius_km > 0", name="radius_positive"),
        CheckConstraint("min_order_paise >= 0", name="min_order_non_negative"),
        CheckConstraint(
            "max_delivery_days_ahead >= 1", name="max_delivery_days_ahead_positive"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)

    # ---- Store identity ----------------------------------------------------
    store_name: Mapped[str] = mapped_column(String(120), default="Abhinav Marketing")
    store_phone: Mapped[str] = mapped_column(String(20), default="+91 90000 00000")
    store_email: Mapped[str] = mapped_column(String(255), default="orders@abhinavmarketing.in")
    store_address: Mapped[str] = mapped_column(
        Text, default="Visakhapatnam, Andhra Pradesh 530013"
    )
    store_whatsapp: Mapped[str | None] = mapped_column(String(20))

    # ---- Serviceability ----------------------------------------------------
    store_latitude: Mapped[float] = mapped_column(Float, default=DEFAULT_STORE_LATITUDE)
    store_longitude: Mapped[float] = mapped_column(Float, default=DEFAULT_STORE_LONGITUDE)
    service_radius_km: Mapped[float] = mapped_column(Float, default=20.0, nullable=False)

    # ---- Pricing rules -----------------------------------------------------
    min_order_paise: Mapped[int] = mapped_column(Integer, default=20000, nullable=False)
    free_delivery_threshold_paise: Mapped[int | None] = mapped_column(Integer, default=80000)
    delivery_fee_tiers: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=lambda: list(DEFAULT_FEE_TIERS), nullable=False
    )

    # ---- Delivery scheduling ----------------------------------------------
    delivery_slots: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=lambda: list(DEFAULT_SLOTS), nullable=False
    )
    order_cutoff_time: Mapped[time] = mapped_column(Time, default=time(20, 0), nullable=False)
    same_day_delivery: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    max_delivery_days_ahead: Mapped[int] = mapped_column(Integer, default=7, nullable=False)

    # ---- Payment options ---------------------------------------------------
    cod_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    online_payment_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    cod_max_order_paise: Mapped[int | None] = mapped_column(Integer, default=500000)

    # ---- Store open / closed ----------------------------------------------
    is_store_open: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    closed_message: Mapped[str] = mapped_column(
        Text,
        default=(
            "We are not accepting orders right now. Please check back during "
            "business hours."
        ),
    )
    announcement: Mapped[str | None] = mapped_column(Text)

    # ---- Derived helpers ---------------------------------------------------
    @property
    def sorted_fee_tiers(self) -> list[dict[str, Any]]:
        return sorted(self.delivery_fee_tiers or [], key=lambda t: float(t["max_km"]))

    def fee_for_distance(self, distance_km: float) -> int:
        """Delivery fee in paise for a distance, before any free-delivery waiver."""
        for tier in self.sorted_fee_tiers:
            if distance_km <= float(tier["max_km"]):
                return int(tier["fee_paise"])
        # Beyond the last tier the address is not serviceable; charge the top fee
        # so callers that skip the serviceability check never under-charge.
        tiers = self.sorted_fee_tiers
        return int(tiers[-1]["fee_paise"]) if tiers else 0

    def slot_by_key(self, key: str) -> dict[str, Any] | None:
        for slot in self.delivery_slots or []:
            if slot.get("key") == key:
                return slot
        return None

    def __repr__(self) -> str:  # pragma: no cover
        return f"<StoreSettings open={self.is_store_open} radius={self.service_radius_km}km>"
