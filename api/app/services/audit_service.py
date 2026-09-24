"""Admin audit trail.

Every staff mutation is recorded with who did it, what changed, and the before and
after values. When a price looks wrong or an order was rejected, this is how the
shop finds out why.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logging import get_logger, get_request_id
from app.models import AdminAuditLog, User

logger = get_logger(__name__)

#: Fields never copied into the audit trail.
_REDACTED = {"password", "password_hash", "token", "secret"}


def snapshot(instance: Any, fields: list[str]) -> dict[str, Any]:
    """Pick a JSON-safe subset of an ORM object's current values."""
    result: dict[str, Any] = {}
    for field in fields:
        if field in _REDACTED:
            continue
        value = getattr(instance, field, None)
        if hasattr(value, "value"):        # an Enum
            value = value.value
        elif hasattr(value, "isoformat"):  # date / datetime
            value = value.isoformat()
        elif isinstance(value, dict | list) or value is None:
            pass
        elif not isinstance(value, str | int | float | bool):
            value = str(value)
        result[field] = value
    return result


def record(
    db: Session,
    actor: User | None,
    *,
    action: str,
    entity_type: str,
    entity_id: str | int | None = None,
    summary: str | None = None,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    ip_address: str | None = None,
) -> AdminAuditLog:
    """Write one audit entry. Called inside the same transaction as the change."""
    entry = AdminAuditLog(
        actor_user_id=actor.id if actor else None,
        actor_email=actor.email if actor else None,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        summary=summary,
        before=before,
        after=after,
        ip_address=ip_address,
        request_id=get_request_id(),
    )
    db.add(entry)
    db.flush()

    logger.info(
        "admin_action",
        extra={
            "action": action,
            "entity_type": entity_type,
            "entity_id": str(entity_id) if entity_id is not None else None,
            "actor_user_id": actor.id if actor else None,
        },
    )
    return entry


def diff(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """Only the keys whose values actually changed."""
    return {
        key: {"from": before.get(key), "to": after.get(key)}
        for key in set(before) | set(after)
        if before.get(key) != after.get(key)
    }


def list_entries(
    db: Session,
    *,
    entity_type: str | None = None,
    entity_id: str | None = None,
    page: int = 1,
    page_size: int = 50,
) -> list[AdminAuditLog]:
    stmt = select(AdminAuditLog)
    if entity_type:
        stmt = stmt.where(AdminAuditLog.entity_type == entity_type)
    if entity_id:
        stmt = stmt.where(AdminAuditLog.entity_id == str(entity_id))

    return list(
        db.scalars(
            stmt.order_by(AdminAuditLog.created_at.desc())
            .offset((max(page, 1) - 1) * page_size)
            .limit(page_size)
        ).all()
    )
