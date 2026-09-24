"""Provider webhooks.

Razorpay is the authority on whether money moved: a customer can close the tab
before the browser confirms, and the webhook still tells us the truth. It retries
until it receives a 2xx, so handling is idempotent and we answer 200 for anything
we have already seen.
"""

from __future__ import annotations

import json

from fastapi import APIRouter, BackgroundTasks, Header, Request, status

from app.core.deps import DbSession, EmailDelivererDep, GatewayDep
from app.core.errors import ValidationError
from app.core.logging import get_logger
from app.schemas.common import AppModel
from app.services import payment_service

logger = get_logger(__name__)

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


class WebhookAck(AppModel):
    status: str


@router.post(
    "/razorpay",
    response_model=WebhookAck,
    status_code=status.HTTP_200_OK,
    summary="Razorpay webhook endpoint",
    description=(
        "Configure this URL in the Razorpay dashboard for the payment.captured, "
        "payment.failed, order.paid, refund.processed and refund.failed events, "
        "with the same secret as RAZORPAY_WEBHOOK_SECRET."
    ),
    responses={
        400: {"description": "Malformed body"},
        422: {"description": "Signature verification failed"},
    },
)
async def razorpay_webhook(
    request: Request,
    db: DbSession,
    gateway: GatewayDep,
    background_tasks: BackgroundTasks,
    deliver_email: EmailDelivererDep,
    x_razorpay_signature: str = Header(default="", alias="X-Razorpay-Signature"),
) -> WebhookAck:
    # The signature covers the exact bytes sent, so verify before parsing.
    body = await request.body()

    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        logger.warning("webhook_body_not_json")
        raise ValidationError("Malformed webhook body.", code="invalid_webhook_body")

    if not isinstance(payload, dict):
        raise ValidationError("Malformed webhook body.", code="invalid_webhook_body")

    result = payment_service.handle_webhook(
        db,
        body=body,
        signature=x_razorpay_signature,
        payload=payload,
        gateway=gateway,
    )
    db.commit()

    # Emails are dispatched only after the commit, so the background task can
    # always find the row it is meant to send.
    for email_log_id in result.email_log_ids:
        background_tasks.add_task(deliver_email, email_log_id)

    logger.info(
        "webhook_handled",
        extra={"event_type": payload.get("event"), "outcome": result.outcome},
    )
    return WebhookAck(status=result.outcome)
