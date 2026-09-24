"""The rate limiter.

Limits are switched off for the rest of the suite so results never depend on
test ordering, so these tests build explicitly enabled limiters instead.
"""

from __future__ import annotations

import pytest
from fastapi import Depends, FastAPI, Request
from fastapi.testclient import TestClient

from app.core.errors import register_exception_handlers
from app.core.rate_limit import RateLimit, _identity, reset_rate_limits


@pytest.fixture(autouse=True)
def _clean_counters() -> None:
    reset_rate_limits()


def build_client(limit: RateLimit) -> TestClient:
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/limited", dependencies=[Depends(limit)])
    def limited() -> dict[str, bool]:
        return {"ok": True}

    return TestClient(app, raise_server_exceptions=False)


class TestWindow:
    def test_allows_requests_up_to_the_limit(self) -> None:
        client = build_client(RateLimit(times=3, seconds=60, scope="t1", enabled=True))

        for _ in range(3):
            assert client.get("/limited").status_code == 200

    def test_blocks_the_request_after_the_limit(self) -> None:
        client = build_client(RateLimit(times=3, seconds=60, scope="t2", enabled=True))
        for _ in range(3):
            client.get("/limited")

        response = client.get("/limited")

        assert response.status_code == 429
        assert response.json()["error"]["code"] == "rate_limited"

    def test_sets_retry_after_header(self) -> None:
        client = build_client(RateLimit(times=1, seconds=60, scope="t3", enabled=True))
        client.get("/limited")

        response = client.get("/limited")

        assert response.status_code == 429
        assert int(response.headers["Retry-After"]) > 0

    def test_window_slides(self, monkeypatch: pytest.MonkeyPatch) -> None:
        clock = {"now": 1000.0}
        monkeypatch.setattr("app.core.rate_limit.time.monotonic", lambda: clock["now"])
        client = build_client(RateLimit(times=2, seconds=60, scope="t4", enabled=True))

        assert client.get("/limited").status_code == 200
        assert client.get("/limited").status_code == 200
        assert client.get("/limited").status_code == 429

        clock["now"] += 61  # the earlier hits fall out of the window
        assert client.get("/limited").status_code == 200

    def test_disabled_limiter_never_blocks(self) -> None:
        client = build_client(RateLimit(times=1, seconds=60, scope="t5", enabled=False))

        for _ in range(5):
            assert client.get("/limited").status_code == 200

    def test_scopes_are_counted_separately(self) -> None:
        app = FastAPI()
        register_exception_handlers(app)

        @app.get("/a", dependencies=[Depends(RateLimit(1, 60, "scope_a", enabled=True))])
        def a() -> dict[str, str]:
            return {"route": "a"}

        @app.get("/b", dependencies=[Depends(RateLimit(1, 60, "scope_b", enabled=True))])
        def b() -> dict[str, str]:
            return {"route": "b"}

        client = TestClient(app, raise_server_exceptions=False)

        assert client.get("/a").status_code == 200
        assert client.get("/b").status_code == 200   # separate budget
        assert client.get("/a").status_code == 429


class TestIdentity:
    def _request(self, headers: dict[str, str]) -> Request:
        scope = {
            "type": "http",
            "method": "GET",
            "path": "/",
            "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()],
            "client": ("203.0.113.7", 1234),
            "query_string": b"",
        }
        return Request(scope)

    def test_uses_the_bearer_token_when_signed_in(self) -> None:
        identity = _identity(self._request({"authorization": "Bearer abc123"}))

        assert identity.startswith("token:")

    def test_falls_back_to_the_client_ip(self) -> None:
        assert _identity(self._request({})) == "ip:203.0.113.7"

    def test_honours_the_first_forwarded_for_entry(self) -> None:
        identity = _identity(
            self._request({"x-forwarded-for": "198.51.100.9, 203.0.113.7"})
        )

        assert identity == "ip:198.51.100.9"

    def test_two_users_on_one_ip_have_separate_budgets(self) -> None:
        client = build_client(RateLimit(times=1, seconds=60, scope="shared", enabled=True))

        first = client.get("/limited", headers={"Authorization": "Bearer token-one"})
        second = client.get("/limited", headers={"Authorization": "Bearer token-two"})

        assert first.status_code == 200
        assert second.status_code == 200
