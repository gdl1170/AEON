"""FASE B — USERS_FILE override coherence (B.3 matrix 8 casi + B.4 identity).

Contratto verificato in SUBPROCESS (isolamento per caso):
    effective USERS_FILE (reader) == registry-resolved path == writer path

Precedenza: explicit programmatic binding > env USERS_FILE > AEON_DATA_DIR > default.

Ogni caso gira in un processo pulito (PYTHONPATH mirato, nessun import live
condiviso) per evitare contamination del singleton _sm / import-time globals.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(BACKEND)


def _run_case(case_script: str, env_extra: dict | None = None) -> dict:
    env = dict(os.environ)
    # Ambient knobs must NOT leak from the pytest host into the per-case
    # subprocess: each case builds its own clean environment from scratch.
    env.pop("AEON_DATA_DIR", None)
    env.pop("USERS_FILE", None)
    env["PYTHONPATH"] = f"{REPO}:{BACKEND}"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["AEON_ENV"] = "development"
    if env_extra:
        env.update(env_extra)
    r = subprocess.run(
        [sys.executable, "-c", case_script],
        env=env, capture_output=True, text=True, cwd=BACKEND,
    )
    assert r.returncode == 0, f"RC={r.returncode}\n{r.stderr[:2000]}"
    return json.loads(r.stdout.strip().splitlines()[-1])


_IMPORT = ("import json\n"
           "from core.state_artifacts import state_artifact_path, set_data_dir_override\n"
           "from core import auth\n")
_MEASURE = ("out = {\n"
            "    'registry': state_artifact_path('users.json'),\n"
            "    'reader_writer': auth._effective_users_file(),\n"
            "    'attr': auth.USERS_FILE,\n"
            "    'bound': auth.USERS_FILE != auth._DEFAULT_USERS_FILE,\n"
            "}\n"
            "print(json.dumps(out))\n")


def _case(pre: str = "", post: str = "", env_extra: dict | None = None) -> dict:
    return _run_case(pre + _IMPORT + post + _MEASURE, env_extra=env_extra)


def test_b3_case1_default_no_override():
    d = _case()
    assert d["registry"] == d["reader_writer"] == d["attr"]


def test_b3_case2_aeon_data_dir_only():
    tmp = tempfile.mkdtemp(prefix="b3_case2_")
    pre = f'import os; os.environ["AEON_DATA_DIR"]={tmp!r}\n'
    d = _case(pre=pre)
    expected = os.path.join(tmp, "users.json")
    assert d["registry"] == d["reader_writer"] == expected


def test_b3_case3_users_file_env_only():
    tmp = tempfile.mkdtemp(prefix="b3_case3_")
    d = _case(env_extra={"USERS_FILE": os.path.join(tmp, "alt.json")})
    expected = os.path.abspath(os.path.join(tmp, "alt.json"))
    assert d["registry"] == d["reader_writer"] == expected
    assert d["attr"] == expected  # import-time = env set prima dell'import


def test_b3_case4_explicit_programmatic_override_only():
    tmp = tempfile.mkdtemp(prefix="b3_case4_")
    post = f"set_data_dir_override({tmp!r})\n"
    d = _case(post=post)
    expected = os.path.join(tmp, "users.json")
    assert d["registry"] == d["reader_writer"] == expected


def test_b3_case5_aeon_data_dir_plus_explicit_override():
    tmp_a = tempfile.mkdtemp(prefix="b3_case5a_")
    tmp_b = tempfile.mkdtemp(prefix="b3_case5b_")
    pre = f'import os; os.environ["AEON_DATA_DIR"]={tmp_a!r}\n'
    post = f"set_data_dir_override({tmp_b!r})\n"
    d = _case(pre=pre, post=post)
    # AEON_DATA_DIR outranks programmatic override (documented registry order)
    assert d["registry"] == d["reader_writer"] == os.path.join(tmp_a, "users.json")


def test_b3_case6_users_file_env_plus_explicit_override():
    tmp_env = tempfile.mkdtemp(prefix="b3_case6e_")
    tmp_ovr = tempfile.mkdtemp(prefix="b3_case6o_")
    env_extra = {"USERS_FILE": os.path.join(tmp_env, "env.json")}
    post = f"set_data_dir_override({tmp_ovr!r})\n"
    d = _case(post=post, env_extra=env_extra)
    expected = os.path.abspath(os.path.join(tmp_env, "env.json"))
    assert d["registry"] == d["reader_writer"] == expected


def test_b3_case7_import_before_override():
    tmp = tempfile.mkdtemp(prefix="b3_case7_")
    post = f"set_data_dir_override({tmp!r})\n"
    d = _case(post=post)
    expected = os.path.join(tmp, "users.json")
    assert d["registry"] == d["reader_writer"] == expected


def test_b3_case8_override_before_import():
    tmp = tempfile.mkdtemp(prefix="b3_case8_")
    pre = ("from core.state_artifacts import set_data_dir_override\n"
           f"set_data_dir_override({tmp!r})\n")
    d = _case(pre=pre)
    expected = os.path.join(tmp, "users.json")
    assert d["registry"] == d["reader_writer"] == expected


# ── B.4 — reader/writer identity (registration -> login same store) ────────
def _identity_script(users_path: str) -> str:
    return f"""
import json, os
from core.state_artifacts import state_artifact_path
from core import auth
from core.auth import ensure_admin_user, register_user, authenticate_user

# explicit programmatic binding to FILE (seam): registration + login must hit
# the SAME file; a divergent reader/writer is detected.
auth.USERS_FILE = {users_path!r}
ensure_admin_user(users_path={users_path!r})

u = "b4_reader_writer_{os.getpid() % 100000}"
err = register_user(u, "x9kDiagPn!")
ok = authenticate_user(u, "x9kDiagPn!")
print(json.dumps({{
    "file_exists": os.path.exists({users_path!r}),
    "register_err": err,
    "registered_login_ok": ok is not None and ok.get("username") == u,
    "role": ok.get("role") if ok else None,
    "path_marker": {users_path!r},
}}))
"""


def test_b4_registration_and_login_same_file():
    tmp = tempfile.mkdtemp(prefix="b4_fileA_")
    path = os.path.join(tmp, "users_A.json")
    d = _run_case(_identity_script(path))
    assert d["file_exists"] is True
    assert d["registered_login_ok"] is True
    assert d["role"] == "user"
    assert os.path.basename(d["path_marker"]) == "users_A.json"


def test_b4_registration_and_login_alt_file():
    tmp = tempfile.mkdtemp(prefix="b4_fileB_")
    path = os.path.join(tmp, "users_B.json")
    d = _run_case(_identity_script(path))
    assert d["file_exists"] is True
    assert d["registered_login_ok"] is True
    assert d["role"] == "user"
    assert os.path.basename(d["path_marker"]) == "users_B.json"
