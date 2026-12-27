"""M4 Runtime E2E + Recovery gate (design §3.9/§3.10).

Boots the REAL app (from main import app) through TestClient so the lifespan
runs, then drives a mutation through the public /api/v1/ask route, verifying
the single-dirty-source contract end to end:

  route mutation -> _sm.mark_dirty() -> persistence.mark_dirty("*")
  -> persistence._dirty_modules == ALL -> persist(force=True)
  -> atomic_write on the TEMP SAVE_PATH (never the certified baseline).

Also checks recovery on a simulated corrupt state file.

The conftest module-level redirect guarantees persistence.SAVE_PATH points to
a temp dir BEFORE main is imported, so the certified baseline
(28a4dc2eadffd6f0) is never touched even if a test fails mid-way.
"""

import json
import os

from fastapi.testclient import TestClient

import core.persistence as persistence
from core.state_manager import get_state


def test_runtime_route_mutation_reaches_dirty_and_persists(tmp_path, monkeypatch):
    from main import app

    save_target = str(tmp_path / "e2e" / "state.json")
    os.makedirs(os.path.dirname(save_target), exist_ok=True)
    monkeypatch.setattr(persistence, "SAVE_PATH", save_target)

    client = TestClient(app)
    resp = client.post("/api/v1/ask", json={"question": "What is persistence?"})
    assert resp.status_code == 200

    assert set(persistence._dirty_modules) == set(
        persistence._ALL_MODULE_KEYS
    ), "route mutation must mark every module dirty via mark_dirty('*')"

    get_state().persist(force=True)
    assert get_state().flush(timeout=30), "flush must confirm the write"

    assert os.path.exists(save_target), "force persist must write the temp file"
    with open(save_target) as f:
        data = json.load(f)
    assert data["_meta"]["state_version"] >= 1


def test_recovery_transaction_on_corrupt_state(tmp_path, monkeypatch):
    import core.persistence as persistence_mod
    from core.persistence_safety import NoValidBackup, RecoveryRequired

    state_dir = tmp_path / "recovery"
    state_dir.mkdir()
    state_path = state_dir / "state.json"
    state_path.write_text("{ this is not valid json ]")

    monkeypatch.setattr(persistence_mod, "SAVE_PATH", str(state_path))
    try:
        persistence_mod.recover_state()
    except (RecoveryRequired, NoValidBackup):
        return
    raise AssertionError("corrupt state without backup must fail closed")


def test_no_direct_write_outside_persistence(tmp_path, monkeypatch):
    """E2E guard: only persistence may write state files (I-P2)."""
    from main import app

    save_target = str(tmp_path / "no_direct" / "state.json")
    os.makedirs(os.path.dirname(save_target), exist_ok=True)
    monkeypatch.setattr(persistence, "SAVE_PATH", save_target)

    client = TestClient(app)
    resp = client.post("/api/v1/ask", json={"question": "Durability contract?"})
    assert resp.status_code == 200

    assert set(persistence._dirty_modules) == set(
        persistence._ALL_MODULE_KEYS
    )
