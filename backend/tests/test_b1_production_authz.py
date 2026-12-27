"""B1: a self-registered user cannot change the system in production.

Runs the real app in a subprocess with AEON_ENV=production on an empty isolated
state, so the role gate, the registration toggle and the rate limit are measured
as a deployment would see them.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import subprocess
import sys

import pytest

from core.security import is_power_only

BACKEND = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
REPO = os.path.dirname(BACKEND)
SNAPSHOT = os.path.join(os.path.dirname(__file__), "user_reachable_mutations.json")

SCRIPT = r"""
import json, os, secrets, sys
sys.path[:0] = [os.environ["PROBE_REPO"], os.environ["PROBE_BACKEND"]]
os.chdir(os.environ["PROBE_BACKEND"])
from core import persistence, persistence_safety
persistence.SAVE_PATH = persistence_safety.SAVE_PATH = os.environ["PROBE_STATE"]
import main
from fastapi.testclient import TestClient
out = {}
with TestClient(main.app, client=("10.0.0.5", 4444), raise_server_exceptions=False) as c:
    pw = secrets.token_urlsafe(16)
    out["register_default"] = c.post("/api/v1/auth/register", json={"username": "u1", "password": pw}).status_code
    if os.environ.get("AEON_ALLOW_REGISTRATION"):
        tok = c.post("/api/v1/auth/login", json={"username": "u1", "password": pw}).json()["token"]
        c.cookies.clear()
        h = {"Authorization": "Bearer " + tok}
        for path in ["bootstrap/run", "bootstrap/validate", "bootstrap/install-pack", "bootstrap/remove-pack",
                     "bootstrap/install-org-pack", "bootstrap/remove-org-pack", "bootstrap/create-snapshot",
                     "bootstrap/load-snapshot", "bootstrap/upgrade", "snapshots/load", "snapshots/clone"]:
            out["user POST " + path] = c.post("/api/v1/" + path, headers=h, json={}).status_code
        out["user GET bootstrap/status"] = c.get("/api/v1/bootstrap/status", headers=h).status_code
        out["user POST ask"] = c.post("/api/v1/knowledge/learn", headers=h, json={"text": "x"}).status_code
    codes = [c.post("/api/v1/auth/login", json={"username": "nobody", "password": "wrong"}).status_code for _ in range(14)]
    out["login_codes"] = codes
print("RESULT" + json.dumps(out))
"""


def _run(tmp_path, **env):
    data = tmp_path / "data"
    data.mkdir()
    full = {
        **os.environ,
        "AEON_ENV": "production",
        "AEON_API_KEY": secrets.token_hex(16),
        "AEON_ADMIN_USER": "probeadmin",
        "AEON_ADMIN_PASS": secrets.token_urlsafe(24),
        "AEON_JWT_SECRET": secrets.token_hex(24),
        "AEON_DATA_DIR": str(data),
        "USERS_FILE": str(data / "users.json"),
        "AEON_PERSISTENCE_POLICY": "read_only",
        "PROBE_STATE": str(tmp_path / "state.json"),
        "PROBE_REPO": REPO,
        "PROBE_BACKEND": BACKEND,
        **env,
    }
    full.pop("AEON_ALLOW_DEV_BYPASS", None)
    proc = subprocess.run([sys.executable, "-c", SCRIPT], capture_output=True, text=True,
                          env=full, timeout=120, cwd=BACKEND)
    line = [l for l in proc.stdout.splitlines() if l.startswith("RESULT")]
    assert line, proc.stderr[-1500:]
    return json.loads(line[0][6:])


def test_registration_is_closed_by_default_in_production(tmp_path):
    assert _run(tmp_path)["register_default"] == 403


def test_user_cannot_write_bootstrap_or_snapshots(tmp_path):
    out = _run(tmp_path, AEON_ALLOW_REGISTRATION="1", AEON_AUTH_RATE_LIMIT="0")
    assert out["register_default"] == 200
    writes = {k: v for k, v in out.items() if k.startswith("user POST ")}
    assert len(writes) == 12
    assert set(writes.values()) == {403}, writes
    assert out["user GET bootstrap/status"] == 200


def test_login_attempts_are_limited_in_production(tmp_path):
    codes = _run(tmp_path)["login_codes"]
    assert set(codes[:9]) == {401}
    assert codes[-1] == 429


@pytest.mark.parametrize("path", [
    "/api/v1/bootstrap/run", "/api/v1/bootstrap/install-pack",
    "/api/v1/snapshots/load", "/api/v1/snapshots/clone",
])
def test_writes_need_the_role_and_reads_do_not(path):
    assert is_power_only(path, "POST") is True
    assert is_power_only(path) is True
    assert is_power_only(path, "GET") is False


def test_unknown_route_is_not_silently_power_only():
    assert is_power_only("/api/v1/ask", "POST") is False


def test_mutating_routes_open_to_users_are_declared():
    """A new mutating route open to every user must be reviewed and listed."""
    import main
    with open(SNAPSHOT, encoding="utf-8") as fh:
        declared = set(json.load(fh)["routes"])
    current = {
        f"{method.upper()} {path}"
        for path, item in main.app.openapi()["paths"].items()
        for method in item
        if method in ("post", "put", "patch", "delete")
        and not is_power_only(path, method) and path.startswith("/api/v1/")
    }
    assert current - declared == set(), "review these routes, then declare them"
    assert declared - current == set(), "remove stale entries from the snapshot"


def test_comment_no_longer_declares_the_exemption():
    source = open(os.path.join(BACKEND, "core", "security.py"), encoding="utf-8").read()
    assert not re.search(r"#\s+- /api/v1/bootstrap/\*", source)
