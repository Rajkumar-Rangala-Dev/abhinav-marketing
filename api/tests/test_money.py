"""Money helpers. Every amount in the system is integer paise."""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.core.money import format_inr, paise_to_rupees, rupees_to_paise


@pytest.mark.parametrize(
    ("rupees", "paise"),
    [
        (45, 4500),
        (45.5, 4550),
        ("99.99", 9999),
        (0, 0),
        (890, 89000),
        # Half-up rounding, not banker's rounding.
        ("0.005", 1),
        ("10.555", 1056),
    ],
)
def test_rupees_to_paise(rupees: float | str, paise: int) -> None:
    assert rupees_to_paise(rupees) == paise


def test_paise_to_rupees_returns_two_decimals() -> None:
    assert paise_to_rupees(4500) == Decimal("45.00")
    assert paise_to_rupees(1) == Decimal("0.01")


@pytest.mark.parametrize(
    ("paise", "formatted"),
    [
        (4500, "\u20b945.00"),
        (0, "\u20b90.00"),
        (99900, "\u20b9999.00"),
        (100000, "\u20b91,000.00"),
        (1234567, "\u20b912,345.67"),
        # Indian grouping: lakhs and crores, not thousands all the way up.
        (123456789, "\u20b912,34,567.89"),
        (-4500, "-\u20b945.00"),
    ],
)
def test_format_inr_uses_indian_grouping(paise: int, formatted: str) -> None:
    assert format_inr(paise) == formatted


def test_round_trip_is_lossless() -> None:
    for paise in (1, 45, 4500, 89000, 123456789):
        assert rupees_to_paise(paise_to_rupees(paise)) == paise
