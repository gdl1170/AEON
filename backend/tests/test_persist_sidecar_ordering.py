"""The canonical state leads its sidecars.

Defect this file locks down
--------------------------
``AEONState.persist`` saved ``self_correction`` and ``cognitive_continuity``
from the caller thread immediately after spawning the canonical save thread.
The sidecars therefore committed *independently* of ``state.json`` — including
when the canonical write failed or was a cache-only pass with no disk commit.
A crash could leave a sidecar ahead of the canonical epoch, with no rule
saying which one is authoritative.

The contract asserted here: a sidecar is written only after the canonical
state has actually been committed, and only by the thread that committed it.
"""

import pytest

from core import persistence, state_manager
from core.state_manager import AEONState


class _Sidecar:
    def __init__(self, name, journal):
        self.name = name
        self.journal = journal

    def save(self):
        self.journal.append(self.name)


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(persistence, "SAVE_PATH", str(tmp_path / "state.json"))
    monkeypatch.setattr(persistence, "_dirty_modules", set())
    monkeypatch.setattr(state_manager, "is_canonical_writer", lambda: True)
    monkeypatch.setattr(state_manager, "launch_writer_lock_held", lambda: True)
    monkeypatch.setattr(
        state_manager, "authorize_launch_write", lambda **_kwargs: (True, "ok")
    )
    monkeypatch.setattr(
        state_manager, "authorize_canonical_write", lambda **_kwargs: (True, "ok")
    )

    journal = []
    gs = object.__new__(AEONState)
    gs._last_save_time = 0.0
    gs._last_force_save = 0.0
    gs._persist_kwargs = lambda: {}
    gs.self_correction = _Sidecar("self_correction", journal)
    gs.cognitive_continuity = _Sidecar("cognitive_continuity", journal)
    yield gs, journal
    persistence._dirty_modules.clear()


def _fake_commit(monkeypatch, committed, journal):
    def _save(_kwargs, force_full=False):
        journal.append("state" if committed else "cache_only")
        return committed

    monkeypatch.setattr(state_manager, "_save_incremental", _save)


def test_sidecars_are_not_saved_when_the_canonical_commit_did_not_happen(
    isolated, monkeypatch
):
    gs, journal = isolated
    _fake_commit(monkeypatch, committed=False, journal=journal)

    gs.persist(force=True)
    assert gs.flush(timeout=10)

    assert gs.self_correction.journal == ["cache_only"], (
        "a sidecar must not advance past a canonical state that was not written"
    )
    assert gs.cognitive_continuity.journal == ["cache_only"]


def test_sidecars_are_saved_after_a_successful_canonical_commit(isolated, monkeypatch):
    gs, journal = isolated
    _fake_commit(monkeypatch, committed=True, journal=journal)

    gs.persist(force=True)
    assert gs.flush(timeout=10)

    assert journal == ["state", "self_correction", "cognitive_continuity"], (
        "sidecars must follow the canonical commit, in one observed order"
    )
