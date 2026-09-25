"""Order pricing: subtotal, distance-based delivery fee, and checkout blockers.

Deliberately pure. Everything comes in as plain values and a settings row, so the
rules can be tested exhaustively without a cart, a customer or a request. The
same function prices the cart preview, the checkout page and the order that
finally gets written, which is what keeps those three from disagreeing.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from app.models import ProductVariant, StoreSettings
from app.models.enums import PaymentMethod, Unit

# --- Blocker codes ---------------------------------------------------------

STORE_CLOSED = "store_closed"
CART_EMPTY = "cart_empty"
BELOW_MINIMUM = "below_minimum_order"
ADDRESS_REQUIRED = "address_required"
ADDRESS_NOT_SERVICEABLE = "address_not_serviceable"
ITEM_UNAVAILABLE = "item_unavailable"
SLOT_REQUIRED = "delivery_slot_required"


@dataclass(frozen=True)
class Blocker:
    """Something that must be resolved before checkout can proceed."""

    code: str
    message: str
    variant_id: int | None = None


@dataclass
class PricedLine:
    """One cart line, priced from the live variant record.

    `issue` is set when what the customer asked for is no longer possible:
    `out_of_stock` when nothing is left, `reduced` when only part of the
    requested quantity can be supplied.
    """

    variant_id: int
    product_id: int
    product_name: str
    product_slug: str
    variant_label: str
    sku: str
    unit: Unit
    unit_value: float
    image_url: str | None
    unit_price_paise: int
    mrp_paise: int | None
    requested_qty: int
    qty: int
    available_qty: int
    is_active: bool
    issue: str | None = None

    @property
    def line_total_paise(self) -> int:
        return self.unit_price_paise * self.qty

    @property
    def mrp_total_paise(self) -> int:
        return (self.mrp_paise or self.unit_price_paise) * self.qty

    @property
    def is_deliverable(self) -> bool:
        return self.qty > 0 and self.is_active


@dataclass
class Quote:
    """A complete, ready-to-show price breakdown."""

    lines: list[PricedLine]
    subtotal_paise: int
    delivery_fee_paise: int
    discount_paise: int
    total_paise: int
    savings_paise: int

    item_count: int
    distance_km: float | None
    is_serviceable: bool | None

    min_order_paise: int
    meets_minimum: bool
    shortfall_paise: int

    free_delivery_threshold_paise: int | None
    delivery_fee_waived: bool
    amount_to_free_delivery_paise: int | None

    store_open: bool
    cod_available: bool
    online_payment_available: bool

    blockers: list[Blocker] = field(default_factory=list)

    @property
    def can_checkout(self) -> bool:
        return not self.blockers

    @property
    def available_payment_methods(self) -> list[PaymentMethod]:
        methods: list[PaymentMethod] = []
        if self.online_payment_available:
            methods.append(PaymentMethod.RAZORPAY)
        if self.cod_available:
            methods.append(PaymentMethod.COD)
        return methods


def price_line(variant: ProductVariant, requested_qty: int) -> PricedLine:
    """Price a single line against the live variant, clamping to what is left."""
    cap = min(variant.stock_qty, variant.max_order_qty)
    qty = max(min(requested_qty, cap), 0)

    issue: str | None = None
    if not variant.is_active or variant.stock_qty <= 0:
        qty = 0
        issue = "out_of_stock"
    elif qty < requested_qty:
        issue = "reduced"

    return PricedLine(
        variant_id=variant.id,
        product_id=variant.product_id,
        product_name=variant.product.name,
        product_slug=variant.product.slug,
        variant_label=variant.label,
        sku=variant.sku,
        unit=variant.unit,
        unit_value=float(variant.unit_value),
        image_url=variant.image_url or variant.product.image_url,
        unit_price_paise=variant.price_paise,
        mrp_paise=variant.mrp_paise,
        requested_qty=requested_qty,
        qty=qty,
        available_qty=max(cap, 0),
        is_active=variant.is_active and variant.product.is_active,
        issue=issue,
    )


def delivery_fee_for(
    store: StoreSettings, *, subtotal_paise: int, distance_km: float | None
) -> tuple[int, bool]:
    """Return (fee_paise, waived). Distance decides the tier, subtotal can waive it."""
    if distance_km is None:
        return 0, False

    fee = store.fee_for_distance(distance_km)
    threshold = store.free_delivery_threshold_paise

    if threshold is not None and subtotal_paise >= threshold:
        return 0, True

    return fee, False


def compute_quote(
    store: StoreSettings,
    lines: list[PricedLine],
    *,
    distance_km: float | None = None,
    is_serviceable: bool | None = None,
    address_selected: bool = False,
    require_address: bool = True,
) -> Quote:
    """Turn priced lines plus a delivery distance into a full quote.

    `require_address` is False for the cart page, where a customer has not chosen
    an address yet and we only want an indicative subtotal.
    """
    deliverable = [line for line in lines if line.is_deliverable]
    subtotal = sum(line.line_total_paise for line in deliverable)
    mrp_total = sum(line.mrp_total_paise for line in deliverable)
    item_count = sum(line.qty for line in deliverable)

    fee, waived = delivery_fee_for(
        store, subtotal_paise=subtotal, distance_km=distance_km if address_selected else None
    )

    discount = 0
    total = max(subtotal + fee - discount, 0)

    threshold = store.free_delivery_threshold_paise
    amount_to_free = None
    if threshold is not None and subtotal < threshold and deliverable:
        amount_to_free = threshold - subtotal

    meets_minimum = subtotal >= store.min_order_paise
    shortfall = max(store.min_order_paise - subtotal, 0)

    cod_available = store.cod_enabled and (
        store.cod_max_order_paise is None or total <= store.cod_max_order_paise
    )

    blockers: list[Blocker] = []

    if not store.is_store_open:
        blockers.append(Blocker(STORE_CLOSED, store.closed_message))

    if not lines:
        blockers.append(
            Blocker(CART_EMPTY, "Your cart is empty. Add something fresh to continue.")
        )

    # Per-line problems are always reported, even when they leave nothing
    # deliverable: "Button Mushrooms just sold out" is far more useful than
    # "your cart is empty" to someone looking at an item on screen.
    for line in lines:
        if line.issue == "out_of_stock":
            blockers.append(
                Blocker(
                    ITEM_UNAVAILABLE,
                    f"{line.product_name} ({line.variant_label}) has just sold out. "
                    "Please remove it to continue.",
                    variant_id=line.variant_id,
                )
            )
        elif line.issue == "reduced":
            blockers.append(
                Blocker(
                    ITEM_UNAVAILABLE,
                    f"Only {line.available_qty} of {line.product_name} "
                    f"({line.variant_label}) are left. Please update the quantity.",
                    variant_id=line.variant_id,
                )
            )

    # The minimum only makes sense once there is something to buy.
    if deliverable and not meets_minimum:
        from app.core.money import format_inr

        blockers.append(
            Blocker(
                BELOW_MINIMUM,
                f"Our minimum order is {format_inr(store.min_order_paise)}. "
                f"Please add {format_inr(shortfall)} more to continue.",
            )
        )

    if require_address:
        if not address_selected:
            blockers.append(
                Blocker(ADDRESS_REQUIRED, "Please choose a delivery address to continue.")
            )
        elif is_serviceable is False:
            blockers.append(
                Blocker(
                    ADDRESS_NOT_SERVICEABLE,
                    "We do not deliver to that address yet. Please choose another one.",
                )
            )

    return Quote(
        lines=lines,
        subtotal_paise=subtotal,
        delivery_fee_paise=fee,
        discount_paise=discount,
        total_paise=total,
        savings_paise=max(mrp_total - subtotal, 0),
        item_count=item_count,
        distance_km=distance_km if address_selected else None,
        is_serviceable=is_serviceable if address_selected else None,
        min_order_paise=store.min_order_paise,
        meets_minimum=meets_minimum,
        shortfall_paise=shortfall,
        free_delivery_threshold_paise=threshold,
        delivery_fee_waived=waived,
        amount_to_free_delivery_paise=amount_to_free,
        store_open=store.is_store_open,
        cod_available=cod_available,
        online_payment_available=store.can_take_online_payment,
        blockers=blockers,
    )


# --- Delivery scheduling ---------------------------------------------------


@dataclass(frozen=True)
class DeliverySlotOption:
    """A slot the customer can pick, on a specific date."""

    date: date
    slot_key: str
    label: str
    start: str
    end: str
    is_available: bool
    unavailable_reason: str | None = None

    @property
    def value(self) -> str:
        """Stable identifier the client sends back: "2026-09-15:morning"."""
        return f"{self.date.isoformat()}:{self.slot_key}"


def _parse_time(value: str, fallback: time) -> time:
    try:
        hour, minute = value.split(":")[:2]
        return time(int(hour), int(minute))
    except (ValueError, AttributeError):
        return fallback


def available_slots(
    store: StoreSettings, *, now: datetime | None = None
) -> list[DeliverySlotOption]:
    """Slots the customer may choose, honouring the daily cutoff.

    Orders placed after the cutoff cannot be delivered next morning, so the
    earliest date moves on by a day. Same-day delivery is off by default; when
    enabled, a slot whose start time has already passed is not offered.
    """
    current = now or datetime.now()
    today = current.date()

    cutoff = store.order_cutoff_time
    past_cutoff = current.time() >= cutoff

    first_date = today if store.same_day_delivery else today + timedelta(days=1)
    if past_cutoff and not store.same_day_delivery:
        first_date = today + timedelta(days=2)

    options: list[DeliverySlotOption] = []
    for offset in range(store.max_delivery_days_ahead):
        day = first_date + timedelta(days=offset)
        for slot in store.delivery_slots or []:
            start = _parse_time(str(slot.get("start", "07:00")), time(7, 0))
            end = _parse_time(str(slot.get("end", "10:00")), time(10, 0))

            available = True
            reason: str | None = None

            # Same-day: offer only slots that have not started yet.
            if day == today and current.time() >= start:
                available = False
                reason = "This slot has already started."

            options.append(
                DeliverySlotOption(
                    date=day,
                    slot_key=str(slot.get("key", "")),
                    label=str(slot.get("label", "")),
                    start=start.strftime("%H:%M"),
                    end=end.strftime("%H:%M"),
                    is_available=available,
                    unavailable_reason=reason,
                )
            )

    return options


def find_slot(
    store: StoreSettings, *, delivery_date: date, slot_key: str, now: datetime | None = None
) -> DeliverySlotOption | None:
    """Look up a chosen slot among the currently offered ones."""
    for option in available_slots(store, now=now):
        if option.date == delivery_date and option.slot_key == slot_key:
            return option
    return None
