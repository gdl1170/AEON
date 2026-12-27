"""STR-8 regressione — gate poweruser sulla POST /api/v1/stream/inject.

Pattern consolidato: Depends(require_poweruser) per-route. Solo la route ADMIN
del modulo stream (inject di eventi di test sul live event bus).
"""

from fastapi.testclient import TestClient

import main
from core.auth import create_token


def _token(role: str) -> str:
    return create_token("admin_str" if role == "poweruser" else "mario_str", role)


def test_str_inject_denies_user():
    with TestClient(main.app) as c:
        resp = c.post("/api/v1/stream/inject",
                      headers={"Authorization": f"Bearer {_token('user')}"})
        assert resp.status_code == 403


def test_str_inject_allows_poweruser():
    with TestClient(main.app) as c:
        resp = c.post("/api/v1/stream/inject",
                      headers={"Authorization": f"Bearer {_token('poweruser')}"})
        assert resp.status_code not in (401, 403), f"gate non superato: {resp.status_code}"


def test_str_inject_no_token_denied():
    with TestClient(main.app) as c:
        resp = c.post("/api/v1/stream/inject")
        assert resp.status_code == 401
