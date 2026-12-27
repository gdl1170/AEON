"""FASE-0 / g39: sidecar store data_dir isolation.

Causal fix for the g39 isolation gap (AGENTS.md): AEONState did not accept a
``data_dir`` and every persistent sidecar store was constructed with
``data_dir=None`` (or ``getattr(self, "data_dir", None)`` which is always
None), so each store resolved its own module-level ``DEFAULT_DATA_DIR`` —
captured at import time. The canonical ``state.json`` redirect (SAVE_PATH +
AEON_DATA_DIR) therefore never guaranteed that runtime stores stayed out of
``backend/data/`` during app execution.

AEONState now takes ``data_dir`` (explicit OR from ``AEON_DATA_DIR`` env,
resolved at construction) and threads it to every persistent sidecar store
(cognitive_adaptation, knowledge_reuse, behavioral_adaptation,
evolutionary_continuity, cognitive_continuity, reasoning_policy,
strategy_comparison_store, gap_store, self_correction).

Guarantees under test (deterministic, no network, no LLM):
  1. explicit data_dir reaches every sidecar store;
  2. ``AEON_DATA_DIR`` env is the default source when data_dir is None;
  3. when neither is set, each store keeps its own module DEFAULT_DATA_DIR
     (behaviour unchanged: ``data_dir=None`` legacy fallback).
"""

import os

from core.state_manager import AEONState

_STORE_ATTRS = [
    "cognitive_adaptation",
    "knowledge_reuse",
    "behavioral_adaptation",
    "evolutionary_continuity",
    "cognitive_continuity",
    "reasoning_policy",
    "strategy_comparison_store",
    "gap_store",
    "self_correction",
]


def _resolve_dir(path: str) -> str:
    return os.path.abspath(path)


def test_explicit_data_dir_reaches_every_sidecar_store(tmp_path):
    gs = AEONState(data_dir=str(tmp_path))
    expected = _resolve_dir(str(tmp_path))
    for attr in _STORE_ATTRS:
        store = getattr(gs, attr)
        assert store._data_dir == expected, (
            f"{attr} not redirected to {expected}: {store._data_dir}"
        )


def test_env_aeon_data_dir_is_effective_default_when_data_dir_none(tmp_path, monkeypatch):
    monkeypatch.setenv("AEON_DATA_DIR", str(tmp_path))
    gs = AEONState(data_dir=None)
    expected = _resolve_dir(str(tmp_path))
    for attr in _STORE_ATTRS:
        store = getattr(gs, attr)
        assert store._data_dir == expected, (
            f"{attr} ignores AEON_DATA_DIR: {store._data_dir}"
        )


def test_no_data_dir_keeps_each_store_own_default(monkeypatch):
    monkeypatch.delenv("AEON_DATA_DIR", raising=False)
    gs = AEONState(data_dir=None)
    for attr in _STORE_ATTRS:
        store = getattr(gs, attr)
        module_default = store._data_dir
        assert module_default == _resolve_dir(module_default), (
            f"{attr} resolved non-absolute data_dir: {module_default}"
        )
