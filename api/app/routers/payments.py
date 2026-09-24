"""Online payment endpoints for the browser and the Android app."""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends

from app.core.deps import CurrentUser, DbSession, EmailDelivererDep, GatewayDep
from app.core.errors import NotFoundError
from app.core.rate_limit import PAYMENT_RATE_LIMIT
from app.models import Order
from app.routers.orders import to_detail
from app.schemas.common import AppModel
from app.schemas.order import OrderDetail, RazorpayCheckoutParams
from app.services import notifications, order_service, payment_service

router = APIRouter(prefix="/payments", tags=["payments"])


class CreateCheckoutRequest(AppModel):
    order_number: str


class VerifyPaymentRequest(AppModel):
    """Exactly what Razorpay Checkout hands back on success."""

    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str


class VerifyPaymentResponse(AppModel):
    order: OrderDetail
    message: str


@router.post(
    "/razorpay/order",
    response_model=RazorpayCheckoutParams,
    summary="Open (or reopen) Razorpay Checkout for an unpaid order",
    description=(
        "Used when a customer abandons Checkout and returns, or retries after a "
        "failed attempt. The same Razorpay order is reused where possible."
    ),
    dependencies=[Depends(PAYMENT_RATE_LIMIT)],
)
def create_razorpay_order(
    payload: CreateCheckoutRequest,
    db: DbSession,
    user: CurrentUser,
    gateway: GatewayDep,
) -> RazorpayCheckoutParams:
    order = order_service.get_order_for_user(db, user, payload.order_number)
    if order.user_id != user.id:
        raise NotFoundError("We could not find that order.", code="order_not_found")

    params = payment_service.create_checkout(db, order, user, gateway=gateway)
    db.commit()
    return params


@router.post(
    "/razorpay/verify",
    response_model=VerifyPaymentResponse,
    summary="Confirm a payment returned by Razorpay Checkout",
    description=(
        "Verifies the signature, cross-checks the amount with Razorpay, then "
        "places the order. Safe to call more than once for the same payment; the "
        "webhook is the authority if this call never arrives."
    ),
    responses={
        422: {"description": "Signature mismatch or amount mismatch"},
        404: {"description": "No order matches that payment"},
    },
    dependencies=[Depends(PAYMENT_RATE_LIMIT)],
)
def verify_razorpay_payment(
    payload: VerifyPaymentRequest,
    db: DbSession,
    user: CurrentUser,
    gateway: GatewayDep,
    background_tasks: BackgroundTasks,
    deliver_email: EmailDelivererDep,
) -> VerifyPaymentResponse:
    order: Order = payment_service.verify_checkout_payment(
        db,
        user,
        razorpay_order_id=payload.razorpay_order_id,
        razorpay_payment_id=payload.razorpay_payment_id,
        razorpay_signature=payload.razorpay_signature,
        gateway=gateway,
    )

    paid = order.payment_status.value == "paid"
    queued = notifications.send_order_confirmation(db, order, user) if paid else None

    db.commit()
    db.refresh(order)
    notifications.dispatch(background_tasks, deliver_email, queued)
    return VerifyPaymentResponse(
        order=to_detail(order),
        message=(
            "Payment received. Your order is confirmed."
            if paid
            else "That payment did not go through. Please try again."
        ),
    )
