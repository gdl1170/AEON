"""M7 — FASE M7.6: auth/role matrix (5 identità).

Identità: anonymous, invalid token, normal user, poweruser, API-key.

Nota architetturale verificata: il middleware auth in development (AEON_API_KEY
vuoto) passa tutte le richieste (core/security.verify_api_key → not
IS_PRODUCTION), quindi la matrice 401/invalid/API-key è esercitata in un
subprocess con AEON_ENV=production + AEON_API_KEY. In development restano
verificabili: role gate (require_poweruser → 401/403), /auth/* con regole
route-level, e il flusso register/login/me/logout completo.
"""

import json
import os
import subprocess
import sys
import tempfile

import pytest
from fastapi.testclient import TestClient

import core.auth as auth
import main
from core.auth import create_token, require_poweruser

_USERS_PATH = None


@pytest.fixture(scope="module", autouse=True)
def _isolate_users_file():
    """Isola USERS_FILE in tempdir (I-R5/AD-10): gli utenti registrati dai
    test non devono mutare backend/data/users.json (runtime artifact reale).
    Seed admin per evitare il bootstrap nel tempfile. Stesso pattern di
    test_admin_security.py."""
    global _USERS_PATH
    tmp = tempfile.mkdtemp(prefix="m7_auth_users_")
    users_path = os.path.join(tmp, "users.json")
    with open(users_path, "w") as f:
        json.dump({
            "__admin__": {
                "username": "admin",
                "password": auth.hash_password("AdminProbe123!"),
                "role": "poweruser",
                "created_at": "2026-08-16T00:00:00+00:00",
            }
        }, f)
    _USERS_PATH = users_path
    original = auth.USERS_FILE
    auth.USERS_FILE = users_path
    yield
    auth.USERS_FILE = original


@pytest.fixture(scope="module")
def client():
    with TestClient(main.app) as c:
        yield c


def _pw_token() -> str:
    return create_token("admin", "poweruser")


def _user_token() -> str:
    return create_token("mario", "user")


# ── Route-level auth (development: role gate + auth endpoints) ────────────
@pytest.mark.production_auth
def test_poweruser_route_401_no_token():
    with TestClient(main.app) as c:
        assert c.post("/api/v1/dcf/start").status_code == 401


@pytest.mark.production_auth
def test_poweruser_route_403_user():
    with TestClient(main.app) as c:
        assert (
            c.post("/api/v1/dcf/start", headers={"Authorization": f"Bearer {_user_token()}"}).status_code
            == 403
        )


def test_poweruser_route_passes_poweruser():
    with TestClient(main.app) as c:
        # passa il role gate; engine non inizializzato → 503 (stato atteso)
        r = c.post("/api/v1/dcf/start", headers={"Authorization": f"Bearer {_pw_token()}"})
        assert r.status_code in (200, 503)


@pytest.mark.production_auth
def test_require_poweruser_unit_401():
    from starlette.requests import Request

    req = Request({
        "type": "http", "method": "POST", "headers": [],
        "path": "/x", "query_string": b"", "client": ("1.2.3.4", 0),
    })
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as exc:
        require_poweruser(req)
    assert exc.value.status_code == 401


def test_auth_me_401_anonymous(client):
    assert client.get("/api/v1/auth/me").status_code == 401


def test_auth_me_200_with_token(client):
    r = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {_user_token()}"})
    assert r.status_code == 200
    assert r.json()["username"] == "mario"


def test_auth_register_login_me_logout_flow(client):
    user = "m7roleprobe"
    pw = "Probe1234"
    r = client.post("/api/v1/auth/register", json={"username": user, "password": pw})
    assert r.status_code == 200
    body = r.json()
    assert body["role"] == "user"
    token = body["token"]

    r = client.post("/api/v1/auth/login", json={"username": user, "password": pw})
    assert r.status_code == 200
    token = r.json()["token"]

    r = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.json()["role"] == "user"

    r = client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200

    # token revocato → me fallisce
    r = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401


def test_auth_register_weak_password(client):
    r = client.post("/api/v1/auth/register", json={"username": "weak", "password": "short"})
    assert r.status_code == 400


