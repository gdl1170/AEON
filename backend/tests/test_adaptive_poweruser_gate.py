"""AD-8 regressione — gate poweruser sulle route POST /api/v1/adaptive/*.

Finding (probe Gruppo 2 ADMIN): /api/v1/adaptive/evolve rispondeva 200 senza
require_poweruser — le 6 POST adaptive mancavano della dependency per-route.
Fix applicata con lo stesso pattern consolidate (test_m6_ad8): dependency
``require_poweruser`` per-route (il device gate PRINCIPALE in dev-parity; in
produzione il prefisso /api/v1/adaptive/ è comunque in POWER_ONLY_PREFIXES,
quindi il middleware è defense-in-depth, non il gate autoritativo).

Qui: utente base → 403; poweruser → supera il gate e approda nell'handler che,
senza ACOS inizializzato in test, risponde 503 (stesso semantic of
test_dcf_start_enforces_role_gate).
"""

import pytest
from fastapi.testclient import TestClient

import main
from core.auth import create_token


def _token(role: str) -> str:
    return create_token("admin_ad" if role == "poweruser" else "mario_ad", role)


ADMIN_ADAPTIVE_POSTS = [
    ("POST", "/api/v1/adaptive/evolve", {"metrics": None}),
    ("POST", "/api/v1/adaptive/rollback", None),
    ("POST", "/api/v1/adaptive/plugins/foo/suspend", None),
    ("POST", "/api/v1/adaptive/plugins/foo/resume", None),
    ("POST", "/api/v1/adaptive/profile", {"profile": "standard"}),
    ("POST", "/api/v1/adaptive/attention", {"query": "x", "top_k": 1}),
]


@pytest.mark.parametrize("method,path,payload", ADMIN_ADAPTIVE_POSTS, ids=[f"{m}{p}" for m, p, _ in ADMIN_ADAPTIVE_POSTS])
def test_adaptive_admin_post_denies_user(method, path, payload):
    with TestClient(main.app) as c:
        req = c.request(method, path, json=payload, headers={"Authorization": f"Bearer {_token('user')}"})
        assert req.status_code == 403, (
            f"utente base NON gated su ADMIN {method} {path}: {req.status_code}"
        )


@pytest.mark.parametrize("method,path,payload", ADMIN_ADAPTIVE_POSTS, ids=[f"{m}{p}" for m, p, _ in ADMIN_ADAPTIVE_POSTS])
def test_adaptive_admin_post_allows_poweruser(method, path, payload):
    with TestClient(main.app) as c:
        req = c.request(method, path, json=payload, headers={"Authorization": f"Bearer {_token('poweruser')}"})
        assert req.status_code in (200, 503, 409), (
            f"poweruser bloccato ingiustamente su ADMIN {method} {path}: {req.status_code}"
        )


def test_adaptive_evolve_no_token_denied():
    with TestClient(main.app) as c:
        assert c.post("/api/v1/adaptive/evolve", json={"metrics": None}).status_code == 401
