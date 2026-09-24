"""Outbound email: rendering, delivery backends and a durable log.

Sending is split in two on purpose. `queue_email` writes an `EmailLog` row inside
the request's transaction, so an order and its confirmation are decided together.
`deliver` then runs in the background with its own session and talks to SMTP, so a
slow or dead mail server can never fail a checkout.
"""

from __future__ import annotations

import re
import smtplib
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import formataddr
from pathlib import Path
from typing import Any, Protocol

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import SessionLocal
from app.core.logging import get_logger
from app.core.money import format_inr
from app.models import EmailLog

logger = get_logger(__name__)

TEMPLATE_DIR = Path(__file__).resolve().parent.parent / "templates" / "email"

MAX_ATTEMPTS = 3


# --- Rendering -------------------------------------------------------------


def _build_environment() -> Environment:
    env = Environment(
        loader=FileSystemLoader(str(TEMPLATE_DIR)),
        autoescape=select_autoescape(["html", "xml"]),
        undefined=StrictUndefined,  # a missing variable should fail loudly in tests
        trim_blocks=True,
        lstrip_blocks=True,
    )
    # Money is always paise; templates must never do their own arithmetic.
    env.filters["inr"] = format_inr
    return env


_env = _build_environment()


@dataclass
class RenderedEmail:
    subject: str
    html: str
    text: str


def render(template: str, context: dict[str, Any]) -> RenderedEmail:
    """Render the HTML and plain-text parts of an email.

    A text alternative is not optional: some Indian mail clients and most spam
    filters treat HTML-only mail with suspicion.
    """
    full_context = {
        "store_name": settings.store_name,
        "store_phone": settings.store_phone,
        "store_email": settings.store_email,
        "web_base_url": settings.web_base_url,
        **context,
    }

    subject = _env.get_template(f"{template}.subject.j2").render(**full_context).strip()
    html = _env.get_template(f"{template}.html.j2").render(**full_context)

    try:
        text = _env.get_template(f"{template}.txt.j2").render(**full_context)
    except Exception:  # noqa: BLE001 - fall back rather than fail to send
        text = html_to_text(html)

    return RenderedEmail(subject=subject, html=html, text=text.strip())


def html_to_text(html: str) -> str:
    """Crude but readable fallback when a template has no text version."""
    without_style = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", html, flags=re.S | re.I)
    with_breaks = re.sub(r"<(br|/p|/div|/tr|/h[1-6])[^>]*>", "\n", without_style, flags=re.I)
    stripped = re.sub(r"<[^>]+>", "", with_breaks)
    collapsed = re.sub(r"\n{3,}", "\n\n", stripped)
    return "\n".join(line.strip() for line in collapsed.splitlines()).strip()


# --- Backends --------------------------------------------------------------


class EmailBackend(Protocol):
    def send(self, *, to: str, rendered: RenderedEmail) -> None: ...


@dataclass
class SentEmail:
    to: str
    subject: str
    html: str
    text: str


@dataclass
class MemoryBackend:
    """Collects messages instead of sending. Used by tests."""

    outbox: list[SentEmail] = field(default_factory=list)

    def send(self, *, to: str, rendered: RenderedEmail) -> None:
        self.outbox.append(
            SentEmail(to=to, subject=rendered.subject, html=rendered.html, text=rendered.text)
        )

    def clear(self) -> None:
        self.outbox.clear()

    def last(self) -> SentEmail | None:
        return self.outbox[-1] if self.outbox else None

    def to(self, address: str) -> list[SentEmail]:
        return [email for email in self.outbox if email.to == address]


class ConsoleBackend:
    """Prints the email. Handy when running without MailHog."""

    def send(self, *, to: str, rendered: RenderedEmail) -> None:
        print(f"\n--- email to {to} ---\nSubject: {rendered.subject}\n\n{rendered.text}\n---\n")


class SmtpBackend:
    """Plain SMTP. Points at MailHog in development and a real relay in production."""

    def __init__(
        self,
        host: str,
        port: int,
        *,
        username: str = "",
        password: str = "",
        use_tls: bool = False,
        timeout: float = 10.0,
    ) -> None:
        self._host = host
        self._port = port
        self._username = username
        self._password = password
        self._use_tls = use_tls
        self._timeout = timeout

    def send(self, *, to: str, rendered: RenderedEmail) -> None:
        message = EmailMessage()
        message["Subject"] = rendered.subject
        message["From"] = formataddr((settings.email_from_name, settings.email_from))
        message["To"] = to
        message.set_content(rendered.text)
        message.add_alternative(rendered.html, subtype="html")

        with smtplib.SMTP(self._host, self._port, timeout=self._timeout) as smtp:
            if self._use_tls:
                smtp.starttls()
            if self._username:
                smtp.login(self._username, self._password)
            smtp.send_message(message)


