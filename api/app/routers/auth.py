"""Authentication endpoints.

Tokens are returned in the response body for the Android client, and the refresh
token is additionally set as an httpOnly cookie so the web app never has to keep
it in JavaScript-reachable storage.
"""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response, status

from app.core.config import settings
from app.core.deps import ClientIp, CurrentUser, DbSession, EmailDelivererDep, UserAgent
from app.core.errors import AuthenticationError
from app.core.logging import get_logger
from app.core.rate_limit import (
    LOGIN_RATE_LIMIT,
    PASSWORD_RESET_RATE_LIMIT,
    REFRESH_RATE_LIMIT,
    REGISTER_RATE_LIMIT,
)
from app.schemas.auth import (
    AccessTokenResponse,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    ResetPasswordRequest,
    TokenPair,
    UpdateProfileRequest,
    UserPublic,
)
from app.schemas.common import MessageResponse
from app.services import auth_service, notifications

logger = get_logger(__name__)

router = APIRouter(prefix="/auth", tags=["auth"])

REFRESH_COOKIE_NAME = "abhinav_refresh"
REFRESH_COOKIE_PATH = "/api/v1/auth"


def _set_refresh_cookie(response: Response, token: str) -> None:
    """Store the refresh token in an httpOnly cookie.

    In production the web app and API sit on different domains, so the cookie
    has to be SameSite=None (which requires Secure). On localhost both run on
    the same site, where Lax works and Secure would be rejected over http.
    """
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=token,
        httponly=True,
        secure=settings.is_production,
        samesite="none" if settings.is_production else "lax",
        max_age=settings.refresh_token_expire_days * 24 * 60 * 60,
        path=REFRESH_COOKIE_PATH,
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        path=REFRESH_COOKIE_PATH,
        httponly=True,
        secure=settings.is_production,
        samesite="none" if settings.is_production else "lax",
    )


def _resolve_refresh_token(request: Request, body: RefreshRequest | None) -> str:
    """Prefer an explicit body token (mobile), fall back to the cookie (web)."""
    if body is not None and body.refresh_token:
        return body.refresh_token
    cookie = request.cookies.get(REFRESH_COOKIE_NAME)
    if cookie:
        return cookie
    raise AuthenticationError(
        "No session found. Please sign in again.", code="missing_refresh_token"
    )


@router.post(
    "/register",
    response_model=TokenPair,
    status_code=status.HTTP_201_CREATED,
    summary="Create a customer account",
    responses={409: {"description": "Email already registered"}},
    dependencies=[Depends(REGISTER_RATE_LIMIT)],
)
def register(
    response: Response,
    payload: RegisterRequest,
    db: DbSession,
    ip: ClientIp,
    agent: UserAgent,
) -> TokenPair:
    user = auth_service.register_user(
        db,
        email=payload.email,
        password=payload.password,
        name=payload.name,
        phone=payload.phone,
    )
    access_token, refresh_token, expires_at = auth_service.create_token_pair(
        db, user, user_agent=agent, ip_address=ip
    )
    db.commit()

    _set_refresh_cookie(response, refresh_token)
    return TokenPair(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=auth_service.access_token_ttl_seconds(),
        expires_at=expires_at,
        user=UserPublic.model_validate(user),
    )


@router.post(
    "/login",
    response_model=TokenPair,
    summary="Sign in with email and password",
    responses={401: {"description": "Incorrect credentials or disabled account"}},
    dependencies=[Depends(LOGIN_RATE_LIMIT)],
)
def login(
    response: Response,
    payload: LoginRequest,
    db: DbSession,
    ip: ClientIp,
    agent: UserAgent,
) -> TokenPair:
    user = auth_service.authenticate_user(db, email=payload.email, password=payload.password)
    access_token, refresh_token, expires_at = auth_service.create_token_pair(
        db, user, user_agent=agent, ip_address=ip
    )
    db.commit()

    _set_refresh_cookie(response, refresh_token)
    logger.info("user_logged_in", extra={"user_id": user.id, "role": str(user.role)})
    return TokenPair(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=auth_service.access_token_ttl_seconds(),
        expires_at=expires_at,
        user=UserPublic.model_validate(user),
    )


