"""Dev parity is never granted to a request a browser sent from another site.

Without an API key the backend grants full access to loopback clients
(``core.security.auth_dev_parity``). A page on any website the user opens can
make the browser POST to ``http://127.0.0.1:8000`` or ``:3000``: the request
arrives from loopback, so before 2026-12-20 it mutated state (CSRF), and a
DNS-rebound host name reached the same bypass. Browsers mark such requests
with ``Origin`` / ``Sec-Fetch-Site`` and a foreign ``Host``; non-browser local
clients (curl, scripts, TestClient) send none of these and keep dev parity.
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request

from core import security


def _req(client_host: str = "127.0.0.1", **headers: str) -> Request:
    raw = [(k.replace("_", "-").lower().encode(), v.encode()) for k, v in headers.items()]
    return Request({"type": "http", "method": "POST", "path": "/api/v1/ask",
                    "headers": raw, "client": (client_host, 51000), "query_string": b""})


@pytest.fixture
def no_flag(monkeypatch):
    monkeypatch.setattr(security, "_DEV_BYPASS_FLAG", False)
    monkeypatch.setattr(security, "API_KEY", "")
    monkeypatch.setattr(security, "IS_PRODUCTION", False)


def test_local_client_without_browser_headers_keeps_dev_parity(no_flag):
    assert security.auth_dev_parity(_req(host="127.0.0.1:8000"))
    assert security.auth_dev_parity(_req(host="localhost:8000"))


def test_own_frontend_through_the_proxy_keeps_dev_parity(no_flag):
    r = _req(host="127.0.0.1:8000", x_forwarded_host="127.0.0.1:3000",
             origin="http://127.0.0.1:3000", sec_fetch_site="same-origin")
    assert security.auth_dev_parity(r)
    assert security.auth_dev_parity(_req(origin="http://localhost:3000", host="localhost:3000"))


@pytest.mark.parametrize("headers", [
    {"origin": "https://evil.example", "host": "127.0.0.1:8000"},
    {"origin": "null", "host": "127.0.0.1:8000"},
    {"origin": "http://localhost:5173", "host": "127.0.0.1:8000"},
    {"sec_fetch_site": "cross-site", "host": "127.0.0.1:8000"},
    {"host": "rebind.evil.example:3000"},
    {"host": "127.0.0.1:8000", "x_forwarded_host": "rebind.evil.example:3000"},
])
def test_browser_cross_site_or_rebound_request_gets_no_dev_parity(no_flag, headers):
    assert not security.auth_dev_parity(_req(**headers))


def test_explicit_flag_does_not_reopen_cross_site_requests(monkeypatch):
    monkeypatch.setattr(security, "_DEV_BYPASS_FLAG", True)
    monkeypatch.setattr(security, "API_KEY", "")
    monkeypatch.setattr(security, "IS_PRODUCTION", False)
    assert security.auth_dev_parity(_req(client_host="10.0.0.5"))
    assert not security.auth_dev_parity(_req(client_host="10.0.0.5", origin="https://evil.example"))


def test_cross_site_post_is_refused_end_to_end():
    import main
    with TestClient(main.app) as c:
        bad = c.post("/api/v1/ask", json={"question": "ciao"},
                     headers={"Origin": "https://evil.example"})
        good = c.post("/api/v1/ask", json={"question": "ciao"})
    assert bad.status_code == 401, bad.text
    assert good.status_code == 200, good.text
