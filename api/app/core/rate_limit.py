"""Request rate limiting.

Implemented as a FastAPI dependency rather than a decorator: a decorator that
wraps the endpoint function hides its signature from FastAPI, which then treats
every injected dependency as a missing request field.

Counters live in this process. That is the right trade for a single API
instance; if the service is ever scaled to several workers, swap `_HITS` for a
Redis sorted set so the window is shared.

This module deliberately avoids `from __future__ import annotations`. FastAPI
resolves a dependency's annotations through the callable's `__globals__`, which
a class *instance* does not have, so a stringified `Request` annotation would go
unresolved and be treated as a query parameter.
"""

import time
from collections import OrderedDict, deque
from dataclasses import dataclass

from fastapi import HTTPException, Request, status

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

#: scope+identity -> timestamps of recent hits. Bounded to keep memory flat
#: even under a spray of unique IPs.
_MAX_TRACKED_KEYS = 20_000
_HITS: OrderedDict[str, deque[float]] = OrderedDict()


def _identity(request: Request) -> str:
    """Identify the caller: the session token when present, otherwise the IP.

    Keying on the token means one customer on a shared office or mobile network
    cannot exhaust another's allowance.
    """
    auth_header = request.headers.get("authorization", "")
    if auth_header.lower().startswith("bearer "):
        # A slice of the token is enough to be unique and is never logged.
        return f"token:{auth_header[7:][:40]}"

    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return f"ip:{forwarded.split(',')[0].strip()}"
    return f"ip:{request.client.host if request.client else 'unknown'}"


def reset_rate_limits() -> None:
    """Clear all counters. Used by tests."""
    _HITS.clear()


@dataclass(frozen=True)
class RateLimit:
    """Allow `times` requests per `seconds` for a given scope.

    Usage:

        @router.post("/login", dependencies=[Depends(LOGIN_RATE_LIMIT)])
    """

    times: int
    seconds: int
    scope: str
    enabled: bool | None = None

    @property
    def _active(self) -> bool:
        if self.enabled is not None:
            return self.enabled
        # Disabled under pytest so results never depend on test ordering; the
        # limiter itself is covered by its own tests with enabled=True.
        return settings.environment != "test"

    def __call__(self, request: Request) -> None:
        if not self._active:
            return

        key = f"{self.scope}:{_identity(request)}"
        now = time.monotonic()
        window_start = now - self.seconds

        hits = _HITS.get(key)
        if hits is None:
            hits = deque()
            _HITS[key] = hits
            if len(_HITS) > _MAX_TRACKED_KEYS:
                _HITS.popitem(last=False)  # evict the least recently created
        _HITS.move_to_end(key)

        while hits and hits[0] <= window_start:
            hits.popleft()

        if len(hits) >= self.times:
            retry_after = max(1, int(self.seconds - (now - hits[0])) + 1)
            logger.warning(
                "rate_limit_exceeded",
                extra={"scope": self.scope, "path": request.url.path, "limit": self.times},
            )
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=(
                    "Too many attempts. Please wait "
                    f"{retry_after} second{'s' if retry_after != 1 else ''} and try again."
                ),
                headers={"Retry-After": str(retry_after)},
            )

        hits.append(now)


# Endpoints worth brute-forcing get their own tighter allowance.
LOGIN_RATE_LIMIT = RateLimit(times=10, seconds=60, scope="login")
REGISTER_RATE_LIMIT = RateLimit(times=5, seconds=60, scope="register")
REFRESH_RATE_LIMIT = RateLimit(times=60, seconds=60, scope="refresh")
PASSWORD_RESET_RATE_LIMIT = RateLimit(times=5, seconds=3600, scope="password_reset")
CHECKOUT_RATE_LIMIT = RateLimit(times=20, seconds=60, scope="checkout")
PAYMENT_RATE_LIMIT = RateLimit(times=30, seconds=60, scope="payment")
WRITE_RATE_LIMIT = RateLimit(times=120, seconds=60, scope="write")
