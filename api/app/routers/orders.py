"""Customer-facing order endpoints: place, list, track and cancel."""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, Query, status

from app.core.deps import CurrentUser, DbSession, EmailDelivererDep, GatewayDep
from app.core.rate_limit import CHECKOUT_RATE_LIMIT
from app.models import PaymentMethod
from app.schemas.common import Page
from app.schemas.order import (
    CancelOrderRequest,
    OrderDetail,
    OrderItemPublic,
    OrderStatusEventPublic,
    OrderSummary,
    PaymentPublic,
    PlaceOrderRequest,
    PlaceOrderResponse,
)
from app.services import notifications, order_service

router = APIRouter(prefix="/orders", tags=["orders"])


def to_detail(order) -> OrderDetail:
    """Build the full order view, hiding internal-only timeline entries."""
    payment = order.latest_payment

    return OrderDetail(
        id=order.id,
        order_number=order.order_number,
        status=order.status,
        status_label=order.status_label,
        payment_method=order.payment_method,
        payment_status=order.payment_status,
        subtotal_paise=order.subtotal_paise,
        delivery_fee_paise=order.delivery_fee_paise,
        discount_paise=order.discount_paise,
        total_paise=order.total_paise,
        refunded_paise=order.refunded_paise,
        delivery_date=order.delivery_date,
        delivery_slot_key=order.delivery_slot_key,
        delivery_slot_label=order.delivery_slot_label,
        delivery_slot_start=order.delivery_slot_start,
        delivery_slot_end=order.delivery_slot_end,
        contact_name=order.contact_name,
        contact_phone=order.contact_phone,
        address_line1=order.address_line1,
        address_line2=order.address_line2,
        address_landmark=order.address_landmark,
        address_area=order.address_area,
        address_city=order.address_city,
        address_state=order.address_state,
        address_pincode=order.address_pincode,
        distance_km=order.distance_km,
        latitude=order.latitude,
        longitude=order.longitude,
        customer_note=order.customer_note,
        cancellation_reason=order.cancellation_reason,
        placed_at=order.placed_at,
        accepted_at=order.accepted_at,
        packed_at=order.packed_at,
        out_for_delivery_at=order.out_for_delivery_at,
        delivered_at=order.delivered_at,
        created_at=order.created_at,
        items=[OrderItemPublic.model_validate(item) for item in order.items],
        timeline=[
            OrderStatusEventPublic(
                to_status=event.to_status,
                label=event.label,
                note=event.note,
                created_at=event.created_at,
            )
            for event in order.status_events
            if event.is_customer_visible
        ],
        payment=PaymentPublic.model_validate(payment) if payment else None,
        can_customer_cancel=order.can_customer_cancel,
        is_active=order_service.is_active(order),
    )


def to_summary(order) -> OrderSummary:
    return OrderSummary(
        id=order.id,
        order_number=order.order_number,
        status=order.status,
        status_label=order.status_label,
        payment_method=order.payment_method,
        payment_status=order.payment_status,
        total_paise=order.total_paise,
        item_count=order.item_count,
        delivery_date=order.delivery_date,
        delivery_slot_label=order.delivery_slot_label,
        created_at=order.created_at,
        can_customer_cancel=order.can_customer_cancel,
        summary_line=order_service.summary_line(order),
    )


@router.post(
    "",
    response_model=PlaceOrderResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Place an order from the current cart",
    description=(
        "Validates the address, slot and stock, then creates the order and empties "
        "the cart. Cash-on-delivery orders are placed immediately. Online orders "
        "are created as awaiting payment and returned with Razorpay Checkout "
        "parameters; they only become placed once the payment is verified."
    ),
    responses={
        409: {"description": "Stock changed, store closed, or an invalid slot"},
        422: {"description": "Address not serviceable, or payment method unavailable"},
    },
    dependencies=[Depends(CHECKOUT_RATE_LIMIT)],
)
def place_order(
    payload: PlaceOrderRequest,
    db: DbSession,
    user: CurrentUser,
    gateway: GatewayDep,
    background_tasks: BackgroundTasks,
    deliver_email: EmailDelivererDep,
) -> PlaceOrderResponse:
    order = order_service.place_order(db, user, payload)

    requires_payment = order.payment_method == PaymentMethod.RAZORPAY
    checkout_params = None
    message = (
        "Order placed. We will confirm it shortly and deliver in your chosen slot."
    )
    queued = None

    if requires_payment:
        # Import here so the orders module does not hard-depend on the payment
        # provider being configured.
        from app.services import payment_service

        checkout_params = payment_service.create_checkout(db, order, user, gateway=gateway)
        message = "Almost there. Complete the payment to confirm your order."
    else:
        # A prepaid order is not yet real, so its confirmation waits for payment.
        queued = notifications.send_order_confirmation(db, order, user)

    db.commit()
    db.refresh(order)
    notifications.dispatch(background_tasks, deliver_email, queued)

    return PlaceOrderResponse(
        order=to_detail(order),
        requires_payment=requires_payment,
        payment=checkout_params,
        message=message,
    )


@router.get(
    "",
    response_model=Page[OrderSummary],
    summary="Your order history, newest first",
)
def list_orders(
    db: DbSession,
    user: CurrentUser,
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=50),
    active_only: bool = Query(False, description="Only orders still in progress"),
) -> Page[OrderSummary]:
    orders, total = order_service.list_orders(
        db, user, page=page, page_size=page_size, active_only=active_only
    )
    return Page.build(
        [to_summary(order) for order in orders], page=page, page_size=page_size, total=total
    )


@router.get(
    "/{order_number}",
    response_model=OrderDetail,
    summary="One order, with its full delivery timeline",
    responses={404: {"description": "No such order, or it belongs to someone else"}},
)
def get_order(order_number: str, db: DbSession, user: CurrentUser) -> OrderDetail:
    order = order_service.get_order_for_user(db, user, order_number)
    return to_detail(order)


@router.post(
    "/{order_number}/cancel",
    response_model=OrderDetail,
    summary="Cancel an order that has not been accepted yet",
    description=(
        "Allowed while the order is awaiting payment or newly placed. Stock goes "
        "back on the shelf immediately. Once the shop has accepted the order, "
        "cancellation needs a call to the store."
    ),
    responses={409: {"description": "Too late to cancel from here"}},
)
def cancel_order(
    order_number: str,
    payload: CancelOrderRequest,
    db: DbSession,
    user: CurrentUser,
    background_tasks: BackgroundTasks,
    deliver_email: EmailDelivererDep,
) -> OrderDetail:
    order = order_service.cancel_by_customer(db, user, order_number, reason=payload.reason)
    queued = notifications.send_order_cancelled(db, order, user, reason=payload.reason)
    db.commit()
    db.refresh(order)
    notifications.dispatch(background_tasks, deliver_email, queued)
    return to_detail(order)
