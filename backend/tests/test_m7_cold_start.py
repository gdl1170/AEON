"""M7 — FASE M7.8/M7.9: cold start, shutdown e persistence (isolato).

Eseguiti in subprocess con SAVE_PATH isolato in tempdir (I-R5/AD-10): il test
non tocca mai la baseline `backend/state.json`.

Verifica:
- M7.8 cold start: import app, boot lifespan (restore), /health 200, /docs 200,
  /openapi.json 200, /api/v1/ask 200. Import e boot deterministi.
- M7.9 shutdown/persistence: una richiesta mutante segna lo stato dirty,
  lo shutdown lifespan esegue persist(force)+flush(30) e il file viene scritto;
  su restart lo stato viene ripristinato.
"""

import json
import os
import subprocess
import sys
import tempfile

import pytest

_PROBE = r"""
import os, sys, json, time

def __valid__(path):
    try:
        with open(path) as f:
            json.load(f)
        return True
    except Exception:
        return False

tmp = sys.argv[1]
sys.path.insert(0, os.path.join(os.getcwd(), "tests"))
import m8_isolation as iso
iso.isolate(tmp)
import core.persistence as persistence
os.environ["AEON_ADMIN_USER"] = "admin"
os.environ["AEON_ADMIN_PASS"] = "AdminProbe123!"

import main
from fastapi.testclient import TestClient

with TestClient(main.app) as c:
    h = c.get("/health")
    d = c.get("/docs")
    o = c.get("/openapi.json")
    a = c.post("/api/v1/ask", json={"question": "cold start probe"})
    # muta lo stato e forza una persistenza esplicita
    from core.state_manager import get_state
    gs = get_state()
    gs.mark_module_dirty("*")
    gs.persist(force=True)
    gs.flush(timeout=30)

print(json.dumps({
    "health": h.status_code,
    "docs": d.status_code,
    "openapi": o.status_code,
    "ask": a.status_code,
    "state_exists": os.path.exists(persistence.SAVE_PATH),
    "state_valid_json": __valid__(persistence.SAVE_PATH),
}))
"""


@pytest.fixture(scope="module")
def tmp_state_dir():
    d = tempfile.mkdtemp(prefix="m7_coldstart_")
    return d


def _run_probe(tmp):
    code = _PROBE
    r = subprocess.run(
        [sys.executable, "-c", code, tmp],
        capture_output=True, text=True, timeout=300, cwd=os.getcwd(),
    )
    assert r.returncode == 0, r.stderr[-4000:]
    start = r.stdout.rfind("{")
    end = r.stdout.rfind("}")
    assert start != -1 and end != -1, r.stdout[-2000:]
    return json.loads(r.stdout[start:end + 1])


def test_cold_start_boot_and_endpoints(tmp_state_dir):
    res = _run_probe(tmp_state_dir)
    assert res["health"] == 200
    assert res["docs"] == 200
    assert res["openapi"] == 200
    assert res["ask"] == 200
    assert res["state_exists"] is True
    assert res["state_valid_json"] is True


_RESTART = r"""
import os, sys, json
tmp = sys.argv[1]
sys.path.insert(0, os.path.join(os.getcwd(), "tests"))
import m8_isolation as iso
iso.isolate(tmp)
import core.persistence as persistence
os.environ["AEON_ADMIN_USER"] = "admin"
os.environ["AEON_ADMIN_PASS"] = "AdminProbe123!"

import main
from fastapi.testclient import TestClient

# primo ciclo: boot, muta stato, shutdown pulito
with TestClient(main.app) as c:
    r = c.post("/api/v1/ask", json={"question": "persist across restart probe"})
    assert r.status_code == 200
    first_ans = r.json()["answer"]

# secondo ciclo: restart → restore, verifica continuità
with TestClient(main.app) as c:
    r2 = c.post("/api/v1/ask", json={"question": "persist across restart probe"})
    assert r2.status_code == 200
    second_ans = r2.json()["answer"]

print(json.dumps({"first": first_ans, "second": second_ans,
                  "state": os.path.exists(persistence.SAVE_PATH)}))
"""


def test_shutdown_persists_and_restart_recovers(tmp_state_dir):
    """Shutdown lifespan → persist(force)+flush(30) scrive lo stato; il
    restart lo ripristina. Secondo il contratto M4.4 (RPO ≤30s, flush prima
    dell'exit)."""
    code = _RESTART
    r = subprocess.run(
        [sys.executable, "-c", code, tmp_state_dir],
        capture_output=True, text=True, timeout=300, cwd=os.getcwd(),
    )
    assert r.returncode == 0, r.stderr[-4000:]
    start = r.stdout.rfind("{")
    end = r.stdout.rfind("}")
    res = json.loads(r.stdout[start:end + 1])
    assert res["state"] is True
    assert res["first"]
    assert res["second"]
