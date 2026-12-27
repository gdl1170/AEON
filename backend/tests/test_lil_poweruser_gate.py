"""LIL-8 regressione — gate poweruser sulle 8 POST /api/v1/lil/*.

Pattern consolidato: Depends(require_poweruser) per-route. Molti handler sono
no-op/503 se l'engine bound manca in test — il gate è verifica che l'utente base
sia fermato a 403 indipendentemente dallo stato engine (status handler generati
solo post-gate, con poweruser).
"""

import pytest
from fastapi.testclient import TestClient

import main
from core.auth import create_token


def _token(role: str) -> str:
    return create_token("admin_lil" if role == "poweruser" else "mario_lil", role)


ADMIN_LIL_POSTS = [
    ("POST", "/api/v1/lil/understand", {"text": "x", "language": "it"}, None),
    ("POST", "/api/v1/lil/respond", {"text": "x", "language": "it"}, None),
    ("POST", "/api/v1/lil/express",
     {"goal": "inform", "concepts": [], "propositions": [], "language": "it",
      "audience": "user", "tone": "neutral"}, None),
    ("POST", "/api/v1/lil/proposition",
     {"subject": "a", "predicate": "è", "object": "b", "confidence": 0.5,
      "sources": [], "context": ""}, None),
    ("POST", "/api/v1/lil/feedback",
     {"response_id": "r1", "feedback_type": "positive", "rating": 0.5, "language": "it"}, None),
    ("POST", "/api/v1/lil/contradictions",
     {"claim_a": "x è vero", "claim_b": "x è falso", "source_a": "", "source_b": "",
      "context": "", "evidence_a": [], "evidence_b": []}, None),
    ("POST", "/api/v1/lil/contradictions/explain", None, {"contradiction_id": "c1"}),
    ("POST", "/api/v1/lil/contradictions/resolve", None, {"contradiction_id": "c1"}),
]

_IDS = [f"{m}{p}" for m, p, _, _ in ADMIN_LIL_POSTS]


@pytest.mark.parametrize("method,path,body,params", ADMIN_LIL_POSTS, ids=_IDS)
def test_lil_admin_denies_user(method, path, body, params):
    with TestClient(main.app) as c:
        resp = c.request(method, path, json=body, params=params,
                         headers={"Authorization": f"Bearer {_token('user')}"})
        assert resp.status_code == 403, f"utente base NON gated su {method} {path}: {resp.status_code}"


@pytest.mark.parametrize("method,path,body,params", ADMIN_LIL_POSTS, ids=_IDS)
def test_lil_admin_allows_poweruser(method, path, body, params):
    with TestClient(main.app) as c:
        resp = c.request(method, path, json=body, params=params,
                         headers={"Authorization": f"Bearer {_token('poweruser')}"})
        assert resp.status_code not in (401, 403), (
            f"gate non superato da poweruser su {path}: {resp.status_code}"
        )


def test_lil_understand_no_token_denied():
    with TestClient(main.app) as c:
        resp = c.post("/api/v1/lil/understand", json={"text": "x", "language": "it"})
        assert resp.status_code == 401
