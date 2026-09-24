"""Cart endpoints and the price quote that drives checkout."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status

from app.core.deps import CurrentUser, DbSession
from app.core.rate_limit import WRITE_RATE_LIMIT
from app.schemas.cart import (
    BlockerPublic,
    CartItemAdd,
    CartItemQty,
    CartLinePublic,
    DeliveryOptionsPublic,
    DeliverySlotPublic,
    MergeCartRequest,
    QuotePublic,
    QuoteRequest,
)
from app.schemas.common import MessageResponse
from app.services import cart_service
from app.services.pricing import Quote, available_slots
from app.services.settings_service import get_store_settings

router = APIRouter(prefix="/cart", tags=["cart"])


def _to_public(quote: Quote) -> QuotePublic:
    return QuotePublic(
        lines=[
            CartLinePublic(
                variant_id=line.variant_id,
                product_id=line.product_id,
                product_name=line.product_name,
                product_slug=line.product_slug,
                variant_label=line.variant_label,
                sku=line.sku,
                unit=line.unit,
                unit_value=line.unit_value,
                image_url=line.image_url,
                unit_price_paise=line.unit_price_paise,
                mrp_paise=line.mrp_paise,
                qty=line.qty,
                requested_qty=line.requested_qty,
                line_total_paise=line.line_total_paise,
                available_qty=line.available_qty,
                issue=line.issue,
            )
            for line in quote.lines
        ],
        item_count=quote.item_count,
        line_count=len(quote.lines),
        subtotal_paise=quote.subtotal_paise,
        delivery_fee_paise=quote.delivery_fee_paise,
        discount_paise=quote.discount_paise,
        total_paise=quote.total_paise,
        savings_paise=quote.savings_paise,
        distance_km=quote.distance_km,
        is_serviceable=quote.is_serviceable,
        min_order_paise=quote.min_order_paise,
        meets_minimum=quote.meets_minimum,
        shortfall_paise=quote.shortfall_paise,
        free_delivery_threshold_paise=quote.free_delivery_threshold_paise,
        delivery_fee_waived=quote.delivery_fee_waived,
        amount_to_free_delivery_paise=quote.amount_to_free_delivery_paise,
        store_open=quote.store_open,
        cod_available=quote.cod_available,
        online_payment_available=quote.online_payment_available,
        available_payment_methods=quote.available_payment_methods,
        can_checkout=quote.can_checkout,
        blockers=[
            BlockerPublic(code=blocker.code, message=blocker.message, variant_id=blocker.variant_id)
            for blocker in quote.blockers
        ],
    )


@router.get(
    "",
    response_model=QuotePublic,
    summary="The current cart, priced live",
    description=(
        "Prices and stock are read from the catalog on every call, so a cart left "
        "open overnight reflects today's reality. No delivery fee is included "
        "until an address is chosen."
    ),
)
def get_cart(db: DbSession, user: CurrentUser) -> QuotePublic:
    quote, _address = cart_service.quote(db, user, require_address=False)
    return _to_public(quote)


@router.post(
    "/items",
    response_model=QuotePublic,
    status_code=status.HTTP_201_CREATED,
    summary="Add an item to the cart",
    responses={409: {"description": "Sold out, or more than the available quantity"}},
    dependencies=[Depends(WRITE_RATE_LIMIT)],
)
def add_item(payload: CartItemAdd, db: DbSession, user: CurrentUser) -> QuotePublic:
    cart_service.add_item(db, user, variant_id=payload.variant_id, qty=payload.qty)
    quote, _address = cart_service.quote(db, user, require_address=False)
    db.commit()
    return _to_public(quote)


@router.patch(
    "/items/{variant_id}",
    response_model=QuotePublic,
    summary="Set the quantity of a cart item (0 removes it)",
    dependencies=[Depends(WRITE_RATE_LIMIT)],
)
def set_item_qty(
    variant_id: int, payload: CartItemQty, db: DbSession, user: CurrentUser
) -> QuotePublic:
    cart_service.set_item_qty(db, user, variant_id=variant_id, qty=payload.qty)
    quote, _address = cart_service.quote(db, user, require_address=False)
    db.commit()
    return _to_public(quote)


@router.delete(
    "/items/{variant_id}",
    response_model=QuotePublic,
    summary="Remove an item from the cart",
)
def remove_item(variant_id: int, db: DbSession, user: CurrentUser) -> QuotePublic:
    cart_service.remove_item(db, user, variant_id=variant_id)
    quote, _address = cart_service.quote(db, user, require_address=False)
    db.commit()
    return _to_public(quote)


@router.delete("", response_model=MessageResponse, summary="Empty the cart")
def clear_cart(db: DbSession, user: CurrentUser) -> MessageResponse:
    cart_service.clear_cart(db, user)
    db.commit()
    return MessageResponse(message="Cart emptied.")


@router.post(
    "/merge",
    response_model=QuotePublic,
    summary="Merge a browser cart into the account cart after signing in",
    dependencies=[Depends(WRITE_RATE_LIMIT)],
)
def merge_cart(payload: MergeCartRequest, db: DbSession, user: CurrentUser) -> QuotePublic:
    cart_service.merge_guest_lines(
        db,
        user,
        [(line.variant_id, line.qty) for line in payload.lines],
        strategy=payload.strategy,
    )
    quote, _address = cart_service.quote(db, user, require_address=False)
    db.commit()
    return _to_public(quote)


@router.post(
    "/preview",
    response_model=QuotePublic,
    summary="Price a cart without signing in",
    description=(
        "Prices a list of variant ids and quantities, for a visitor whose cart is "
        "still held in their browser. No delivery fee, since there is no address "
        "yet. Nothing is saved."
    ),
)
def preview_cart(payload: MergeCartRequest, db: DbSession) -> QuotePublic:
    quote = cart_service.preview(
        db, [(line.variant_id, line.qty) for line in payload.lines]
    )
    return _to_public(quote)


@router.post(
    "/quote",
    response_model=QuotePublic,
    summary="Full quote for checkout, including the delivery fee",
    description=(
        "Pass the chosen address to get the distance-based delivery fee, the "
        "free-delivery waiver, the minimum-order check and any blockers that "
        "would stop the order being placed."
    ),
)
def quote_cart(payload: QuoteRequest, db: DbSession, user: CurrentUser) -> QuotePublic:
    quote, _address = cart_service.quote(
        db, user, address_id=payload.address_id, require_address=True
    )
    return _to_public(quote)


@router.get(
    "/delivery-options",
    response_model=DeliveryOptionsPublic,
    summary="Delivery dates and slots the customer can choose",
)
def delivery_options(db: DbSession, user: CurrentUser) -> DeliveryOptionsPublic:
    store = get_store_settings(db)
    slots = available_slots(store)

    return DeliveryOptionsPublic(
        slots=[
            DeliverySlotPublic(
                value=option.value,
                date=option.date,
                slot_key=option.slot_key,
                label=option.label,
                start=option.start,
                end=option.end,
                is_available=option.is_available,
                unavailable_reason=option.unavailable_reason,
            )
            for option in slots
        ],
        cutoff_time=store.order_cutoff_time.strftime("%H:%M"),
        same_day_delivery=store.same_day_delivery,
        note=(
            f"Order before {store.order_cutoff_time.strftime('%I:%M %p').lstrip('0')} "
            "for delivery the next day."
        ),
    )
