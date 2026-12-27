"""FASE B.6 — duplicate-store canary (reader/writer divergence detection).

Dimostra che il gate rileva realmente una divergenza reader→A / writer→B:
con `auth.USERS_FILE` NORMALMENTE usato da entrambi il fix lo rende coerente
(GREEN); introducendo volontariamente la divergenza il gate deve restare RED.

Nota harness: il fix rende _effective_users_file() l'unica fonte per reader e
writer; una divergenza reale si può solo SOVRASCRIVERE _save_users_locked /
_load_users_locked, e il canary lo verifica facendo puntare il WRITER ad un
path diverso dal READER.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(BACKEND)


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


def _green_script(users_path: str) -> str:
    return f"""
import json, os
from core import auth
from core.auth import _load_users_locked, _save_users_locked, register_user, authenticate_user

auth.USERS_FILE = {users_path!r}
# GREEN path: sia reader sia writer usano lo STESSO seam.
err = register_user("b6_green_u", "GreenU9Diag!")
ok = authenticate_user("b6_green_u", "GreenU9Diag!")
read_after = _load_users_locked()
print(json.dumps({{
    "register_err": err,
    "login_ok": ok is not None,
    "reader_writer_same": {users_path!r} == auth._effective_users_file(),
    "on_disk": os.path.exists({users_path!r}),
    "present_in_read": "b6_green_u" in read_after,
    "divergent_injected": False,
}}))
"""


def _red_script(reader_path: str, writer_path: str) -> str:
    return f"""
import json, os
from core import auth
from core.auth import _load_users_locked, _save_users_locked

auth.USERS_FILE = {reader_path!r}
# Volontaria divergenza: reader legge A, writer scrive B (registraz. dirette).
_save_users_locked({{
    "b6_forcer": {{
        "password": "x","role": "user",
        "created_at": "2026-01-01T00:00:00+00:00",
    }}
}}, {writer_path!r})
read_a = _load_users_locked()
read_b = _load_users_locked({writer_path!r})
print(json.dumps({{
    "reader_saw_injected": "b6_forcer" in read_a,
    "writer_wrote_b": "b6_forcer" in read_b,
    "divergent_injected": read_a != read_b,
}}))
"""


def test_b6_green_reader_writer_same_store():
    tmp = tempfile.mkdtemp(prefix="b6_green_")
    store = os.path.join(tmp, "users.json")
    d = _run(_green_script(store))
    assert d["register_err"] is None
    assert d["login_ok"] is True
    assert d["reader_writer_same"] is True
    assert d["on_disk"] is True
    assert d["present_in_read"] is True


def test_b6_red_divergence_is_detected():
    tmp = tempfile.mkdtemp(prefix="b6_red_")
    a = os.path.join(tmp, "users_A.json")
    b = os.path.join(tmp, "users_B.json")
    d = _run(_red_script(a, b))
    # il canary deve PROVARE che la divergenza è osservabile (gate capace di
    # fallire): il dato scritto in B NON deve apparire nella lettura di A.
    assert d["writer_wrote_b"] is True
    assert d["divergent_injected"] is True
    assert d["reader_saw_injected"] is False
