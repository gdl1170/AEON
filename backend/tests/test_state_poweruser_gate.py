"""ST-8 regressione — gate poweruser sulle 2 POST ADMIN /api/v1/{simulation/execute, reset}.

Pattern consolidato: Depends(require_poweruser) per-route. Solo le 2 route ADMIN
del modulo state (simulation/execute e reset); le AMBIGUO e le SELF-SERVICE
restano fuori scope. reset richiede confirm=true query; senza conferma -> 400
anche per poweruser (post-gate) => lo status passthrough nel test poweruser.
"""

import pytest
from fastapi.testclient import TestClient

import main
from core.auth import create_token


def _token(role: str) -> str:
    return create_token("admin_st" if role == "poweruser" else "mario_st", role)


ADMIN_ST_POSTS = [
    ("POST", "/api/v1/simulation/execute",
     {"hypothesis": "x", "context": None, "module": None, "proposed_change": None}, None),
    ("POST", "/api/v1/reset", None, {"confirm": "true"}),
]

_IDS = [f"{m}{p}" for m, p, _, _ in ADMIN_ST_POSTS]


@pytest.mark.parametrize("method,path,body,params", ADMIN_ST_POSTS, ids=_IDS)
def test_st_admin_denies_user(method, path, body, params):
    with TestClient(main.app) as c:
        resp = c.request(method, path, json=body, params=params,
                         headers={"Authorization": f"Bearer {_token('user')}"})
        assert resp.status_code == 403, f"utente base NON gated su {method} {path}: {resp.status_code}"


@pytest.mark.parametrize("method,path,body,params", ADMIN_ST_POSTS, ids=_IDS)
def test_st_admin_allows_poweruser(method, path, body, params):
    with TestClient(main.app) as c:
        resp = c.request(method, path, json=body, params=params,
                         headers={"Authorization": f"Bearer {_token('poweruser')}"})
        assert resp.status_code not in (401, 403), (
            f"gate non superato da poweruser su {path}: {resp.status_code}"
        )


def test_st_reset_no_token_denied():
    with TestClient(main.app) as c:
        resp = c.post("/api/v1/reset", params={"confirm": "true"})
        assert resp.status_code == 401
