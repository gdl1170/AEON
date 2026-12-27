"""WF-8 regressione — gate poweruser sulle 9 route mutanti ADMIN
/api/v1/web/* e /api/v1/files/* (5 POST + 1 DELETE web, 2 POST + 1 DELETE files).

Pattern consolidato: Depends(require_poweruser) per-route. Le route files/upload
usano multipart (UploadFile). /web/scan esegue scan reale su rete sandbox (può
produrre 500/articoli 0) — il gate verifica che l'utente base sia fermato a 403
prima di qualsiasi effetto.
"""

import pytest
from fastapi.testclient import TestClient

import main
from core.auth import create_token


def _token(role: str) -> str:
    return create_token("admin_wf" if role == "poweruser" else "mario_wf", role)


ADMIN_WF_POSTS = [
    ("POST", "/api/v1/web/scan",
     {"json": {"query": "", "country": "IT", "max_results": 1, "use_custom_urls": False}}, None),
    ("POST", "/api/v1/web/schedule",
     {"json": {"interval": "every_1h", "countries": ["IT"], "use_custom_urls": False}}, None),
    ("POST", "/api/v1/web/stop", {"json": {}}, None),
    ("POST", "/api/v1/web/sources",
     {"json": {"urls": ["https://example.com/article-1"]}}, None),
    ("DELETE", "/api/v1/web/sources", {}, {"url": "https://example.com/article-1"}),
    ("POST", "/api/v1/files/work-dir", {"json": {"path": ""}}, None),
    ("POST", "/api/v1/files/upload",
     {"files": {"file": ("probe.txt", b"probe content", "text/plain")}}, None),
    ("POST", "/api/v1/files/upload-batch",
     {"files": [("files", ("probe.txt", b"probe content", "text/plain"))]}, None),
    ("DELETE", "/api/v1/files/nonexistent", {}, None),
]

_IDS = [f"{m}{p}" for m, p, _, _ in ADMIN_WF_POSTS]


@pytest.mark.parametrize("method,path,payload,params", ADMIN_WF_POSTS, ids=_IDS)
def test_wf_admin_denies_user(method, path, payload, params):
    with TestClient(main.app) as c:
        resp = c.request(method, path, params=params, **payload,
                         headers={"Authorization": f"Bearer {_token('user')}"})
        assert resp.status_code == 403, f"utente base NON gated su {method} {path}: {resp.status_code}"


@pytest.mark.parametrize("method,path,payload,params", ADMIN_WF_POSTS, ids=_IDS)
def test_wf_admin_allows_poweruser(method, path, payload, params):
    with TestClient(main.app) as c:
        resp = c.request(method, path, params=params, **payload,
                         headers={"Authorization": f"Bearer {_token('poweruser')}"})
        assert resp.status_code not in (401, 403), (
            f"gate non superato da poweruser su {path}: {resp.status_code}"
        )


def test_wf_upload_no_token_denied():
    with TestClient(main.app) as c:
        resp = c.post("/api/v1/files/upload",
                      files={"file": ("probe.txt", b"probe content", "text/plain")})
        assert resp.status_code == 401
