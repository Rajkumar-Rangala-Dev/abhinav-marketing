"""Application configuration, loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment-driven settings.

    Values that the shop owner needs to change day to day (delivery fees, slots,
    minimum order) live in the database `settings` table instead, so they can be
    edited from the admin console without a redeploy.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ---- Runtime -----------------------------------------------------------
    environment: Literal["development", "test", "staging", "production"] = "development"
    debug: bool = False
    api_base_url: str = "http://localhost:8000"
    web_base_url: str = "http://localhost:3000"

    # ---- Database ----------------------------------------------------------
    database_url: str = (
        "postgresql+psycopg://abhinav:abhinav_dev_password@localhost:5433/abhinav_marketing"
    )
    db_pool_size: int = 5
    db_max_overflow: int = 10
    db_echo: bool = False

    # ---- Security ----------------------------------------------------------
    jwt_secret_key: str = "insecure-development-secret-change-me"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 30
    password_reset_token_expire_minutes: int = 60
    # Comma-separated in .env; use `cors_origin_list` for the parsed value.
    # Kept as a plain string because pydantic-settings JSON-decodes list fields
    # straight from the dotenv source, before any validator can normalise them.
    cors_origins: str = "http://localhost:3000"

    # ---- Store identity ----------------------------------------------------
    store_name: str = "Abhinav Marketing"
    store_email: str = "orders@abhinavmarketing.in"
    store_phone: str = "+91 90000 00000"

    # ---- Razorpay ----------------------------------------------------------
    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""
    razorpay_webhook_secret: str = ""

    # ---- Google Maps -------------------------------------------------------
    google_maps_api_key: str = ""

    # ---- Cloudinary --------------------------------------------------------
    cloudinary_cloud_name: str = ""
    cloudinary_api_key: str = ""
    cloudinary_api_secret: str = ""

    # ---- Email -------------------------------------------------------------
    email_backend: Literal["smtp", "console", "memory"] = "smtp"
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_use_tls: bool = False
    email_from: str = "orders@abhinavmarketing.in"
    email_from_name: str = "Abhinav Marketing"

    # ---- Seed data ---------------------------------------------------------
    seed_admin_email: str = "admin@abhinavmarketing.in"
    seed_admin_password: str = "Admin@12345"
    seed_admin_name: str = "Abhinav Admin"

    @field_validator("jwt_secret_key")
    @classmethod
    def _reject_default_secret_in_production(cls, value: str, info) -> str:
        if (
            info.data.get("environment") == "production"
            and value == "insecure-development-secret-change-me"
        ):
            raise ValueError("JWT_SECRET_KEY must be set to a strong value in production")
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        """Allowed browser origins, parsed from the comma-separated setting."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def razorpay_configured(self) -> bool:
        return bool(self.razorpay_key_id and self.razorpay_key_secret)

    @property
    def cloudinary_configured(self) -> bool:
        return bool(
            self.cloudinary_cloud_name and self.cloudinary_api_key and self.cloudinary_api_secret
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
