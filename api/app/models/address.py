"""Customer delivery addresses, geocoded once and cached."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.user import User


class Address(Base, TimestampMixin):
    """A saved delivery address.

    Latitude/longitude and `distance_km` are resolved at save time via the
    geocoding service, then cached here so checkout does not pay for a Maps
    lookup on every quote. `is_serviceable` is the cached verdict; admin can
    force it true for a borderline address.
    """

    __tablename__ = "addresses"
    __table_args__ = (Index("ix_addresses_user_default", "user_id", "is_default"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )

    label: Mapped[str] = mapped_column(String(40), default="Home", nullable=False)
    contact_name: Mapped[str] = mapped_column(String(120), nullable=False)
    contact_phone: Mapped[str] = mapped_column(String(20), nullable=False)
    line1: Mapped[str] = mapped_column(String(255), nullable=False)
    line2: Mapped[str | None] = mapped_column(String(255))
    landmark: Mapped[str | None] = mapped_column(String(160))
    area: Mapped[str | None] = mapped_column(String(120))
    city: Mapped[str] = mapped_column(String(80), default="Visakhapatnam", nullable=False)
    state: Mapped[str] = mapped_column(String(80), default="Andhra Pradesh", nullable=False)
    pincode: Mapped[str] = mapped_column(String(6), nullable=False, index=True)

    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    distance_km: Mapped[float | None] = mapped_column(Float)
    is_serviceable: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    geocode_source: Mapped[str | None] = mapped_column(String(30))
    geocode_precision: Mapped[str | None] = mapped_column(String(30))
    geocoded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    serviceability_note: Mapped[str | None] = mapped_column(String(255))
    admin_override: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    user: Mapped[User] = relationship(back_populates="addresses")

    @property
    def one_line(self) -> str:
        parts = [self.line1, self.line2, self.landmark, self.area, self.city, self.pincode]
        return ", ".join(p for p in parts if p)

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Address {self.id} {self.pincode} serviceable={self.is_serviceable}>"