#: The process-wide backend. Tests swap this for a MemoryBackend.
_backend: EmailBackend | None = None


def get_backend() -> EmailBackend:
    global _backend
    if _backend is None:
        _backend = _build_backend()
    return _backend


def set_backend(backend: EmailBackend | None) -> None:
    """Override the backend. Passing None restores the configured one."""
    global _backend
    _backend = backend


def _build_backend() -> EmailBackend:
    if settings.email_backend == "memory":
        return MemoryBackend()
    if settings.email_backend == "console":
        return ConsoleBackend()
    return SmtpBackend(
        settings.smtp_host,
        settings.smtp_port,
        username=settings.smtp_username,
        password=settings.smtp_password,
        use_tls=settings.smtp_use_tls,
    )


# --- Queue and delivery ----------------------------------------------------


def queue_email(
    db: Session,
    *,
    to: str,
    template: str,
    context: dict[str, Any],
    order_id: int | None = None,
    idempotency_key: str | None = None,
) -> EmailLog | None:
    """Record the intent to send. Returns None when it is a duplicate.

    `idempotency_key` is what stops a retried webhook sending a second "order
    confirmed" email.
    """
    rendered = render(template, context)

    # Cheap pre-check, so the common duplicate never even attempts an insert.
    if idempotency_key is not None:
        already = db.scalar(
            select(EmailLog.id).where(EmailLog.idempotency_key == idempotency_key)
        )
        if already is not None:
            logger.info(
                "email_suppressed_duplicate",
                extra={"template": template, "idempotency_key": idempotency_key},
            )
            return None

    # INSERT ... ON CONFLICT DO NOTHING closes the race between two concurrent
    # requests without raising. The alternative, catching IntegrityError and
    # calling db.rollback(), would throw away the caller's whole transaction:
    # suppressing a duplicate email would silently undo the order status change
    # that triggered it.
    stmt = (
        pg_insert(EmailLog)
        .values(
            to_email=to,
            subject=rendered.subject,
            template=template,
            order_id=order_id,
            status="pending",
            attempts=0,
            idempotency_key=idempotency_key,
            context=context,
        )
        .on_conflict_do_nothing(index_elements=[EmailLog.idempotency_key])
        .returning(EmailLog.id)
    )

    new_id = db.scalar(stmt)
    if new_id is None:
        logger.info(
            "email_suppressed_duplicate_race",
            extra={"template": template, "idempotency_key": idempotency_key},
        )
        return None

    return db.get(EmailLog, new_id)


def deliver(
    email_log_id: int, *, session_factory=SessionLocal, session: Session | None = None
) -> bool:
    """Send a queued email. Safe to call from a background task.

    The body is re-rendered from the context stored on the row, so delivery works
    from any process and a retry needs nothing but the row. Failures are recorded
    and never raised at the caller: a bounced confirmation must not look like a
    failed order.

    Pass `session` to reuse an existing one (tests do); otherwise a fresh session
    is opened and closed, which is what a background task needs.
    """
    if session is not None:
        return _deliver(session, email_log_id)

    with session_factory() as db:
        return _deliver(db, email_log_id)


def _deliver(db: Session, email_log_id: int) -> bool:
    """Render and send one queued email, recording the outcome on its row."""
    log = db.get(EmailLog, email_log_id)
    if log is None:
        logger.warning("email_log_missing", extra={"email_log_id": email_log_id})
        return False
    if log.status == "sent":
        return True

    log.attempts += 1

    try:
        rendered = render(log.template, log.context or {})
        get_backend().send(to=log.to_email, rendered=rendered)
    except Exception as exc:  # noqa: BLE001 - logged, never propagated
        log.status = "failed" if log.attempts >= MAX_ATTEMPTS else "pending"
        log.error = str(exc)[:2000]
        db.commit()
        logger.error(
            "email_send_failed",
            extra={
                "email_log_id": email_log_id,
                "template": log.template,
                "attempts": log.attempts,
                "error": str(exc),
            },
        )
        return False

    log.status = "sent"
    log.sent_at = datetime.now(timezone.utc)
    log.error = None
    db.commit()

    logger.info(
        "email_sent",
        extra={
            "email_log_id": email_log_id,
            "template": log.template,
            "to": log.to_email,
        },
    )
    return True


def retry_pending(db: Session, *, limit: int = 50) -> int:
    """Re-attempt emails that failed but have attempts left. Returns how many sent."""
    candidates = db.scalars(
        select(EmailLog.id)
        .where(
            EmailLog.status == "pending",
            EmailLog.attempts > 0,
            EmailLog.attempts < MAX_ATTEMPTS,
        )
        .limit(limit)
    ).all()

    return sum(1 for log_id in candidates if deliver(log_id, session=db))
