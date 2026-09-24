"""Server-side cart: one per customer, priced live on every read.

Prices and stock are never cached on the cart row. A customer who leaves a tab
open overnight sees today's price and today's availability, and the quote tells
them plainly when something changed.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.errors import ConflictError, NotFoundError, ValidationError
from app.core.logging import get_logger
from app.models import Address, Cart, CartItem, ProductVariant, User
from app.services.pricing import PricedLine, Quote, compute_quote, price_line
from app.services.settings_service import get_store_settings

logger = get_logger(__name__)

MAX_CART_LINES = 50


def get_or_create_cart(db: Session, user: User) -> Cart:
    cart = db.scalar(select(Cart).where(Cart.user_id == user.id))
    if cart is None:
        cart = Cart(user_id=user.id)
        db.add(cart)
        db.flush()
    return cart


def _load_variant(db: Session, variant_id: int) -> ProductVariant:
    variant = db.scalar(
        select(ProductVariant)
        .options(joinedload(ProductVariant.product))
        .where(ProductVariant.id == variant_id)
    )
    if variant is None:
        raise NotFoundError("We could not find that item.", code="variant_not_found")
    return variant


def _require_purchasable(variant: ProductVariant) -> None:
    if not variant.is_active or not variant.product.is_active:
        raise ConflictError(
            f"{variant.product.name} ({variant.label}) is no longer available.",
            code="item_unavailable",
        )
    if variant.stock_qty <= 0:
        raise ConflictError(
            f"{variant.product.name} ({variant.label}) has just sold out.",
            code="out_of_stock",
        )


def _items(db: Session, cart: Cart) -> list[CartItem]:
    return list(
        db.scalars(
            select(CartItem)
            .options(joinedload(CartItem.variant).joinedload(ProductVariant.product))
            .where(CartItem.cart_id == cart.id)
            .order_by(CartItem.id)
        )
        .unique()
        .all()
    )


def priced_lines(db: Session, user: User) -> list[PricedLine]:
    """The cart, priced against the live catalog."""
    cart = get_or_create_cart(db, user)
    return [price_line(item.variant, item.qty) for item in _items(db, cart)]


def add_item(db: Session, user: User, *, variant_id: int, qty: int = 1) -> CartItem:
    """Add to the cart, or top up the quantity if it is already there."""
    cart = get_or_create_cart(db, user)
    variant = _load_variant(db, variant_id)
    _require_purchasable(variant)

    existing = db.scalar(
        select(CartItem).where(CartItem.cart_id == cart.id, CartItem.variant_id == variant_id)
    )

    if existing is None and len(_items(db, cart)) >= MAX_CART_LINES:
        raise ValidationError(
            f"A cart can hold up to {MAX_CART_LINES} different items.",
            code="cart_full",
        )

    desired = (existing.qty if existing else 0) + qty
    cap = min(variant.stock_qty, variant.max_order_qty)

    if desired > cap:
        if (existing.qty if existing else 0) >= cap:
            raise ConflictError(
                f"You already have all {cap} available of {variant.product.name} "
                f"({variant.label}) in your cart.",
                code="quantity_unavailable",
                details={"available_qty": cap, "variant_id": variant_id},
            )
        desired = cap

    if existing is None:
        existing = CartItem(cart_id=cart.id, variant_id=variant_id, qty=desired)
        db.add(existing)
    else:
        existing.qty = desired

    db.flush()
    return existing


def set_item_qty(db: Session, user: User, *, variant_id: int, qty: int) -> CartItem | None:
    """Set an exact quantity. Zero removes the line."""
    cart = get_or_create_cart(db, user)
    item = db.scalar(
        select(CartItem)
        .options(joinedload(CartItem.variant).joinedload(ProductVariant.product))
        .where(CartItem.cart_id == cart.id, CartItem.variant_id == variant_id)
    )
    if item is None:
        raise NotFoundError("That item is not in your cart.", code="cart_item_not_found")

    if qty == 0:
        db.delete(item)
        db.flush()
        return None

    variant = item.variant
    cap = min(variant.stock_qty, variant.max_order_qty)
    if qty > cap:
        raise ConflictError(
            f"Only {cap} of {variant.product.name} ({variant.label}) "
            f"{'is' if cap == 1 else 'are'} available.",
            code="quantity_unavailable",
            details={"available_qty": cap, "variant_id": variant_id},
        )

    item.qty = qty
    db.flush()
    return item


def remove_item(db: Session, user: User, *, variant_id: int) -> None:
    cart = get_or_create_cart(db, user)
    item = db.scalar(
        select(CartItem).where(CartItem.cart_id == cart.id, CartItem.variant_id == variant_id)
    )
    if item is None:
        raise NotFoundError("That item is not in your cart.", code="cart_item_not_found")
    db.delete(item)
    db.flush()


def clear_cart(db: Session, user: User) -> None:
    cart = get_or_create_cart(db, user)
    for item in _items(db, cart):
        db.delete(item)
    db.flush()


def merge_guest_lines(
    db: Session,
    user: User,
    lines: list[tuple[int, int]],
    *,
    strategy: str = "max",
) -> list[str]:
    """Fold a browser cart into the server cart at sign-in.

    Returns human-readable notes about anything that could not be merged, so the
    UI can explain why an item is missing rather than silently dropping it.

    `max` (the default) keeps whichever quantity is larger, which is the least
    surprising outcome when the same person filled both carts.
    """
    cart = get_or_create_cart(db, user)
    notes: list[str] = []

    for variant_id, qty in lines:
        variant = db.scalar(
            select(ProductVariant)
            .options(joinedload(ProductVariant.product))
            .where(ProductVariant.id == variant_id)
        )
        if variant is None or not variant.is_active or not variant.product.is_active:
            notes.append("An item in your saved cart is no longer available.")
            continue

        cap = min(variant.stock_qty, variant.max_order_qty)
        if cap <= 0:
            notes.append(f"{variant.product.name} ({variant.label}) has sold out.")
            continue

        existing = db.scalar(
            select(CartItem).where(
                CartItem.cart_id == cart.id, CartItem.variant_id == variant_id
            )
        )
        if existing is None:
            db.add(CartItem(cart_id=cart.id, variant_id=variant_id, qty=min(qty, cap)))
        else:
            merged = qty + existing.qty if strategy == "sum" else max(qty, existing.qty)
            existing.qty = min(merged, cap)

        if qty > cap:
            notes.append(
                f"Only {cap} of {variant.product.name} ({variant.label}) are available."
            )

    db.flush()
    logger.info("guest_cart_merged", extra={"user_id": user.id, "lines": len(lines)})
    return notes


def preview(db: Session, lines: list[tuple[int, int]]) -> Quote:
    """Price a browser-held cart for a visitor who has not signed in.

    Unknown or withdrawn variants are simply skipped: a visitor should not be
    shown an error for something that quietly left the catalog.
    """
    store = get_store_settings(db)
    priced: list[PricedLine] = []

    for variant_id, qty in lines:
        variant = db.scalar(
            select(ProductVariant)
            .options(joinedload(ProductVariant.product))
            .where(ProductVariant.id == variant_id)
        )
        # Withdrawn items are dropped rather than reported: a browser cart can be
        # weeks old, and a permanent "sold out" line the visitor cannot resolve is
        # worse than it quietly disappearing. Sold-out-but-listed items are still
        # shown, because those come back.
        if variant is None or not variant.is_active or not variant.product.is_active:
            continue
        priced.append(price_line(variant, qty))

    return compute_quote(store, priced, require_address=False)


def quote(
    db: Session,
    user: User,
    *,
    address_id: int | None = None,
    require_address: bool = False,
) -> tuple[Quote, Address | None]:
    """Price the cart, optionally against a chosen delivery address."""
    store = get_store_settings(db)
    lines = priced_lines(db, user)

    address: Address | None = None
    if address_id is not None:
        address = db.scalar(
            select(Address).where(
                Address.id == address_id,
                Address.user_id == user.id,
                Address.is_deleted.is_(False),
            )
        )
        if address is None:
            raise NotFoundError(
                "We could not find that delivery address.", code="address_not_found"
            )

    result = compute_quote(
        store,
        lines,
        distance_km=address.distance_km if address else None,
        is_serviceable=address.is_serviceable if address else None,
        address_selected=address is not None,
        require_address=require_address,
    )
    return result, address


def sync_cart_to_availability(db: Session, user: User) -> list[str]:
    """Trim the cart to what can actually be supplied.

    Called before payment so a customer is never charged for something that sold
    out while they were choosing a slot. Returns notes describing what changed.
    """
    cart = get_or_create_cart(db, user)
    notes: list[str] = []

    for item in _items(db, cart):
        variant = item.variant
        cap = min(variant.stock_qty, variant.max_order_qty)

        if not variant.is_active or not variant.product.is_active or cap <= 0:
            notes.append(
                f"{variant.product.name} ({variant.label}) sold out and was removed."
            )
            db.delete(item)
        elif item.qty > cap:
            notes.append(
                f"{variant.product.name} ({variant.label}) reduced to {cap}, "
                "which is all we have left."
            )
            item.qty = cap

    db.flush()
    return notes
