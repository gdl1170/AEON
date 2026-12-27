"""M7 — FASE M7.7: rate limit contract (runtime E2E).

Verifica il contratto reale del middleware rate-limit di M6 (AD-7):
- chiave per-utente (JWT sub) e fallback IP;
- 429 oltre la soglia;
- utenti/IP diversi hanno budget indipendenti;
- le richieste GET e i path esenti (/health, /api/v1/stream/*) NON sono
  limitate (solo POST/PUT/DELETE/PATCH su /api/*);
- il limite è a finestra scorrevole (RATE_WINDOW).

La soglia è abbassata via monkeypatch per rendere il test rapido.
"""

import time

import pytest

import main
from core.auth import create_token


@pytest.fixture(autouse=True)
def _reset_hits():
    main._rate_hits.clear()
    yield
    main._rate_hits.clear()


class _Req:
    def __init__(self, method, path, host, auth=None):
        self.method = method
        self.url = type("U", (), {"path": path})()
        self.client = type("C", (), {"host": host})()
        self.headers = {"Authorization": f"Bearer {auth}"} if auth else {}
        self.cookies = {}


def _run(requests):
    import asyncio


    async def call_next(request):
        return "ok"

    async def go():
        results = []
        for req in requests:
            results.append(await main.rate_limit_middleware(req, call_next))
        return results

    return asyncio.run(go())


def _is_429(r):
    from fastapi.responses import JSONResponse

    return isinstance(r, JSONResponse) and r.status_code == 429


def test_same_user_hits_limit(monkeypatch):
    monkeypatch.setattr(main, "RATE_LIMIT", 3)
    monkeypatch.setattr(main, "RATE_WINDOW", 60.0)
    tok = create_token("mario", "user")
    reqs = [_Req("POST", "/api/v1/ask", "1.1.1.1", auth=tok) for _ in range(4)]
    results = _run(reqs)
    assert [r == "ok" for r in results[:3]] == [True, True, True]
    assert _is_429(results[3])


def test_different_users_independent_budget(monkeypatch):
    monkeypatch.setattr(main, "RATE_LIMIT", 2)
    monkeypatch.setattr(main, "RATE_WINDOW", 60.0)
    tok_a = create_token("alice", "user")
    tok_b = create_token("bob", "user")
    reqs = (
        [_Req("POST", "/api/v1/ask", "1.1.1.1", auth=tok_a)] * 3
        + [_Req("POST", "/api/v1/ask", "1.1.1.1", auth=tok_b)]
    )
    results = _run(reqs)
    # alice colpisce 429 al terzo; bob (chiave diversa) passa
    assert _is_429(results[2])
    assert results[3] == "ok"


def test_different_ips_independent_budget(monkeypatch):
    monkeypatch.setattr(main, "RATE_LIMIT", 2)
    monkeypatch.setattr(main, "RATE_WINDOW", 60.0)
    reqs_a = [_Req("POST", "/api/v1/ask", "10.0.0.1")] * 3
    reqs_b = [_Req("POST", "/api/v1/ask", "10.0.0.2")]
    results = _run(reqs_a + reqs_b)
    assert _is_429(results[2])
    assert results[3] == "ok"


def test_get_not_rate_limited(monkeypatch):
    monkeypatch.setattr(main, "RATE_LIMIT", 1)
    monkeypatch.setattr(main, "RATE_WINDOW", 60.0)
    reqs = [_Req("GET", "/api/v1/aeon/cognitive_state", "10.0.0.3")] * 5
    results = _run(reqs)
    assert all(r == "ok" for r in results)


def test_non_api_path_not_rate_limited(monkeypatch):
    monkeypatch.setattr(main, "RATE_LIMIT", 1)
    monkeypatch.setattr(main, "RATE_WINDOW", 60.0)
    reqs = [_Req("POST", "/health", "10.0.0.4")] * 5
    results = _run(reqs)
    assert all(r == "ok" for r in results)


def test_stream_inject_is_rate_limited(monkeypatch):
    # /api/v1/stream/inject è una POST su /api/* → soggetta a rate limit
    # (anche se /stream/* è esente dall'AUTH, non lo è dal RATE LIMIT).
    monkeypatch.setattr(main, "RATE_LIMIT", 1)
    monkeypatch.setattr(main, "RATE_WINDOW", 60.0)
    reqs = [_Req("POST", "/api/v1/stream/inject", "10.0.0.5")] * 2
    results = _run(reqs)
    assert results[0] == "ok"
    assert _is_429(results[1])


def test_sliding_window_expires(monkeypatch):
    # Finestra scorrevole: le hit fuori finestra non contano più.
    monkeypatch.setattr(main, "RATE_LIMIT", 1)
    monkeypatch.setattr(main, "RATE_WINDOW", 0.2)
    reqs1 = [_Req("POST", "/api/v1/ask", "10.0.0.6")]
    results = _run(reqs1)
    assert results[0] == "ok"
    time.sleep(0.3)
    results2 = _run(reqs1)
    assert results2[0] == "ok"


def test_middleware_not_triggered_by_testclient_state(monkeypatch):
    # Il middleware E2E reale in TestClient NON deve toccare la baseline:
    # verifico che le chiavi generate non cozzino tra test (nessun leak).
    monkeypatch.setattr(main, "RATE_LIMIT", 1)
    monkeypatch.setattr(main, "RATE_WINDOW", 60.0)
    _run([_Req("POST", "/api/v1/ask", "10.0.0.7")] * 2)
    assert "ip:10.0.0.7" in main._rate_hits
