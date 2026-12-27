"""KG-8 regressione — gate poweruser sulle 6 POST /api/v1/knowledge/*.

Pattern consolidato (b19dddb1 / b8e28f20 / 2d3b95ba): Depends(require_poweruser)
per-route. In dev-parity la dependency è il gate autoritativo; in produzione
/knowledge/ resta in POWER_ONLY_PREFIXES (middleware = defense-in-depth).

Le 6 route POST (grid ADMIN): compose, learn, candidates(submit), candidates/{id}/validate,
consolidate, obsolete. Particolari rolluot:
- compose richiede cognitive_router._knowledge_composer init → 503 nel caso.
- candidates/* richiedono _sm.acquisition (KAE) init → 503 nel caso.
- validate/consolidate/obsolete con id inesistente possono produrre stati
  specifici dell'engine; il gate è verificato separatamente (403/401) e il
  superamento da poweruser accetta la risposta dell'engine (200/404/503).
"""

import pytest
from fastapi.testclient import TestClient

import main
from core.auth import create_token


def _token(role: str) -> str:
    return create_token("admin_kg" if role == "poweruser" else "mario_kg", role)


ADMIN_KNOWLEDGE_POSTS = [
    ("POST", "/api/v1/knowledge/compose",
     {"domain": "test", "kind": "course"}, None),
    ("POST", "/api/v1/knowledge/learn",
     {"text": "x", "source": "api_upload"}, None),
    ("POST", "/api/v1/knowledge/candidates",
     {"subject": "s", "predicate": "is_a", "object": "o", "source": "api"}, None),
    ("POST", "/api/v1/knowledge/candidates/nope/validate", None, None),
    ("POST", "/api/v1/knowledge/candidates/nope/consolidate", None, None),
    ("POST", "/api/v1/knowledge/candidates/nope/obsolete", None, None),
]

_IDS = [f"{m}{p}" for m, p, _, _ in ADMIN_KNOWLEDGE_POSTS]


@pytest.mark.parametrize("method,path,body,params", ADMIN_KNOWLEDGE_POSTS, ids=_IDS)
def test_knowledge_admin_post_denies_user(method, path, body, params):
    with TestClient(main.app) as c:
        resp = c.request(method, path, json=body, params=params,
                         headers={"Authorization": f"Bearer {_token('user')}"})
        assert resp.status_code == 403, f"utente base NON gated su {method} {path}: {resp.status_code}"


@pytest.mark.parametrize("method,path,body,params", ADMIN_KNOWLEDGE_POSTS, ids=_IDS)
def test_knowledge_admin_post_allows_poweruser(method, path, body, params):
    with TestClient(main.app) as c:
        resp = c.request(method, path, json=body, params=params,
                         headers={"Authorization": f"Bearer {_token('poweruser')}"})
        assert resp.status_code not in (401, 403), (
            f"gate non superato da poweruser su {path}: {resp.status_code}"
        )


def test_knowledge_compose_no_token_denied():
    with TestClient(main.app) as c:
        resp = c.post("/api/v1/knowledge/compose",
                      json={"domain": "test", "kind": "course"})
        assert resp.status_code == 401
