"""FastAPI application factory for the Abhinav Marketing API."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.core.config import settings
from app.core.db import engine
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.core.middleware import RequestContextMiddleware, SecurityHeadersMiddleware

configure_logging(
    level="DEBUG" if settings.debug else "INFO",
    json_output=settings.environment != "development",
)
logger = get_logger(__name__)

API_PREFIX = "/api/v1"

DESCRIPTION = """
Order and delivery API for **Abhinav Marketing**, a fresh produce and dairy
delivery business serving a 20 km radius around Visakhapatnam.

This API is the single backend for the web storefront, the admin console, and
the Android app. Authenticate with `POST /api/v1/auth/login` and send the
returned access token as `Authorization: Bearer <token>`.
"""


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(
        "api_starting",
        extra={
            "environment": settings.environment,
            "razorpay_configured": settings.razorpay_configured,
            "maps_configured": bool(settings.google_maps_api_key),
            "cloudinary_configured": settings.cloudinary_configured,
        },
    )
    yield
    engine.dispose()
    logger.info("api_stopped")


def create_app() -> FastAPI:
    app = FastAPI(
        title="Abhinav Marketing API",
        description=DESCRIPTION,
        version="1.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
        contact={"name": settings.store_name, "email": settings.store_email},
    )

    # Order matters: request context outermost so every log line is correlated.
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
        max_age=600,
    )
    app.add_middleware(RequestContextMiddleware)

    register_exception_handlers(app)
    register_routers(app)

    @app.get("/health", tags=["system"], summary="Liveness probe")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "abhinav-marketing-api", "version": app.version}

    @app.get("/ready", tags=["system"], summary="Readiness probe (checks the database)")
    def ready() -> dict[str, str]:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"status": "ready", "database": "connected"}

    return app


def register_routers(app: FastAPI) -> None:
    """Attach feature routers. Kept separate so tests can build a bare app."""
    from app.routers import (
        addresses,
        admin_catalog,
        admin_orders,
        admin_reports,
        admin_settings,
        auth,
        cart,
        catalog,
        orders,
        payments,
        store,
        webhooks,
    )

    app.include_router(auth.router, prefix=API_PREFIX)
    app.include_router(store.router, prefix=API_PREFIX)
    app.include_router(catalog.router, prefix=API_PREFIX)
    app.include_router(addresses.router, prefix=API_PREFIX)
    app.include_router(cart.router, prefix=API_PREFIX)
    app.include_router(orders.router, prefix=API_PREFIX)
    app.include_router(payments.router, prefix=API_PREFIX)
    app.include_router(webhooks.router, prefix=API_PREFIX)
    app.include_router(admin_catalog.router, prefix=API_PREFIX)
    app.include_router(admin_orders.router, prefix=API_PREFIX)
    app.include_router(admin_settings.router, prefix=API_PREFIX)
    app.include_router(admin_reports.router, prefix=API_PREFIX)


app = create_app()