# ── Production-like middleware (subprocess: AEON_ENV=production) ───────────
_PROD_PROBE = r"""
import os, sys
sys.path.insert(0, os.path.join(os.getcwd(), "tests"))
import m8_isolation as iso
iso.isolate()
import core.auth as auth
auth.USERS_FILE = os.environ["M7_USERS_FILE"]
os.environ["AEON_ENV"] = "production"
os.environ["AEON_API_KEY"] = "m7-test-key-123"
os.environ["AEON_ADMIN_USER"] = "admin"
os.environ["AEON_ADMIN_PASS"] = "AdminProbe123!"
os.environ["AEON_ALLOW_REGISTRATION"] = "1"
from fastapi.testclient import TestClient
import main
from core.auth import create_token
with TestClient(main.app) as c:
    out = {}
    # anonymous su mutazione → 401 (middleware)
    r = c.post("/api/v1/ask", json={"question": "hi"})
    out["anonymous_post"] = r.status_code
    # invalid token → 401
    r = c.post("/api/v1/ask", json={"question": "hi"},
               headers={"Authorization": "Bearer invalid-token"})
    out["invalid_token"] = r.status_code
    # API key corretta → passa (dev, no engine issues)
    r = c.post("/api/v1/ask", json={"question": "hi"},
               headers={"X-API-Key": "m7-test-key-123"})
    out["api_key_ok"] = r.status_code
    # API key errata → 401
    r = c.post("/api/v1/ask", json={"question": "hi"},
               headers={"X-API-Key": "wrong"})
    out["api_key_wrong"] = r.status_code
    # JWT valido → passa
    tok = create_token("admin", "poweruser")
    r = c.post("/api/v1/ask", json={"question": "hi"},
               headers={"Authorization": f"Bearer {tok}"})
    out["jwt_ok"] = r.status_code
    # health è NO_AUTH
    out["health"] = c.get("/health").status_code
    # role gate (P0-6.3 / FIX 2, centralizzato via is_power_only):
    # non-poweruser su POWER_ONLY → 403; poweruser passa; anon → 401
    for path in ("/api/v1/reset", "/api/v1/memory/store",
                 "/api/v1/knowledge-graph/node", "/api/v1/ontology/entity",
                 "/api/v1/source-continuum/register"):
        out.setdefault("gate_user", {})[path] = c.post(
            path, json={}, headers={"Authorization": "Bearer " + create_token("mario", "user")}
        ).status_code
    out["gate_power"] = c.post(
        "/api/v1/reset", json={}, headers={"Authorization": f"Bearer {tok}"}
    ).status_code
    out["gate_anon"] = c.post("/api/v1/reset", json={}).status_code
    # path aperto NON role-gated (auth/register): nessun 403
    out["gate_open"] = c.post(
        "/api/v1/auth/register", json={"username": "rolegate_open", "password": "Probe1234"},
        headers={"Authorization": "Bearer " + create_token("mario", "user")},
    ).status_code
    print("PROD_RESULT:" + repr(out))
"""


def test_production_middleware_matrix():
    env = {**os.environ, "AEON_API_KEY": "m7-test-key-123", "AEON_ENV": "production",
           "AEON_ADMIN_USER": "admin", "AEON_ADMIN_PASS": "AdminProbe123!",
           "M7_USERS_FILE": _USERS_PATH}
    r = subprocess.run(
        [sys.executable, "-c", _PROD_PROBE],
        capture_output=True, text=True, timeout=180, cwd=os.getcwd(), env=env,
    )
    assert r.returncode == 0, r.stderr[-3000:]
    marker = "PROD_RESULT:"
    idx = r.stdout.find(marker)
    assert idx != -1, r.stdout[-2000:]
    import ast

    res = ast.literal_eval(r.stdout[idx + len(marker):].splitlines()[0])
    assert res["anonymous_post"] == 401, res
    assert res["invalid_token"] == 401, res
    assert res["api_key_ok"] == 200, res
    assert res["api_key_wrong"] == 401, res
    assert res["jwt_ok"] == 200, res
    assert res["health"] == 200, res
    for path, code in res["gate_user"].items():
        assert code == 403, (path, code, res)
    assert res["gate_power"] in (200, 400, 422), res  # passa il gate (400/422 = validazione route)
    assert res["gate_anon"] == 401, res
    assert res["gate_open"] in (200, 400, 422), res  # aperto: mai 403
