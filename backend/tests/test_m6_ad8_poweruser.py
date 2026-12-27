"""M6 — AD-8: poweruser role enforcement.

Sensitive write endpoints (``dcf/start``, AEML export/import/parameters)
now require an authenticated JWT principal with role ``poweruser`` via
``core.auth.require_poweruser``. Missing/invalid session → 401; authenticated
non-poweruser → 403; poweruser passes the role gate.
"""

import pytest
from fastapi.testclient import TestClient

import main
from core.auth import create_token, get_current_user, require_poweruser


def _token(role: str) -> str:
    return create_token("admin" if role == "poweruser" else "mario", role)


@pytest.mark.production_auth
def test_require_poweruser_denies_no_token():
    from starlette.requests import Request

    class _Scope(dict):
        pass

    req = Request(
        {
            "type": "http",
            "method": "POST",
            "headers": [],
            "path": "/api/v1/dcf/start",
            "query_string": b"",
            "client": ("1.2.3.4", 0),
        }
    )
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as exc:
        require_poweruser(req)
    assert exc.value.status_code == 401


def test_get_current_user_decodes_sub_and_role():
    token = create_token("admin", "poweruser")

    class FakeRequest:
        headers = {"Authorization": f"Bearer {token}"}
        cookies = {}

    user = get_current_user(FakeRequest())
    assert user["sub"] == "admin"
    assert user["role"] == "poweruser"


@pytest.mark.production_auth
def test_aeml_parameters_requires_auth():
    with TestClient(main.app) as c:
        assert c.post("/api/v1/dcf/aeml/parameters/update", json={"a": 1.0}).status_code == 401


@pytest.mark.production_auth
def test_aeml_parameters_denies_user_role():
    with TestClient(main.app) as c:
        r = c.post(
            "/api/v1/dcf/aeml/parameters/update",
            json={"a": 1.0},
            headers={"Authorization": f"Bearer {_token('user')}"},
        )
        assert r.status_code == 403


def test_aeml_parameters_allows_poweruser():
    with TestClient(main.app) as c:
        r = c.post(
            "/api/v1/dcf/aeml/parameters/update",
            json={"a": 1.0},
            headers={"Authorization": f"Bearer {_token('poweruser')}"},
        )
        assert r.status_code == 200


@pytest.mark.production_auth
def test_dcf_start_enforces_role_gate():
    with TestClient(main.app) as c:
        assert c.post("/api/v1/dcf/start").status_code == 401
        assert (
            c.post("/api/v1/dcf/start", headers={"Authorization": f"Bearer {_token('user')}"}).status_code
            == 403
        )
        # poweruser passes the role gate; engine not initialized in tests → 503
        assert (
            c.post(
                "/api/v1/dcf/start", headers={"Authorization": f"Bearer {_token('poweruser')}"}
            ).status_code
            == 503
        )


@pytest.mark.production_auth
def test_aeml_export_create_denies_user_role():
    with TestClient(main.app) as c:
        r = c.post(
            "/api/v1/dcf/aeml/export/create",
            headers={"Authorization": f"Bearer {_token('user')}"},
        )
        assert r.status_code == 403
