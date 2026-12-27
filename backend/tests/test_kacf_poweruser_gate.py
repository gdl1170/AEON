"""KACF-8 regressione — gate poweruser sulle 15 POST /api/v1/kacf/*.

Pattern consolidato (b19dddb1 / b8e28f20): Depends(require_poweruser) per-route.
In dev-parity la dependency è il gate autoritativo; in produzione il prefisso
/kacf/ resta in POWER_ONLY_PREFIXES (middleware = defense-in-depth).

Le 15 route POST (grid ADMIN): acquire, acquire-file, acquire-structured,
acquire-web, acquire-simulation, validate, consolidate, pipeline, reflect,
forget, learn, propose-capabilities, implement-capability, cycle, record-interaction.

Note particolari per il rollout:
- validate: con item_id inesistente l'handler ritorna 404 dopo il gate (post-
  gate status accettato 200/404/503, 404 è il legittimo handler behavior).
- route con body generico Dict (acquire-structured): il payload JSON è passato
  direttamente come Dict senza modello Pydantic.
- nessuna route ha iniezione DI particolare: pattern base trasferibile 1:1.
"""

import pytest
from fastapi.testclient import TestClient

import main
from core.auth import create_token


def _token(role: str) -> str:
    return create_token("admin_kacf" if role == "poweruser" else "mario_kacf", role)


# (method, path, json_body, query_params)
ADMIN_KACF_POSTS = [
    ("POST", "/api/v1/kacf/acquire",             {"content": "test", "source_type": "doc", "source_location": ""}, None),
    ("POST", "/api/v1/kacf/acquire-file",         {"file_id": "nope"}, None),
    ("POST", "/api/v1/kacf/acquire-structured",   {"key": "val"}, None),
    ("POST", "/api/v1/kacf/acquire-web",          None, {"content": "c", "url": "http://x", "confidence": 0.5}),
    ("POST", "/api/v1/kacf/acquire-simulation",   None, {"hypothesis": "h", "outcome": "o", "confidence": 0.5}),
    ("POST", "/api/v1/kacf/validate",             {"item_id": "nope"}, None),
    ("POST", "/api/v1/kacf/consolidate",          None, {"item_id": "nope"}),
    ("POST", "/api/v1/kacf/pipeline",             {"content": "test", "source_type": "doc", "source_location": ""}, None),
    ("POST", "/api/v1/kacf/reflect",              None, None),
    ("POST", "/api/v1/kacf/forget",               None, {"threshold": 0.15, "aggressive": False}),
    ("POST", "/api/v1/kacf/learn",                None, None),
    ("POST", "/api/v1/kacf/propose-capabilities", None, None),
    ("POST", "/api/v1/kacf/implement-capability", {"proposal_id": "nope"}, None),
    ("POST", "/api/v1/kacf/cycle",                None, {"aggressive_forgetting": False}),
    ("POST", "/api/v1/kacf/record-interaction",   None, {"question": "q", "answer": "a", "outcome": 0.5}),
]

_IDS = [f"{m}{p}" for m, p, _, _ in ADMIN_KACF_POSTS]


@pytest.mark.parametrize("method,path,body,params", ADMIN_KACF_POSTS, ids=_IDS)
def test_kacf_admin_post_denies_user(method, path, body, params):
    with TestClient(main.app) as c:
        resp = c.request(method, path, json=body, params=params,
                         headers={"Authorization": f"Bearer {_token('user')}"})
        assert resp.status_code == 403, f"utente base NON gated su {method} {path}: {resp.status_code}"


@pytest.mark.parametrize("method,path,body,params", ADMIN_KACF_POSTS, ids=_IDS)
def test_kacf_admin_post_allows_poweruser(method, path, body, params):
    with TestClient(main.app) as c:
        resp = c.request(method, path, json=body, params=params,
                         headers={"Authorization": f"Bearer {_token('poweruser')}"})
        assert resp.status_code != 401, f"poweruser riceve 401 su {path} (gate mancante?)"
        assert resp.status_code != 403, f"poweruser bloccato su {path}: 403"


def test_kacf_acquire_no_token_denied():
    with TestClient(main.app) as c:
        resp = c.post("/api/v1/kacf/acquire",
                      json={"content": "x", "source_type": "doc", "source_location": ""})
        assert resp.status_code == 401
