"""MEM-8 regressione — gate poweruser sulle 14 POST /api/v1/memory/*.

Pattern consolidato (b19dddb1 / b8e28f20 / 2d3b95ba / f2178ef2 / 14192b2a /
a3d20699 / b31faf87 / 3153ba0f): Depends(require_poweruser) per-route. Tutte le
route memory usano query-params (non body JSON). In dev-parity la dependency è
il gate autoritativo; in produzione /memory/ resta in POWER_ONLY_PREFIXES.
"""

import pytest
from fastapi.testclient import TestClient

import main
from core.auth import create_token


def _token(role: str) -> str:
    return create_token("admin_mem" if role == "poweruser" else "mario_mem", role)


ADMIN_MEM_POSTS = [
    ("POST", "/api/v1/memory/store", {"content": "x"}),
    ("POST", "/api/v1/memory/reactivate", {"entry_id": "0", "reason": "test"}),
    ("POST", "/api/v1/memory/epistemic/store", {"content": "x"}),
    ("POST", "/api/v1/memory/epistemic/classify", {"content": "x"}),
    ("POST", "/api/v1/memory/context", {"entry_id": "0", "context": "c"}),
    ("POST", "/api/v1/memory/working/set", {"content": "x"}),
    ("POST", "/api/v1/memory/working/clear", {}),
    ("POST", "/api/v1/memory/validate", {"content": "x"}),
    ("POST", "/api/v1/memory/consolidate", {}),
    ("POST", "/api/v1/memory/forget", {}),
    ("POST", "/api/v1/memory/decay", {}),
    ("POST", "/api/v1/memory/conflicts/resolve", {"conflict_id": "c"}),
    ("POST", "/api/v1/memory/maturation/archive", {"entry_id": "0"}),
    ("POST", "/api/v1/memory/reactivation/candidate",
     {"entry_id": "0", "predicate": "p", "object": "o"}),
]

_IDS = [f"{m}{p}" for m, p, _ in ADMIN_MEM_POSTS]


@pytest.mark.parametrize("method,path,params", ADMIN_MEM_POSTS, ids=_IDS)
def test_mem_admin_denies_user(method, path, params):
    with TestClient(main.app) as c:
        resp = c.request(method, path, params=params,
                         headers={"Authorization": f"Bearer {_token('user')}"})
        assert resp.status_code == 403, f"utente base NON gated su {method} {path}: {resp.status_code}"


@pytest.mark.parametrize("method,path,params", ADMIN_MEM_POSTS, ids=_IDS)
def test_mem_admin_allows_poweruser(method, path, params):
    with TestClient(main.app) as c:
        resp = c.request(method, path, params=params,
                         headers={"Authorization": f"Bearer {_token('poweruser')}"})
        assert resp.status_code not in (401, 403), (
            f"gate non superato da poweruser su {path}: {resp.status_code}"
        )


def test_mem_working_clear_no_token_denied():
    with TestClient(main.app) as c:
        resp = c.post("/api/v1/memory/working/clear")
        assert resp.status_code == 401