@router.post(
    "/refresh",
    response_model=AccessTokenResponse,
    summary="Exchange a refresh token for a new access token",
    description=(
        "Refresh tokens are single use: each call returns a new one and revokes "
        "the old. Presenting an already-used token revokes every session for "
        "that account, since reuse indicates the token was stolen."
    ),
    dependencies=[Depends(REFRESH_RATE_LIMIT)],
)
def refresh(
    request: Request,
    response: Response,
    db: DbSession,
    ip: ClientIp,
    agent: UserAgent,
    payload: RefreshRequest | None = None,
) -> AccessTokenResponse:
    raw_token = _resolve_refresh_token(request, payload)
    try:
        _user, access_token, new_refresh, expires_at = auth_service.rotate_refresh_token(
            db, raw_token, user_agent=agent, ip_address=ip
        )
    except AuthenticationError:
        db.commit()  # persist any revocations made while detecting reuse
        _clear_refresh_cookie(response)
        raise
    db.commit()

    _set_refresh_cookie(response, new_refresh)
    return AccessTokenResponse(
        access_token=access_token,
        refresh_token=new_refresh,
        expires_in=auth_service.access_token_ttl_seconds(),
        expires_at=expires_at,
    )


@router.post("/logout", response_model=MessageResponse, summary="Sign out of this device")
def logout(
    request: Request,
    response: Response,
    db: DbSession,
    payload: RefreshRequest | None = None,
) -> MessageResponse:
    """Revoke the presented refresh token. Always succeeds, so a client can log
    out cleanly even with an already-invalid session."""
    token = (payload.refresh_token if payload else None) or request.cookies.get(
        REFRESH_COOKIE_NAME
    )
    if token:
        auth_service.revoke_refresh_token(db, token)
        db.commit()
    _clear_refresh_cookie(response)
    return MessageResponse(message="Signed out.")


@router.post(
    "/logout-all",
    response_model=MessageResponse,
    summary="Sign out of every device",
)
def logout_all(response: Response, db: DbSession, user: CurrentUser) -> MessageResponse:
    count = auth_service.revoke_all_user_tokens(db, user.id)
    db.commit()
    _clear_refresh_cookie(response)
    return MessageResponse(
        message="Signed out everywhere.", detail=f"{count} session(s) ended."
    )


@router.get("/me", response_model=UserPublic, summary="The signed-in user")
def me(user: CurrentUser) -> UserPublic:
    return UserPublic.model_validate(user)


@router.patch("/me", response_model=UserPublic, summary="Update name or phone number")
def update_me(
    payload: UpdateProfileRequest, db: DbSession, user: CurrentUser
) -> UserPublic:
    auth_service.update_profile(db, user, name=payload.name, phone=payload.phone)
    db.commit()
    return UserPublic.model_validate(user)


@router.post(
    "/change-password",
    response_model=MessageResponse,
    summary="Change password and end other sessions",
)
def change_password(
    response: Response,
    payload: ChangePasswordRequest,
    db: DbSession,
    user: CurrentUser,
    ip: ClientIp,
    agent: UserAgent,
) -> MessageResponse:
    auth_service.change_password(
        db,
        user,
        current_password=payload.current_password,
        new_password=payload.new_password,
    )
    # Changing the password revokes everything, including this device; hand back
    # a fresh session so the customer is not bounced to the login screen.
    new_refresh = auth_service.issue_refresh_token(db, user, user_agent=agent, ip_address=ip)
    db.commit()

    _set_refresh_cookie(response, new_refresh)
    return MessageResponse(
        message="Password changed.",
        detail="You have been signed out on your other devices.",
    )


@router.post(
    "/forgot-password",
    response_model=MessageResponse,
    summary="Email a password reset link",
    description=(
        "Always reports success, whether or not the address has an account, so "
        "this endpoint cannot be used to enumerate customers."
    ),
    dependencies=[Depends(PASSWORD_RESET_RATE_LIMIT)],
)
def forgot_password(
    payload: ForgotPasswordRequest,
    db: DbSession,
    background_tasks: BackgroundTasks,
    deliver_email: EmailDelivererDep,
) -> MessageResponse:
    result = auth_service.create_password_reset_token(db, payload.email)
    if result is not None:
        user, raw_token = result
        queued = notifications.send_password_reset(db, user, token=raw_token)
        db.commit()
        notifications.dispatch(background_tasks, deliver_email, queued)
        logger.info("password_reset_email_queued", extra={"user_id": user.id})

    return MessageResponse(
        message="If an account exists for that email, a reset link is on its way.",
        detail="The link is valid for one hour.",
    )


@router.post(
    "/reset-password",
    response_model=MessageResponse,
    summary="Set a new password using a reset token",
    dependencies=[Depends(PASSWORD_RESET_RATE_LIMIT)],
)
def reset_password(payload: ResetPasswordRequest, db: DbSession) -> MessageResponse:
    auth_service.reset_password(db, raw_token=payload.token, new_password=payload.new_password)
    db.commit()
    return MessageResponse(
        message="Password updated. You can now sign in.",
        detail="For safety, you have been signed out on all devices.",
    )
