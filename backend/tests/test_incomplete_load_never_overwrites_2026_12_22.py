"""A state file that did not load completely is never overwritten.

Found on 2026-12-22: one unreadable section stopped the load half way, the
runtime started without its 29 sources and the first autosave erased them.
"""
import threading

from core import persistence
from core import state_manager as sm


def _restore(monkeypatch, tmp_path, loaded, content):
    state = sm.get_state()
    path = tmp_path / "state.json"
    if content is not None:
        path.write_text(content)
    monkeypatch.setattr(persistence, "SAVE_PATH", str(path))
    monkeypatch.setattr(sm, "load_state", lambda *a, **k: loaded)
    monkeypatch.setattr(state, "load_incomplete", False, raising=False)
    state.restore()
    return state, path


def test_a_half_read_file_is_not_replaced_even_at_shutdown(monkeypatch, tmp_path):
    state, path = _restore(monkeypatch, tmp_path, False, '{"sources": "29"}')
    assert state.load_incomplete is True
    state.persist(force=True)
    sm._save_done.wait(10)
    assert path.read_text() == '{"sources": "29"}'


def test_a_first_start_can_still_save(monkeypatch, tmp_path):
    state, _ = _restore(monkeypatch, tmp_path, False, None)
    assert state.load_incomplete is False


def test_a_save_is_signalled_before_the_next_one_may_start(monkeypatch, tmp_path):
    """Otherwise the late signal ends the wait for the save that follows."""
    state = sm.get_state()
    seen = []

    class Lock:
        def __init__(self):
            self._lock = threading.Lock()

        def acquire(self, *a, **k):
            return self._lock.acquire(*a, **k)

        def locked(self):
            return self._lock.locked()

        def release(self):
            seen.append(sm._save_done.is_set())
            self._lock.release()

    monkeypatch.setattr(persistence, "SAVE_PATH", str(tmp_path / "state.json"))
    monkeypatch.setattr(sm, "_save_lock", Lock())
    monkeypatch.setattr(sm, "_save_incremental", lambda *a, **k: False)
    monkeypatch.setattr(sm, "authorize_launch_write", lambda **k: (True, "ok"))
    monkeypatch.setattr(state, "load_incomplete", False, raising=False)
    state.persist(force=True)
    assert state.flush(10)
    assert seen == [True]


def test_a_state_with_a_saved_adaptation_loads_completely(monkeypatch, tmp_path):
    """`AdaptationEvent` was not imported, so one adaptation stopped the load."""
    state = sm.get_state()
    path = tmp_path / "state.json"
    monkeypatch.setattr(persistence, "SAVE_PATH", str(path))
    monkeypatch.setattr(sm, "authorize_launch_write", lambda **k: (True, "ok"))
    monkeypatch.setattr(state, "load_incomplete", False, raising=False)
    aid = state.adaptation_tracker.record_adaptation(
        "strategy", "s1", "Strategy one", "modified", reason="measured")
    persistence.mark_dirty("*")
    state.persist(force=True)
    assert state.flush(60) and path.exists()

    state.adaptation_tracker.adaptations.clear()
    state.restore()
    assert state.load_incomplete is False
    assert [(a.id, a.reason) for a in state.adaptation_tracker.adaptations] == [
        (aid, "measured")]
