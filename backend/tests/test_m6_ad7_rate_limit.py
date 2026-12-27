"""M6 — AD-7: stratified rate limiting model (S3).

Budgets (main.rate_limit_middleware): 60 mutating requests / 60s, keyed on the
authenticated principal — JWT ``sub`` (user:*), production API key
(apikey:*), else anonymous client IP (ip:*). X-Forwarded-For is ignored unless
AEON_TRUST_PROXY=1. Multi-worker deployments scale the per-process budget by
AEON_WORKERS so aggregate == configured budget. Only POST/PUT/DELETE/PATCH
under /api/ are rate-limited.
"""

import asyncio

import pytest
from fastapi.responses import JSONResponse

import main
from core.auth import create_token


@pytest.fixture(autouse=True)
def _reset_hits():
    main._rate_hits.clear()
    yield
    main._rate_hits.clear()


class _Req:
    def __init__(self, *, headers=None, host="1.2.3.4", method="POST", path="/api/v1/ask"):
        self.headers = headers or {}
        self.cookies = {}
        self.client = type("C", (), {"host": host})()
        self.method = method
        self.url = type("U", (), {"path": path})()


def test_rate_key_jwt_principal():
    token = create_token("mario", "user")
    key = main._rate_key(_Req(headers={"Authorization": f"Bearer {token}"}))
    assert key == "user:mario"


def test_rate_key_invalid_token_falls_back_to_ip():
    key = main._rate_key(_Req(headers={"Authorization": "Bearer not-a-jwt"}))
    assert key == "ip:1.2.3.4"


def test_rate_key_no_auth_uses_socket_ip():
    assert main._rate_key(_Req(host="9.9.9.9")) == "ip:9.9.9.9"


def test_rate_key_api_key_gets_own_bucket(monkeypatch):
    monkeypatch.setattr("main.api_key_identity", lambda r: "apikey:deadbeef0000")
    assert main._rate_key(_Req(headers={"X-API-Key": "sekret"})) == "apikey:deadbeef0000"


def test_xff_ignored_by_default(monkeypatch):
    monkeypatch.setattr(main, "_TRUST_PROXY", False)
    key = main._rate_key(_Req(headers={"x-forwarded-for": "203.0.113.9"}))
    assert key == "ip:1.2.3.4"


def test_xff_trusted_uses_last_hop(monkeypatch):
    monkeypatch.setattr(main, "_TRUST_PROXY", True)
    key = main._rate_key(_Req(headers={"x-forwarded-for": "203.0.113.9, 198.51.100.7"}))
    assert key == "ip:198.51.100.7"


def test_process_budget_scales_with_workers(monkeypatch):
    monkeypatch.setattr(main, "RATE_LIMIT", 60)
    monkeypatch.setattr(main, "ANON_IP_RATE_LIMIT", 30)
    monkeypatch.setattr(main, "_RATE_WORKERS", 4)
    assert main._process_budget(anon=False) == 15
    assert main._process_budget(anon=True) == 7


def test_anon_and_principal_buckets_are_independent(monkeypatch):
    monkeypatch.setattr(main, "RATE_LIMIT", 2)
    monkeypatch.setattr(main, "ANON_IP_RATE_LIMIT", 2)
    monkeypatch.setattr(main, "RATE_WINDOW", 60.0)
    monkeypatch.setattr(main, "_RATE_WORKERS", 1)

    async def call_next(request):
        return "ok"

    async def run():
        out = []
        for _ in range(3):
            out.append(await main.rate_limit_middleware(_Req(), call_next))
        return out

    r = asyncio.run(run())
    assert r[0] == "ok"
    assert r[1] == "ok"
    assert isinstance(r[2], JSONResponse) and r[2].status_code == 429


def test_read_paths_not_rate_limited(monkeypatch):
    monkeypatch.setattr(main, "RATE_LIMIT", 1)
    monkeypatch.setattr(main, "ANON_IP_RATE_LIMIT", 1)
    monkeypatch.setattr(main, "_RATE_WORKERS", 1)

    async def call_next(request):
        return "ok"

    async def run():
        return [await main.rate_limit_middleware(_Req(method="GET"), call_next)
                for _ in range(3)]

    r = asyncio.run(run())
    assert r == ["ok", "ok", "ok"]
