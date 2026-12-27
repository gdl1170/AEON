"""SC-8 regressione — gate poweruser sulle 4 POST /api/v1/source-continuum/*.

Pattern consolidato (b19dddb1 / b8e28f20 / 2d3b95ba / f2178ef2 / 14192b2a /
a3d20699): Depends(require_poweruser) per-route. In dev-parity la dependency è
il gate autoritativo; in produzione /source-continuum/ resta in
POWER_ONLY_PREFIXES (middleware defense-in-depth).
"""

import pytest
from fastapi.testclient import TestClient

import main
from core.auth import create_token


def _token(role: str) -> str:
    return create_token("admin_sc" if role == "poweruser" else "mario_sc", role)


ADMIN_SC_POSTS = [
    ("POST", "/api/v1/source-continuum/register",
     {"content": "x", "origin": "", "source_type": "document"}, None),
    ("POST", "/api/v1/source-continuum/sources/nope/process",
     {"max_units": None, "reason": "initial_acquisition"}, None),
    ("POST", "/api/v1/source-continuum/revisit",
     {"source_id": None, "max_units": None, "context_concepts": None, "reason": "revisit"}, None),
    ("POST", "/api/v1/source-continuum/self-train",
     {"max_units": None, "context_concepts": None}, None),
]

_IDS = [f"{m}{p}" for m, p, _, _ in ADMIN_SC_POSTS]


@pytest.mark.parametrize("method,path,body,params", ADMIN_SC_POSTS, ids=_IDS)
def test_sc_admin_denies_user(method, path, body, params):
    with TestClient(main.app) as c:
        resp = c.request(method, path, json=body, params=params,
                         headers={"Authorization": f"Bearer {_token('user')}"})
        assert resp.status_code == 403, f"utente base NON gated su {method} {path}: {resp.status_code}"


@pytest.mark.parametrize("method,path,body,params", ADMIN_SC_POSTS, ids=_IDS)
def test_sc_admin_allows_poweruser(method, path, body, params):
    with TestClient(main.app) as c:
        resp = c.request(method, path, json=body, params=params,
                         headers={"Authorization": f"Bearer {_token('poweruser')}"})
        assert resp.status_code not in (401, 403), (
            f"gate non superato da poweruser su {path}: {resp.status_code}"
        )


def test_sc_register_no_token_denied():
    with TestClient(main.app) as c:
        resp = c.post("/api/v1/source-continuum/register",
                      json={"content": "x", "source_type": "document"})
        assert resp.status_code == 401
