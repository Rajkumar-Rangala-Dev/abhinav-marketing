"""Admin order queue: accept, reject, advance, refund."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, BackgroundTasks, Depends, Query

from app.core.deps import AdminUser, ClientIp, DbSession, EmailDelivererDep, GatewayDep
from app.core.rate_limit import WRITE_RATE_LIMIT
from app.models import Order, OrderStatus, PaymentMethod
from app.routers.orders import to_detail
from app.schemas.admin import (
    AcceptOrderRequest,
    AdminOrderCounts,
    AdminOrderSummary,
    AdvanceStatusRequest,
    DashboardStats,
    RefundRequest,
    RejectOrderRequest,
)
from app.schemas.common import MessageResponse, Page
from app.schemas.order import OrderDetail
from app.services import admin_order_service, notifications, order_service, payment_service

router = APIRouter(prefix="/admin", tags=["admin/orders"])


def _summary(order: Order) -> AdminOrderSummary:
    return AdminOrderSummary(
        id=order.id,
        order_number=order.order_number,
        status=order.status,
        status_label=order.status_label,
        payment_method=order.payment_method,
        payment_status=order.payment_status,
        total_paise=order.total_paise,
        item_count=order.item_count,
        customer_name=order.contact_name,
        customer_phone=order.contact_phone,
        customer_email=order.user.email,
        delivery_date=order.delivery_date,
        delivery_slot_label=order.delivery_slot_label,
        address_area=order.address_area,
        address_pincode=order.address_pincode,
        distance_km=order.distance_km,
        created_at=order.created_at,
        summary_line=order_service.summary_line(order),
        needs_attention=admin_order_service.needs_attention(order),
    )


@router.get(
    "/dashboard",
    response_model=DashboardStats,
    summary="Figures for the admin home screen",
)
def dashboard(db: DbSession, admin: AdminUser) -> DashboardStats:
    return DashboardStats(**admin_order_service.dashboard_stats(db))


@router.get(
    "/orders/counts",
    response_model=AdminOrderCounts,
    summary="Badge counts for the order queue tabs",
)
def order_counts(db: DbSession, admin: AdminUser) -> AdminOrderCounts:
    return AdminOrderCounts(**admin_order_service.queue_counts(db))


@router.get(
    "/orders",
    response_model=Page[AdminOrderSummary],
    summary="The order queue",
    description=(
        "Oldest first by delivery date, so nothing slips. Filter by status, "
        "search by order number, customer name, phone, pincode or email."
    ),
)
def list_orders(
    db: DbSession,
    admin: AdminUser,
    status: list[OrderStatus] | None = Query(None, description="Repeat for several statuses"),
    q: str | None = Query(None, max_length=100),
    delivery_date: date | None = Query(None),
    date_from: date | None = Query(None),
    date_to: date | None = Query(None),
    payment_method: PaymentMethod | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
) -> Page[AdminOrderSummary]:
    orders, total = admin_order_service.list_orders(
        db,
        statuses=status,
        q=q,
        delivery_date=delivery_date,
        date_from=date_from,
        date_to=date_to,
        payment_method=payment_method,
        page=page,
        page_size=page_size,
    )
    return Page.build(
        [_summary(order) for order in orders], page=page, page_size=page_size, total=total
    )


@router.get(
    "/orders/{order_number}",
    response_model=OrderDetail,
    summary="One order in full",
)
def get_order(order_number: str, db: DbSession, admin: AdminUser) -> OrderDetail:
    return to_detail(admin_order_service.get_order(db, order_number))


@router.post(
    "/orders/{order_number}/accept",
    response_model=OrderDetail,
    summary="Accept an order",
    responses={409: {"description": "Not payable yet, or already past acceptance"}},
    dependencies=[Depends(WRITE_RATE_LIMIT)],
)
def accept_order(
    order_number: str,
    payload: AcceptOrderRequest,
    db: DbSession,
    admin: AdminUser,
    ip: ClientIp,
    background_tasks: BackgroundTasks,
    deliver_email: EmailDelivererDep,
) -> OrderDetail:
    order, email = admin_order_service.accept_order(
        db, admin, order_number, note=payload.note, ip=ip
    )
    db.commit()
    db.refresh(order)
    notifications.dispatch(background_tasks, deliver_email, email)
    return to_detail(order)


@router.post(
    "/orders/{order_number}/reject",
    response_model=OrderDetail,
    summary="Decline an order",
    description=(
        "Puts the stock back and, for a prepaid order, starts a full refund. The "
        "reason is shown to the customer, so word it for them."
    ),
    dependencies=[Depends(WRITE_RATE_LIMIT)],
)
def reject_order(
    order_number: str,
    payload: RejectOrderRequest,
    db: DbSession,
    admin: AdminUser,
    ip: ClientIp,
    gateway: GatewayDep,
    background_tasks: BackgroundTasks,
    deliver_email: EmailDelivererDep,
) -> OrderDetail:
    order, email = admin_order_service.reject_order(
        db, admin, order_number, reason=payload.reason, ip=ip, gateway=gateway
    )
    db.commit()
    db.refresh(order)
    notifications.dispatch(background_tasks, deliver_email, email)
    return to_detail(order)


@router.post(
    "/orders/{order_number}/status",
    response_model=OrderDetail,
    summary="Move an order to its next status",
    description=(
        "Packed, out for delivery, delivered, failed delivery or cancelled. "
        "Invalid jumps are refused with 409. A delivered cash order is marked paid."
    ),
    responses={409: {"description": "That transition is not allowed"}},
    dependencies=[Depends(WRITE_RATE_LIMIT)],
)
def advance_status(
    order_number: str,
    payload: AdvanceStatusRequest,
    db: DbSession,
    admin: AdminUser,
    ip: ClientIp,
    gateway: GatewayDep,
    background_tasks: BackgroundTasks,
    deliver_email: EmailDelivererDep,
) -> OrderDetail:
    order, email = admin_order_service.advance_status(
        db,
        admin,
        order_number,
        to_status=payload.status,
        note=payload.note,
        ip=ip,
        gateway=gateway,
    )
    db.commit()
    db.refresh(order)
    notifications.dispatch(background_tasks, deliver_email, email)
    return to_detail(order)


@router.post(
    "/orders/{order_number}/refund",
    response_model=OrderDetail,
    summary="Refund a prepaid order",
    description="Refunds the full remaining amount unless an amount is given.",
    responses={409: {"description": "Nothing left to refund"}},
    dependencies=[Depends(WRITE_RATE_LIMIT)],
)
def refund_order(
    order_number: str,
    payload: RefundRequest,
    db: DbSession,
    admin: AdminUser,
    ip: ClientIp,
    gateway: GatewayDep,
) -> OrderDetail:
    order = admin_order_service.refund_order(
        db,
        admin,
        order_number,
        amount_paise=payload.amount_paise,
        reason=payload.reason,
        ip=ip,
        gateway=gateway,
    )
    db.commit()
    db.refresh(order)
    return to_detail(order)


@router.post(
    "/maintenance/expire-pending-payments",
    response_model=MessageResponse,
    summary="Release stock held by abandoned online payments",
    description=(
        "Intended for a scheduled call every few minutes. Cancels online orders "
        "that were never paid for and puts their stock back."
    ),
)
def expire_pending_payments(db: DbSession, admin: AdminUser) -> MessageResponse:
    expired = payment_service.expire_pending_payments(db)
    db.commit()
    return MessageResponse(
        message=f"{len(expired)} abandoned order(s) released.",
        detail=", ".join(expired) if expired else None,
    )
