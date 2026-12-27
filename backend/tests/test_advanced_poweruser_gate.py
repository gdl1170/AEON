"""ADV-8 regressione — gate poweruser sulle 5 POST ADMIN /api/v1/simulation/*.

Pattern consolidato: Depends(require_poweruser) per-route. Solo le 5 route ADMIN
del modulo advanced (simulation/*). Le AMBIGUO (reasoning/attention) e le
SELF-SERVICE (meta-cognition/observe, goals/*) restano fuori scope.
"""

import pytest
from fastapi.testclient import TestClient

import main
from core.auth import create_token


def _token(role: str) -> str:
    return create_token("admin_adv" if role == "poweruser" else "mario_adv", role)


ADMIN_ADV_POSTS = [
    ("POST", "/api/v1/simulation/procedure/p1", None, None),
    ("POST", "/api/v1/simulation/predictive", None, {"query": "x"}),
    ("POST", "/api/v1/simulation/what-if",
     {"scenario": "s", "changes": {}}, None),
    ("POST", "/api/v1/simulation/counterfactual",
     {"antecedent": "a", "antecedent_fact": "f", "consequent": "c"}, None),
    ("POST", "/api/v1/simulation/accuracy",
     {"simulation_id": "s1", "actual_outcome": "o", "success": True}, None),
]

_IDS = [f"{m}{p}" for m, p, _, _ in ADMIN_ADV_POSTS]


@pytest.mark.parametrize("method,path,body,params", ADMIN_ADV_POSTS, ids=_IDS)
def test_adv_admin_denies_user(method, path, body, params):
    with TestClient(main.app) as c:
        resp = c.request(method, path, json=body, params=params,
                         headers={"Authorization": f"Bearer {_token('user')}"})
        assert resp.status_code == 403, f"utente base NON gated su {method} {path}: {resp.status_code}"


@pytest.mark.parametrize("method,path,body,params", ADMIN_ADV_POSTS, ids=_IDS)
def test_adv_admin_allows_poweruser(method, path, body, params):
    with TestClient(main.app) as c:
        resp = c.request(method, path, json=body, params=params,
                         headers={"Authorization": f"Bearer {_token('poweruser')}"})
        assert resp.status_code not in (401, 403), (
            f"gate non superato da poweruser su {path}: {resp.status_code}"
        )


def test_adv_accuracy_no_token_denied():
    with TestClient(main.app) as c:
        resp = c.post("/api/v1/simulation/accuracy",
                      json={"simulation_id": "s1", "actual_outcome": "o", "success": True})
        assert resp.status_code == 401
