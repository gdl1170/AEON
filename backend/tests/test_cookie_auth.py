"""Cookie-based session auth: token served via httpOnly cookie, never localStorage."""

import time

from fastapi.testclient import TestClient

from main import app


def _fresh_client():
    return TestClient(app)


def test_login_sets_http_only_cookie():
    username = f"cookie_user_{int(time.time() * 1000)}"
    client = _fresh_client()
    resp = client.post("/api/v1/auth/register", json={"username": username, "password": "TestPass1!"})
    assert resp.status_code == 200
    set_cookie = resp.headers.get("set-cookie", "")
    assert "aeon_token=" in set_cookie
    assert "HttpOnly" in set_cookie
    assert "SameSite" in set_cookie


def test_me_resolves_session_from_cookie():
    username = f"cookie_user_{int(time.time() * 1000)}"
    client = _fresh_client()
    resp = client.post("/api/v1/auth/register", json={"username": username, "password": "TestPass1!"})
    assert resp.status_code == 200
    assert "aeon_token" in client.cookies

    me = client.get("/api/v1/auth/me")  # no Authorization header, only cookie
    assert me.status_code == 200
    body = me.json()
    assert body["username"] == username
    assert body["role"] == "user"


def test_me_without_any_credentials_is_unauthorized():
    client = _fresh_client()
    resp = client.get("/api/v1/auth/me")
    assert resp.status_code == 401


def test_logout_clears_cookie_and_blacklists_token():
    username = f"cookie_user_{int(time.time() * 1000)}"
    client = _fresh_client()
    client.post("/api/v1/auth/register", json={"username": username, "password": "TestPass1!"})
    assert "aeon_token" in client.cookies

    logout = client.post("/api/v1/auth/logout")
    assert logout.status_code == 200
    set_cookie = logout.headers.get("set-cookie", "")
    assert "aeon_token=" in set_cookie
    assert "aeon_token" not in client.cookies

    me = client.get("/api/v1/auth/me")
    assert me.status_code == 401


def test_login_persists_session_in_cookie():
    username = f"cookie_user_{int(time.time() * 1000)}"
    password = "TestPass1!"
    client = _fresh_client()
    client.post("/api/v1/auth/register", json={"username": username, "password": password})

    client2 = _fresh_client()
    login = client2.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert login.status_code == 200
    assert "aeon_token" in client2.cookies
    me = client2.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["username"] == username
