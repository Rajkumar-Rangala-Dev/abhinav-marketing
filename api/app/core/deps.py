"""Reusable FastAPI dependencies: database session and the current user."""

from __future__ import annotations

from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.errors import AuthenticationError, PermissionError_
from app.core.security import decode_access_token
from app.models import User, UserRole
from app.services import email_service
from app.services.geocoding import Geocoder, get_geocoder
from app.services.razorpay_gateway import PaymentGateway, get_gateway

# auto_error=False so a missing header raises our own JSON error shape rather
# than FastAPI's default {"detail": ...}.
bearer_scheme = HTTPBearer(auto_error=False, description="Bearer <access token>")

DbSession = Annotated[Session, Depends(get_db)]
BearerCredentials = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)]


def get_current_user(db: DbSession, credentials: BearerCredentials) -> User:
    """Resolve the signed-in user from the Authorization header."""
    if credentials is None or not credentials.credentials:
        raise AuthenticationError("Please sign in to continue.", code="not_authenticated")

    payload = decode_access_token(credentials.credentials)

    try:
        user_id = int(payload["sub"])
    except (KeyError, TypeError, ValueError):
        raise AuthenticationError("Malformed token.", code="invalid_token")

    user = db.get(User, user_id)
    if user is None:
        raise AuthenticationError("This account no longer exists.", code="user_not_found")
    if not user.is_active:
        raise AuthenticationError(
            "This account has been deactivated. Please contact the store.",
            code="account_disabled",
        )
    return user


def get_current_user_optional(db: DbSession, credentials: BearerCredentials) -> User | None:
    """Like `get_current_user`, but returns None instead of raising.

    Used by endpoints that behave differently for signed-in users without
    requiring a session, such as the catalog.
    """
    if credentials is None or not credentials.credentials:
        return None
    try:
        return get_current_user(db, credentials)
    except AuthenticationError:
        return None


def require_admin(user: Annotated[User, Depends(get_current_user)]) -> User:
    """Allow only staff accounts through."""
    if user.role != UserRole.ADMIN:
        raise PermissionError_(
            "This area is restricted to store staff.", code="admin_required"
        )
    return user


def geocoder_provider() -> Geocoder:
    """The configured geocoder. Overridden in tests with a scripted one."""
    return get_geocoder()


def gateway_provider() -> PaymentGateway:
    """The configured payment gateway. Overridden in tests with a fake."""
    return get_gateway()


def email_deliverer_provider() -> Callable[[int], None]:
    """Returns the function background tasks use to send a queued email.

    It must open its own session: FastAPI closes `get_db` before background tasks
    run, so the request's session is gone by then. Tests override this with one
    bound to the test session.
    """

    def deliver(email_log_id: int) -> None:
        email_service.deliver(email_log_id)

    return deliver


def client_ip(request: Request) -> str | None:
    """Best-effort client IP, honouring the first X-Forwarded-For entry.

    Only trustworthy behind a proxy we control, which is the deployment setup.
    """
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


def user_agent(request: Request) -> str | None:
    return request.headers.get("user-agent")


CurrentUser = Annotated[User, Depends(get_current_user)]
OptionalUser = Annotated[User | None, Depends(get_current_user_optional)]
AdminUser = Annotated[User, Depends(require_admin)]
ClientIp = Annotated[str | None, Depends(client_ip)]
UserAgent = Annotated[str | None, Depends(user_agent)]
GeocoderDep = Annotated[Geocoder, Depends(geocoder_provider)]
GatewayDep = Annotated[PaymentGateway, Depends(gateway_provider)]
EmailDelivererDep = Annotated[Callable[[int], None], Depends(email_deliverer_provider)]
