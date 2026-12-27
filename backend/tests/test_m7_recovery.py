"""M7 — FASE M7.10: recovery fail-closed (isolato).

Contratto (M4, invarianti I-R10):
- stato corrotto SENZA backup valido → boot/restore fallisce (fail-closed,
  NoValidBackup/RecoveryRequired), mai boot silenzioso con stato vuoto;
- stato corrotto CON backup valido → recovery_transaction ripristina il backup.

Eseguito in subprocess con SAVE_PATH isolato (mai la baseline).
"""

import json
import os
import subprocess
import sys
import tempfile

_CORRUPT_NO_BACKUP = r"""
import os, sys, json
tmp = sys.argv[1]
state = os.path.join(tmp, "state.json")
with open(state, "w") as f:
    f.write("{ this is definitely not valid json ]")
sys.path.insert(0, os.path.join(os.getcwd(), "tests"))
import m8_isolation as iso
iso.isolate(tmp)

os.environ["AEON_ADMIN_USER"] = "admin"
os.environ["AEON_ADMIN_PASS"] = "AdminProbe123!"

import main
try:
    from fastapi.testclient import TestClient
    with TestClient(main.app) as c:
        r = c.get("/health")
    print(json.dumps({"booted": True, "health": r.status_code}))
except Exception as e:
    print(json.dumps({"booted": False, "error": type(e).__name__}))
"""

_CORRUPT_WITH_BACKUP = r"""
import os, sys, json, time
tmp = sys.argv[1]
state = os.path.join(tmp, "state.json")
sys.path.insert(0, os.path.join(os.getcwd(), "tests"))
import m8_isolation as iso
iso.isolate(tmp)
import core.persistence as persistence

os.environ["AEON_ADMIN_USER"] = "admin"
os.environ["AEON_ADMIN_PASS"] = "AdminProbe123!"

# 1) genera uno stato reale e lo persiste (backup genuino)
import main
from fastapi.testclient import TestClient
with TestClient(main.app) as c:
    r = c.post("/api/v1/ask", json={"question": "recovery backup probe"})
    assert r.status_code == 200
    from core.state_manager import get_state
    get_state().mark_module_dirty("*")
    get_state().persist(force=True)
    assert get_state().flush(timeout=30)
assert os.path.exists(state)

# 2) preserva una copia come backup e corrompe il file principale
backup = state + ".bak"
with open(backup, "w") as f:
    f.write(open(state).read())
with open(state, "w") as f:
    f.write("{ this is definitely not valid json ]")

from core.persistence_safety import _list_backups
result = {"backup_exists": _list_backups(state) != []}
try:
    ok = persistence.recover_state()
    result["recovered"] = bool(ok)
    try:
        with open(state) as f:
            json.load(f)
        result["state_valid"] = True
    except Exception:
        result["state_valid"] = False
except Exception as e:
    result["recovered"] = False
    result["error"] = type(e).__name__
print(json.dumps(result))
"""


def _run(script, tmp):
    r = subprocess.run(
        [sys.executable, "-c", script, tmp],
        capture_output=True, text=True, timeout=300, cwd=os.getcwd(),
    )
    assert r.returncode == 0, r.stderr[-4000:]
    start = r.stdout.rfind("{")
    end = r.stdout.rfind("}")
    assert start != -1 and end != -1, r.stdout[-2000:]
    return json.loads(r.stdout[start:end + 1])


def test_corrupt_state_without_backup_fails_closed():
    tmp = tempfile.mkdtemp(prefix="m7_recovery_")
    res = _run(_CORRUPT_NO_BACKUP, tmp)
    assert res["booted"] is False, res


def test_corrupt_state_with_backup_recovers():
    tmp = tempfile.mkdtemp(prefix="m7_recovery_backup_")
    res = _run(_CORRUPT_WITH_BACKUP, tmp)
    assert res["backup_exists"] is True, res
    assert res["recovered"] is True, res
    assert res["state_valid"] is True, res
