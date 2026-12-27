"""FASE B — maintenance mode (AEON_MAINTENANCE_MODE=1) canonical freeze.

Recurring-drift root cause: the always-on dev server re-stamps the canonical
``state.json`` via a full persist() every ~30s (``_FORCE_SAVE_INTERVAL``) even
when nothing is dirty, so the certified hash re-drifts after every re-cert
while a server keeps running. With maintenance mode ON, every non-forced
persist() is a no-op at the single choke-point (core/state_manager.persist).
These tests assert the freeze's observable contract:
  - with maintenance ON, the canonical is byte-stable even after real dirty
    mutations + persist attempts (loop + API routes all funnel to persist());
  - with maintenance OFF, autosave resumes normally;
  - with maintenance ON, force=True is NOT a bypass: it needs a
    MaintenanceCapability (core.maintenance.maintenance_write). Automatic
    shutdown persistence holds none, so it cannot re-stamp the certified blob.
    The full 6-case matrix lives in test_canonical_write_governance.py;
  - env-var wiring at boot.
"""

import hashlib
import os
import subprocess
import sys

import pytest

from core import persistence
from core.persistence import _dirty_modules, is_dirty, mark_dirty
from core.state_manager import (
    AEONState,
    get_state,
    maintenance_mode,
    set_maintenance_mode,
)


@pytest.fixture()
def isolated_state_path(tmp_path, monkeypatch):
    state_file = tmp_path / "state.json"
    monkeypatch.setattr(persistence, "SAVE_PATH", str(state_file))
    monkeypatch.setattr(persistence, "_last_full_save", 0.0)
    _dirty_modules.clear()
    yield state_file
    _dirty_modules.clear()


def _sha(path):
    if not os.path.exists(path):
        return None
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


@pytest.fixture(autouse=True)
def _maintenance_off_each_test():
    set_maintenance_mode(False)
    yield
    set_maintenance_mode(False)


def _fresh_state(config_path=None):
    _dirty_modules.clear()
    return AEONState()


def test_maintenance_default_off_and_env_wiring(monkeypatch):
    set_maintenance_mode(False)
    assert maintenance_mode() is False
    monkeypatch.setenv("AEON_MAINTENANCE_MODE", "1")
    set_maintenance_mode(True)
    assert maintenance_mode() is True
    set_maintenance_mode(False)
    monkeypatch.delenv("AEON_MAINTENANCE_MODE")


def test_import_default_off_without_env():
    """Module-import default must be OFF when the variables are not set."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    code = (
        "import sys; sys.path.insert(0, %r);\n"
        "from core.state_manager import maintenance_mode;\n"
        "print('DEFAULT', maintenance_mode())\n"
    ) % root
    env = {k: v for k, v in os.environ.items()}
    env.pop("AEON_MAINTENANCE_MODE", None)
    env.pop("MAINTENANCE_MODE", None)
    r = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        env=env,
    )
    assert r.returncode == 0, r.stderr
    assert "DEFAULT False" in r.stdout


def test_import_default_on_with_env_1():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    code = (
        "import sys; sys.path.insert(0, %r);\n"
        "from core.state_manager import maintenance_mode;\n"
        "print('MAINT', maintenance_mode())\n"
    ) % root
    env = {k: v for k, v in os.environ.items()}
    env.pop("MAINTENANCE_MODE", None)
    env["AEON_MAINTENANCE_MODE"] = "1"
    r = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        env=env,
    )
    assert r.returncode == 0, r.stderr
    assert "MAINT True" in r.stdout


def test_health_exposes_maintenance_state(monkeypatch):
    from fastapi.testclient import TestClient

    from main import app

    set_maintenance_mode(False)
    with TestClient(app) as client:
        body = client.get("/health").json()
        assert body["maintenance_mode"] is False
        assert body["maintenance_active_for"] == 0.0

    set_maintenance_mode(True)
    try:
        with TestClient(app) as client:
            body = client.get("/health").json()
            assert body["maintenance_mode"] is True
            assert body["maintenance_active_for"] >= 0.0
    finally:
        set_maintenance_mode(False)


def test_maintenance_on_keeps_canonical_byte_stable(isolated_state_path):
    gs = _fresh_state()
    gs.persist(force=True)
    gs.flush(timeout=30)
    assert os.path.exists(isolated_state_path)
    before = _sha(isolated_state_path)

    set_maintenance_mode(True)
    mark_dirty("*")
    assert is_dirty()
    gs.persist()
    gs.flush(timeout=30)
    assert _sha(isolated_state_path) == before, "canonical must stay byte-identical"

    _dirty_modules.clear()
    set_maintenance_mode(False)


def test_maintenance_off_resumes_autosave(isolated_state_path):
    gs = _fresh_state()
    gs.persist(force=True)
    gs.flush(timeout=30)
    before = _sha(isolated_state_path)

    set_maintenance_mode(True)
    mark_dirty("*")
    gs.persist()
    gs.flush(timeout=30)
    assert _sha(isolated_state_path) == before
    _dirty_modules.clear()

    set_maintenance_mode(False)
    mark_dirty("*")
    persistence._last_full_save = 0.0  # simulate _FORCE_SAVE_INTERVAL elapsed
    gs.persist()
    gs.flush(timeout=30)
    assert _sha(isolated_state_path) != before, "autosave must resume off-maintenance"
    _dirty_modules.clear()


def test_forced_persist_in_maintenance_needs_a_capability(isolated_state_path):
    """force=True is NOT an authorisation.

    This test used to assert the opposite ("force=True must still write") and
    that assertion *was* the bug: the automatic shutdown flush in main.py calls
    persist(force=True) with no capability, so it rewrote the certified
    canonical on every exit of a maintenance-mode runtime. The expectation is
    inverted rather than deleted, and the complementary case (a capability does
    write) lives in test_canonical_write_governance.py.
    """
    gs = _fresh_state()
    gs.persist(force=True)
    gs.flush(timeout=30)
    before = _sha(isolated_state_path)

    set_maintenance_mode(True)
    mark_dirty("*")
    gs.persist(force=True)
    gs.flush(timeout=30)
    assert _sha(isolated_state_path) == before, (
        "force=True without a capability must NOT write under the freeze"
    )

    _dirty_modules.clear()
    set_maintenance_mode(False)


def test_forced_persist_writes_when_maintenance_is_off(isolated_state_path):
    """force=True still writes when the freeze is off — unchanged behaviour."""
    gs = _fresh_state()
    gs.persist(force=True)
    gs.flush(timeout=30)
    before = _sha(isolated_state_path)

    set_maintenance_mode(False)
    mark_dirty("*")
    gs.persist(force=True)
    gs.flush(timeout=30)
    assert _sha(isolated_state_path) != before, "force=True must write off-maintenance"

    _dirty_modules.clear()


def test_state_manager_singleton_flush_loop_respects_maintenance(isolated_state_path):
    gs = get_state()
    gs.persist(force=True)
    gs.flush(timeout=30)
    before = _sha(isolated_state_path)

    set_maintenance_mode(True)
    mark_dirty("knowledge_graph")
    gs.persist()
    gs.flush(timeout=30)
    assert _sha(isolated_state_path) == before
    _dirty_modules.clear()
    set_maintenance_mode(False)
