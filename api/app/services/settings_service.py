"""Access to the single-row store settings."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import StoreSettings

SETTINGS_ID = 1


def get_store_settings(db: Session) -> StoreSettings:
    """The store's operational settings, creating defaults on first use.

    Every caller goes through here, so a fresh database (or a deployment where
    the seed has not run yet) still behaves sensibly instead of raising.
    """
    store = db.get(StoreSettings, SETTINGS_ID)
    if store is None:
        store = StoreSettings(id=SETTINGS_ID)
        db.add(store)
        db.flush()
    return store
