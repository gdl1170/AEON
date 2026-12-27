"""State restore resilience — PHASE 2 contract.

PHASE 2 replaces the legacy "fails soft into DEGRADED and keeps serving" design
(which this module previously asserted but was never implemented: no
`_restore_blocking`, no `degraded`, sync `restore`) with the fail-closed rule:

    RECOVERY FAILURE  !=  VALID EMPTY STATE

A corrupted/missing-with-no-valid-backup state must RAISE (RecoveryRequired) so
the runtime HALTS instead of booting empty. An absent state file (MISSING) is
still a legitimate fresh start.
"""

from core.state_manager import AEONState, get_state


class TestRestoreContract:
    def test_restore_is_sync(self):
        # The runtime boots with a synchronous restore; async was never
        # implemented and is not part of the PHASE 2 contract.
        import inspect
        assert not inspect.iscoroutinefunction(AEONState.restore)

    def test_restore_returns_bool(self):
        gs = get_state()
        gs.reset()
        result = gs.restore()
        assert isinstance(result, bool)

    def test_corrupt_state_raises_recovery_required(self, monkeypatch, tmp_path):
        """A corrupted state with no valid backup must HALT, not degrade."""
        import core.persistence as persistence_mod

        target = tmp_path / "state.json"
        target.write_text("{not valid json")
        monkeypatch.setattr(persistence_mod, "SAVE_PATH", str(target))

        from core.persistence_safety import RecoveryRequired
        gs = get_state()
        gs.reset()
        try:
            gs.restore()
        except RecoveryRequired:
            pass
        else:
            raise AssertionError("corrupt state must raise RecoveryRequired")
