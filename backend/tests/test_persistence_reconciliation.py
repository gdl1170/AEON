"""Persistence reconciliation — mirror stores participate in central dirty.

FASE-policy scope (no ranking/threshold/selection changes): the per-store
mirrors (behavioral_adaptation, cognitive_adaptation, knowledge_reuse,
strategy_comparison, evolutionary_continuity, reasoning_policy) must report
their mutations into the central ``persistence._dirty_modules`` set so the
canonical ``state.json`` snapshot does not lag the ``data/*.json`` mirrors.

Run: pytest tests/test_persistence_reconciliation.py -v
"""

import json

import pytest

from core import persistence
from core.persistence import _dirty_modules, is_dirty, mark_dirty
from core.state_manager import AEONState


@pytest.fixture()
def isolated_state_path(tmp_path, monkeypatch):
    """Redirect persistence to a temp SAVE_PATH for the duration of a test."""
    state_file = tmp_path / "state.json"
    monkeypatch.setattr(persistence, "SAVE_PATH", str(state_file))
    monkeypatch.setattr(persistence, "_last_full_save", 0.0)
    _dirty_modules.clear()
    yield state_file
    _dirty_modules.clear()


def _fresh_state():
    _dirty_modules.clear()
    return AEONState()


def _store(gs, name):
    return getattr(gs, name)


def test_clean_construction_does_not_dirty(isolated_state_path):
    """A fresh AEONState() must not leave the system dirty (legacy backfill is
    now a write-on-change, not an unconditional rewrite)."""
    _fresh_state()
    assert not is_dirty()


# ── mirror stores funnel mutations into the central dirty set ──────────────

def test_reasoning_policy_mutation_marks_dirty(isolated_state_path):
    gs = _fresh_state()
    gs.reasoning_policy.record_outcome(
        "ultimate raspberry", "REASONING_ENGINE", sign="positive", quality=0.9)
    assert "reasoning_policy" in _dirty_modules


def test_behavioral_adaptation_mutation_marks_dirty(isolated_state_path):
    gs = _fresh_state()
    engine = _store(gs, "behavioral_adaptation")
    engine.save()
    assert "behavioral_adaptation" in _dirty_modules


def test_cognitive_adaptation_mutation_marks_dirty(isolated_state_path):
    gs = _fresh_state()
    _store(gs, "cognitive_adaptation").save()
    assert "cognitive_adaptation" in _dirty_modules


def test_knowledge_reuse_mutation_marks_dirty(isolated_state_path):
    gs = _fresh_state()
    _store(gs, "knowledge_reuse").save()
    assert "knowledge_reuse" in _dirty_modules


def test_strategy_comparison_mutation_marks_dirty(isolated_state_path):
    gs = _fresh_state()
    _store(gs, "strategy_comparison_store").save()
    assert "strategy_comparison_store" in _dirty_modules


def test_evolutionary_continuity_mutation_marks_dirty(isolated_state_path):
    gs = _fresh_state()
    _store(gs, "evolutionary_continuity").save()
    assert "evolutionary_continuity" in _dirty_modules


# ── a mirror mutation alone is sufficient to trigger a persist ─────────────

def test_mirror_mutation_drives_persist(isolated_state_path):
    state_file = isolated_state_path
    gs = _fresh_state()
    gs.reasoning_policy.record_outcome(
        "ultimate raspberry", "MEMORY_DEDUCTION", sign="positive", quality=0.7)
    assert is_dirty()

    gs.persist(force=True)
    assert gs.flush(timeout=15)

    assert state_file.exists()
    saved = json.loads(state_file.read_text())
    assert "reasoning_policy" in saved
    assert saved["reasoning_policy"]["policies"]


# ── mark_dirty("*") still marks all module keys (existing contract) ────────

def test_wildcard_still_marks_all_mirrors(isolated_state_path):
    _fresh_state()
    mark_dirty("*")
    for key in ("reasoning_policy", "behavioral_adaptation",
                "cognitive_adaptation", "knowledge_reuse",
                "strategy_comparison_store", "evolutionary_continuity"):
        assert key in _dirty_modules
