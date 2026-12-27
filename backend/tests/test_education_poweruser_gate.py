"""ED-8 regressione — gate poweruser sulle 9 POST /api/v1/education/*.

Pilota del rollout (Opzione 2): replico il pattern consolidato del gate
adaptive (commit b19dddb1, test_m6_ad8): dependency ``require_poweruser``
per-route. In dev-parity (API key vuota) il middleware POWER_ONLY_PREFIXES è
bypassato => il gate autoritativo è la dependency per-route; in produzione
/education/ resta comunque difeso dal middleware (defense-in-depth).

Le 9 route ADMIN del grid sono tutte POST. ``/education/cycle`` richiede un
goal esistente: il test la esercita creando prima un goal via API (stesso
utente poweruser) e poi lanciando il ciclo => handler 200 reale.
"""

import pytest
from fastapi.testclient import TestClient

import main
from core.auth import create_token


def _token(role: str) -> str:
    return create_token("admin_edu" if role == "poweruser" else "mario_edu", role)


ADMIN_EDUCATION_POSTS = [
    ("POST", "/api/v1/education/goal", {"domain": "test", "description": "x"}, None),
    ("POST", "/api/v1/education/task", {"topic": "t", "domain": "test", "strategy": "document_acquisition"}, None),
    ("POST", "/api/v1/education/evaluate", {"concept": "c"}, None),
    ("POST", "/api/v1/education/tutor", None, {"concept": "c"}),
    ("POST", "/api/v1/education/evolve", None, {"domain": "test"}),
    ("POST", "/api/v1/education/detect-gaps", None, None),
    ("POST", "/api/v1/education/generate-material", None, {"topic": "t", "domain": "test", "material_type": "exercise"}),
    ("POST", "/api/v1/education/record-error", None, {"concept": "c", "error": "e"}),
]

# ciclo a parte (dipendente da goal reale creato via API)
ADMIN_EDUCATION_CYCLE = ("POST", "/api/v1/education/cycle", None, {"goal_id": "__goal__"})


@pytest.mark.parametrize(
    "method,path,payload,params",
    ADMIN_EDUCATION_POSTS,
    ids=[f"{m}{p}" for m, p, _, _ in ADMIN_EDUCATION_POSTS],
)
def test_education_admin_post_denies_user(method, path, payload, params):
    with TestClient(main.app) as c:
        req = c.request(
            method, path, json=payload, params=params,
            headers={"Authorization": f"Bearer {_token('user')}"},
        )
        assert req.status_code == 403, (
            f"utente base NON gated su ADMIN {method} {path}: {req.status_code}"
        )


@pytest.mark.parametrize(
    "method,path,payload,params",
    ADMIN_EDUCATION_POSTS,
    ids=[f"{m}{p}" for m, p, _, _ in ADMIN_EDUCATION_POSTS],
)
def test_education_admin_post_allows_poweruser(method, path, payload, params):
    with TestClient(main.app) as c:
        req = c.request(
            method, path, json=payload, params=params,
            headers={"Authorization": f"Bearer {_token('poweruser')}"},
        )
        assert req.status_code == 200, (
            f"poweruser bloccato/fallito su ADMIN {method} {path}: {req.status_code}"
        )


def test_education_cycle_denies_user_and_works_for_poweruser():
    with TestClient(main.app) as c:
        h = {"Authorization": f"Bearer {_token('user')}"}
        assert (
            c.post("/api/v1/education/cycle", params={"goal_id": "g"},
                   headers=h).status_code == 403
        ), "cycle deve negare utente base"

        hp = {"Authorization": f"Bearer {_token('poweruser')}"}
        r = c.post(
            "/api/v1/education/goal",
            json={"domain": "test", "description": "ciclo"},
            headers=hp,
        )
        assert r.status_code == 200, r.text[:200]
        goal_id = r.json()["goal"]["goal_id"]
        resp = c.post(
            "/api/v1/education/cycle", params={"goal_id": goal_id}, headers=hp
        )
        assert resp.status_code == 200, (
            f"poweruser cycle fallito su goal reale: {resp.status_code} {resp.text[:200]}"
        )


def test_education_goal_no_token_denied():
    with TestClient(main.app) as c:
        resp = c.post("/api/v1/education/goal", json={"domain": "d", "description": "x"})
        assert resp.status_code == 401
