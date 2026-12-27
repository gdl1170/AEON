"""LANG-8 regressione — gate poweruser sulle 28 POST /api/v1/language|concept|semantic-language|substrate/*.

Pattern consolidato: Depends(require_poweruser) per-route. Molti handler hanno
engine bound/no-op oppure ritornano "status" informativo post-gate. Il gate
verifica che l'utente base sia fermato a 403 prima di ogni effetto.
"""

import pytest
from fastapi.testclient import TestClient

import main
from core.auth import create_token


def _token(role: str) -> str:
    return create_token("admin_lang" if role == "poweruser" else "mario_lang", role)


def _r(method, path, body=None, params=None, files=None):
    payload = {}
    if body is not None:
        payload["json"] = body
    if files is not None:
        payload["files"] = files
    return {"method": method, "path": path, "body": body, "params": params,
            "files": files, "payload": payload}


ADMIN_LANG_POSTS = [
    _r("POST", "/api/v1/language/understand", {"text": "ciao"}),
    _r("POST", "/api/v1/language/generate-v1", {"concept": "x", "context": None}),
    _r("POST", "/api/v1/language/learn", None, {"text": "ciao"}),
    _r("POST", "/api/v1/language/analyze", {"text": "ciao", "language": "it"}),
    _r("POST", "/api/v1/language/generate", {"concept": "x", "language": "it", "intention": "statement"}),
    _r("POST", "/api/v1/language/generate-structured",
       {"concepts": ["x"], "intention": "statement", "language": "it", "tense": "present",
        "subject": None, "max_words": 20}),
    _r("POST", "/api/v1/language/vocabulary/upload", None, None,
       {"file": ("vocab.txt", b"parola\n", "text/plain")}),
    _r("POST", "/api/v1/language/translate", {"text": "ciao", "from_lang": "it", "to_lang": "en"}),
    _r("POST", "/api/v1/language/learn-word", None, {"text": "ciao", "lang": "it"}),
    _r("POST", "/api/v1/language/neural-map", None, {"language": "it"}),
    _r("POST", "/api/v1/concept/create", {"label": "x", "features": [], "description": ""}),
    _r("POST", "/api/v1/concept/analyze", {"text": "ciao"}),
    _r("POST", "/api/v1/concept/form-category", None, {"concept_ids": ["a", "b"], "label": ""}),
    _r("POST", "/api/v1/concept/assign-language", None, {"concept_id": "a", "name": "x"}),
    _r("POST", "/api/v1/concept/induce", None, {"premise_ids": ["a", "b"], "label": ""}),
    _r("POST", "/api/v1/concept/analogize", None, {"source_id": "a", "target_id": "b", "label": ""}),
    _r("POST", "/api/v1/concept/combine", None, {"concept_a": "a", "concept_b": "b", "label": ""}),
    _r("POST", "/api/v1/semantic-language/understand", {"text": "ciao", "language": "it"}),
    _r("POST", "/api/v1/semantic-language/generate", {"concept": "x", "language": "it", "intention": "statement"}),
    _r("POST", "/api/v1/semantic-language/learn", {"word": "ciao", "context": "contesto", "language": "it"}),
    _r("POST", "/api/v1/language/substrate/train", None, {"language": "it"}),
    _r("POST", "/api/v1/language/substrate/feedback",
       {"word": "ciao", "concept_id": None, "positive": True, "language": "it"}),
    _r("POST", "/api/v1/language/substrate/generate", {"text": "ciao"}),
    _r("POST", "/api/v1/semantic-language/create-internal-symbol", None, {"concept_id": "a"}),
    _r("POST", "/api/v1/semantic-language/translate-concept", None, {"concept_id": "a", "language": "it"}),
    _r("POST", "/api/v1/semantic-language/neural-activate", None, {"word": "ciao", "language": "it"}),
    _r("POST", "/api/v1/semantic-language/reason", None, {"concept": "x", "language": "it"}),
    _r("POST", "/api/v1/semantic-language/reflect"),
]

_IDS = [f"{d['method']}{d['path']}" for d in ADMIN_LANG_POSTS]


@pytest.mark.parametrize("case", ADMIN_LANG_POSTS, ids=_IDS)
def test_lang_admin_denies_user(case):
    with TestClient(main.app) as c:
        resp = c.request(case["method"], case["path"], params=case["params"],
                         **case["payload"],
                         headers={"Authorization": f"Bearer {_token('user')}"})
        assert resp.status_code == 403, f"utente base NON gated su {case['path']}: {resp.status_code}"


@pytest.mark.parametrize("case", ADMIN_LANG_POSTS, ids=_IDS)
def test_lang_admin_allows_poweruser(case):
    with TestClient(main.app) as c:
        resp = c.request(case["method"], case["path"], params=case["params"],
                         **case["payload"],
                         headers={"Authorization": f"Bearer {_token('poweruser')}"})
        assert resp.status_code not in (401, 403), (
            f"gate non superato da poweruser su {case['path']}: {resp.status_code}"
        )


def test_lang_understand_no_token_denied():
    with TestClient(main.app) as c:
        resp = c.post("/api/v1/language/understand", json={"text": "ciao"})
        assert resp.status_code == 401
