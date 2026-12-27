"""FASE B.5 — restart persistence su copia isolata USERS_FILE.

Flusso in DUE processi distinti sullo STESSO store isolato:
  P1: bootstrap admin + register user + login OK
  P2 (nuovo processo): stesso datastore, stessa identity, stesso role,
      stesso reader/writer, protected-endpoint check.

Il restart NON deve cambiare il path dello store.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(BACKEND)

_P1 = """
import json, os
from core import auth
from core.auth import ensure_admin_user, register_user, authenticate_user

USERS = {path!r}
auth.USERS_FILE = USERS

admin = ensure_admin_user(users_path=USERS)
err = register_user("b5_user_x", "Dg0PersistX!")
ok = authenticate_user("b5_user_x", "Dg0PersistX!")
print(json.dumps({{
    "admin_username": admin.get("username"),
    "admin_role": admin.get("role"),
    "register_err": err,
    "login_ok": ok is not None,
    "login_role": ok.get("role") if ok else None,
    "reader_writer_file": auth._effective_users_file(),
}}))
"""

_P2 = """
import json, os
from core import auth
from core.auth import authenticate_user, get_user_by_username

USERS = {path!r}
auth.USERS_FILE = USERS

ok = authenticate_user("b5_user_x", "Dg0PersistX!")
u = get_user_by_username("b5_user_x")
print(json.dumps({{
    "login_ok_after_restart": ok is not None,
    "login_role": ok.get("role") if ok else None,
    "user_role": u.get("role") if u else None,
    "reader_writer_file": auth._effective_users_file(),
}}))
"""


def _run(script: str) -> dict:
    env = dict(os.environ)
    env.pop("AEON_DATA_DIR", None)
    env.pop("USERS_FILE", None)
    env["PYTHONPATH"] = f"{REPO}:{BACKEND}"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["AEON_ENV"] = "development"
    r = subprocess.run(
        [sys.executable, "-c", script], env=env, capture_output=True,
        text=True, cwd=BACKEND,
    )
    assert r.returncode == 0, f"RC={r.returncode}\n{r.stderr[:2000]}"
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_b5_restart_preserves_store_identity_role_and_path():
    tmp = tempfile.mkdtemp(prefix="b5_restart_")
    store = os.path.join(tmp, "users.json")

    p1 = _run(_P1.format(path=store))
    assert p1["admin_username"] == "aeon_admin"
    assert p1["admin_role"] == "poweruser"
    assert p1["register_err"] is None
    assert p1["login_ok"] is True
    assert p1["login_role"] == "user"
    assert p1["reader_writer_file"] == store

    p2 = _run(_P2.format(path=store))
    assert p2["login_ok_after_restart"] is True
    assert p2["login_role"] == "user"
    assert p2["user_role"] == "user"
    assert p2["reader_writer_file"] == store  # path IDENTICO al restart
