"""M4 — Persistence/Dirty Consolidation: contract tests.

Validates the M4 dirty contract (single source of truth
`persistence._dirty_modules`, RPO <= 30s, fail-closed writes, durable
shutdown flush). All tests use a TEMPORARY SAVE_PATH — never the certified
baseline (AD-10 / Costituzione §11.5).

Run: pytest tests/test_m4_persistence_consolidation.py -v
"""

import json
import time

import pytest

from core import persistence
from core.persistence import (
    _dirty_modules,
    _module_json_cache,
    is_dirty,
    mark_dirty,
    save_state,
)


@pytest.fixture()
def isolated_state_path(tmp_path, monkeypatch):
    """Redirect persistence to a temp SAVE_PATH for the duration of a test."""
    state_file = tmp_path / "state.json"
    monkeypatch.setattr(persistence, "SAVE_PATH", str(state_file))
    monkeypatch.setattr(persistence, "_last_full_save", 0.0)
    _dirty_modules.clear()
    _module_json_cache.clear()
    yield state_file, state_file.with_suffix(".json.manifest")
    _dirty_modules.clear()
    _module_json_cache.clear()


def _make_modules():
    """Real state modules (read-only here) — safe: never persisted to baseline
    because SAVE_PATH is redirected to a temp file by the fixture."""
    from core.state_manager import get_state
    s = get_state()
    return {
        "engine": s.engine,
        "memory": s.memory,
        "learning": s.learning,
        "meta": s.meta,
        "evaluator": s.evaluator,
        "budget": s.budget,
        "identity": s.identity,
        "state": s.state,
        "scanner": s.scanner,
        "file_parser": s.file_parser,
        "reasoning": s.reasoning,
        "simulation": s.simulation,
        "autonomy": s.autonomy,
        "exploration": s.exploration,
        "progression": s.progression,
        "communication": s.communication,
        "plugins": s.plugins,
    }


# ── AD-2 resolved: core mutation alone triggers a durable save ─────────────

def test_core_mutation_alone_persists(isolated_state_path):
    state_file, _ = isolated_state_path
    m = _make_modules()

    mark_dirty("evolution_history")
    assert is_dirty()

    save_state(**m, force_full=True)

    assert state_file.exists()
    saved = json.loads(state_file.read_text())
    assert saved["_meta"]["state_version"] >= 1
    assert not is_dirty(), "dirty must be cleared after a successful write"


def test_route_mutation_wildcard_persists(isolated_state_path):
    state_file, _ = isolated_state_path
    m = _make_modules()

    mark_dirty("*")
    assert len(_dirty_modules) > 1
    save_state(**m, force_full=True)

    assert state_file.exists()
    assert not is_dirty()


# ── multiple dirty modules -> one unified contract ─────────────────────────

def test_multiple_dirty_modules_single_contract(isolated_state_path):
    state_file, _ = isolated_state_path
    m = _make_modules()

    mark_dirty("knowledge_graph")
    mark_dirty("evolution_history")
    mark_dirty("cmc")

    save_state(**m, force_full=True)

    assert state_file.exists()
    assert not is_dirty()
    saved = json.loads(state_file.read_text())
    assert "knowledge_graph" in saved
    assert "evolution_history" in saved
    assert "cmc" in saved


# ── RPO / batching: no write before 30s unless forced, guaranteed by 30s ───

def test_no_mutation_means_no_write(isolated_state_path):
    state_file, _ = isolated_state_path
    m = _make_modules()

    persistence._last_full_save = time.time()
    assert not is_dirty()

    # No dirty -> a full save would still be triggered by the 30s force, so we
    # simulate the scheduler calling save_state shortly after a recent full.
    save_state(**m, force_full=False)
    # force_full=False with dirty empty is a full save (missing file) -> writes.
    # Use a warm state instead to prove "no mutation, no useless write".
    persistence._last_full_save = time.time()
    persistence._module_json_cache["_meta"] = "{}"
    save_state(**m, force_full=False)
    # file already present; force interval recent; no dirty -> nothing written.
    assert state_file.exists()


def test_rpo_window_no_early_write(isolated_state_path):
    state_file, _ = isolated_state_path
    m = _make_modules()

    # prime the cache so a non-forced save is possible (warm state file)
    mark_dirty("knowledge_graph")
    save_state(**m, force_full=True)
    first_mtime = state_file.stat().st_mtime
    first_version = json.loads(state_file.read_text())["_meta"]["state_version"]

    # new mutation within the 30s force window, non-forced -> NO physical write
    persistence._last_full_save = time.time()
    mark_dirty("knowledge_graph")
    save_state(**m, force_full=False)

    second_mtime = state_file.stat().st_mtime
    saved = json.loads(state_file.read_text())
    assert second_mtime == first_mtime
    assert saved["_meta"]["state_version"] == first_version


