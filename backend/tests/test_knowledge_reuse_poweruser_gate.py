"""KR-8 regressione — gate poweruser sulle 2 POST /api/v1/knowledge-reuse/*.

Pattern consolidato (b19dddb1 / b8e28f20 / 2d3b95ba / f2178ef2 / 14192b2a):
Depends(require_poweruser) per-route. In dev-parity la dependency è il gate
autoritativo; in produzione /knowledge-reuse/ resta in POWER_ONLY_PREFIXES.
"""

import pytest
from fastapi.testclient import TestClient

import main
from core.auth import create_token


def _token(role: str) -> str:
    return create_token("admin_kr" if role == "poweruser" else "mario_kr", role)


ADMIN_KR_POSTS = [
    ("POST", "/api/v1/knowledge-reuse/decay",
     {"concept": "ci", "reason": "low_reuse"}, None),
    ("POST", "/api/v1/knowledge-reuse/relearn",
     {"source_id": "src", "concept": "ci", "max_units": 3}, None),
]

_IDS = [f"{m}{p}" for m, p, _, _ in ADMIN_KR_POSTS]


@pytest.mark.parametrize("method,path,body,params", ADMIN_KR_POSTS, ids=_IDS)
def test_kr_admin_denies_user(method, path, body, params):
    with TestClient(main.app) as c:
        resp = c.request(method, path, json=body, params=params,
                         headers={"Authorization": f"Bearer {_token('user')}"})
        assert resp.status_code == 403, f"utente base NON gated su {method} {path}: {resp.status_code}"


@pytest.mark.parametrize("method,path,body,params", ADMIN_KR_POSTS, ids=_IDS)
def test_kr_admin_allows_poweruser(method, path, body, params):
    with TestClient(main.app) as c:
        resp = c.request(method, path, json=body, params=params,
                         headers={"Authorization": f"Bearer {_token('poweruser')}"})
        assert resp.status_code not in (401, 403), (
            f"gate non superato da poweruser su {path}: {resp.status_code}"
        )


def test_kr_decay_no_token_denied():
    with TestClient(main.app) as c:
        resp = c.post("/api/v1/knowledge-reuse/decay",
                      json={"concept": "ci", "reason": "low_reuse"})
        assert resp.status_code == 401
