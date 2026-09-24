"""Money helpers.

Every monetary amount in this codebase is an integer number of paise.
Razorpay also works in paise, so this avoids float rounding entirely.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal


def rupees_to_paise(rupees: float | str | Decimal) -> int:
    """Convert a rupee amount to paise, rounding half-up to the nearest paisa."""
    value = Decimal(str(rupees)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return int(value * 100)


def paise_to_rupees(paise: int) -> Decimal:
    """Convert paise to a two-decimal rupee Decimal."""
    return (Decimal(paise) / Decimal(100)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def format_inr(paise: int) -> str:
    """Format paise as an Indian-grouped rupee string, e.g. 123456789 -> '₹12,34,567.89'."""
    rupees = paise_to_rupees(paise)
    sign = "-" if rupees < 0 else ""
    whole, _, frac = f"{abs(rupees):.2f}".partition(".")

    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups + [tail])

    return f"{sign}\u20b9{whole}.{frac}"
