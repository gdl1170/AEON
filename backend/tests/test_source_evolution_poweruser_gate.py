"""SEV-8 regressione — gate poweruser sulle 5 POST /api/v1/source-evolution/*.

Pattern consolidato (b19dddb1 / b8e28f20 / 2d3b95ba / f2178ef2 / 14192b2a /
a3d20699 / b31faf87): Depends(require_poweruser) per-route. In dev-parity la
dependency è il gate autoritativo; in produzione /source-evolution/ resta in
POWER_ONLY_PREFIXES.
"""

import pytest
from fastapi.testclient import TestClient

import main
from core.auth import create_token


def _token(role: str) -> str:
    return create_token("admin_sev" if role == "poweruser" else "mario_sev", role)


ADMIN_SEV_POSTS = [
    ("POST", "/api/v1/source-evolution/segments/s/seg/reprocess",
     {"max_units": None, "reason": "trigger:reprocess", "trigger": "manual"}, None),
    ("POST", "/api/v1/source-evolution/sources/nope/reprocess",
     {"max_units": None, "reason": "trigger:reprocess", "trigger": "manual"}, None),
    ("POST", "/api/v1/source-evolution/evaluate",
     {"demand_topics": None, "context_concepts": None, "scheduled_interval": None,
      "budget_units": None, "weights": None, "demand": 0.0}, None),
    ("POST", "/api/v1/source-evolution/question-reprocess",
     {"question": "che cos'è x", "max_units": 2}, None),
    ("POST", "/api/v1/source-evolution/sources/nope/reflect",
     {"max_units": 2}, None),
]

_IDS = [f"{m}{p}" for m, p, _, _ in ADMIN_SEV_POSTS]


@pytest.mark.parametrize("method,path,body,params", ADMIN_SEV_POSTS, ids=_IDS)
def test_sev_admin_denies_user(method, path, body, params):
    with TestClient(main.app) as c:
        resp = c.request(method, path, json=body, params=params,
                         headers={"Authorization": f"Bearer {_token('user')}"})
        assert resp.status_code == 403, f"utente base NON gated su {method} {path}: {resp.status_code}"


@pytest.mark.parametrize("method,path,body,params", ADMIN_SEV_POSTS, ids=_IDS)
def test_sev_admin_allows_poweruser(method, path, body, params):
    with TestClient(main.app) as c:
        resp = c.request(method, path, json=body, params=params,
                         headers={"Authorization": f"Bearer {_token('poweruser')}"})
        assert resp.status_code not in (401, 403), (
            f"gate non superato da poweruser su {path}: {resp.status_code}"
        )


def test_sev_evaluate_no_token_denied():
    with TestClient(main.app) as c:
        resp = c.post("/api/v1/source-evolution/evaluate", json={"demand": 0.0})
        assert resp.status_code == 401