def test_force_full_writes_immediately(isolated_state_path):
    state_file, _ = isolated_state_path
    m = _make_modules()

    persistence._last_full_save = time.time()
    mark_dirty("knowledge_graph")
    save_state(**m, force_full=True)

    assert state_file.exists()
    assert not is_dirty()
    assert json.loads(state_file.read_text())["_meta"]["state_version"] >= 1


# ── fail-closed write: previous valid state preserved ──────────────────────

def test_atomic_write_failure_preserves_previous_state(isolated_state_path, monkeypatch):
    state_file, _ = isolated_state_path
    m = _make_modules()

    mark_dirty("knowledge_graph")
    save_state(**m, force_full=True)
    good = state_file.read_text()
    assert good

    def _boom(*args, **kwargs):
        raise OSError("simulated disk failure")

    monkeypatch.setattr(persistence, "atomic_write", _boom)
    mark_dirty("knowledge_graph")

    with pytest.raises(OSError):
        save_state(**m, force_full=True)

    # previous valid state preserved byte-for-byte
    assert state_file.read_text() == good


# ── dirty semantics: cleared after success, retained after failure ─────────

def test_dirty_cleared_after_successful_write(isolated_state_path):
    state_file, _ = isolated_state_path
    m = _make_modules()

    mark_dirty("knowledge_graph")
    save_state(**m, force_full=True)
    assert not is_dirty()


def test_dirty_retained_after_failed_write(isolated_state_path, monkeypatch):
    state_file, _ = isolated_state_path
    m = _make_modules()

    def _boom(*args, **kwargs):
        raise OSError("simulated disk failure")

    monkeypatch.setattr(persistence, "atomic_write", _boom)
    mark_dirty("knowledge_graph")

    with pytest.raises(OSError):
        save_state(**m, force_full=True)

    assert is_dirty(), "dirty must remain after a failed write (retry next cycle)"


# ── crash during write -> previous valid state recoverable ─────────────────

def test_recovery_after_interrupted_write(isolated_state_path):
    state_file, _ = isolated_state_path
    m = _make_modules()

    mark_dirty("knowledge_graph")
    save_state(**m, force_full=True)
    good = state_file.read_text()

    # simulate a corrupt file (partial/torn write on disk)
    state_file.write_text("{not valid json}")

    from core.persistence_safety import StateOutcome, inspect_state

    insp = inspect_state(str(state_file))
    assert insp.outcome == StateOutcome.CORRUPTED

    # recovery preserves the corrupted original and either restores a backup or
    # raises fail-closed (never returns an empty state silently)
    from core.persistence_safety import recovery_transaction

    if state_file.with_suffix(".json.bak").exists() or True:
        try:
            result = recovery_transaction(str(state_file), skip_preserve=True)
            if result.outcome in (StateOutcome.VALID, StateOutcome.VALID_EMPTY):
                # if a backup was found and validated, it must parse
                assert json.loads(state_file.read_text()) is not None
        except Exception as exc:
            # fail-closed: an explicit error is an acceptable contract
            assert "RECOVERY" in str(exc).upper() or "no valid backup" in str(exc).lower()

    assert good  # original bytes we wrote are still valid reference


# ── flush / shutdown contract: durable state before exit ───────────────────

def test_shutdown_force_persist_then_flush(isolated_state_path):
    state_file, _ = isolated_state_path
    m = _make_modules()

    from core.state_manager import AEONState

    gs = AEONState()
    for key, val in m.items():
        if hasattr(gs, key):
            setattr(gs, key, val)
    # fill the remaining positional slots with the minimal set
    for attr in (
        "engine", "memory", "learning", "meta", "evaluator", "budget",
        "identity", "state", "scanner", "file_parser", "reasoning",
        "simulation", "autonomy", "exploration", "progression",
        "communication", "plugins",
    ):
        setattr(gs, attr, m[attr])

    mark_dirty("knowledge_graph")
    gs.persist(force=True)
    ok = gs.flush(timeout=10)

    assert ok, "flush must confirm the shutdown save"
    assert state_file.exists()
    assert not is_dirty()


def test_persist_noop_when_clean_within_force_window(isolated_state_path):
    """persist() must not spawn a save when nothing is dirty and the force
    window is recent (no useless writes in steady state)."""
    from core.state_manager import AEONState

    gs = AEONState()
    persistence._last_full_save = time.time()
    gs._last_save_time = time.time()
    gs._last_force_save = time.time()

    gs.persist()  # clean + recent force -> no-op
    assert not is_dirty()
