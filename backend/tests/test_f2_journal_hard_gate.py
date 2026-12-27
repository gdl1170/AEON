"""S2 — boot-time journal crosscheck is observable + hard-gateable.

The journal already logged a warning on mismatch (F5-02); this closes the gap:
the crosscheck result is queryable via boot_verification_report(), surfaced in
state._meta on load, and AEON_ENFORCE_JOURNAL=1 refuses boot on mismatch.
"""
import json

import pytest

from core.persistence_safety import (
    JournalMismatchError,
    StateOutcome,
    boot_verification_report,
    content_hash,
    note_boot_verification_in_meta,
    recovery_transaction,
)


def _payload() -> str:
    return json.dumps({
        "evolutionary_memory": {"ephemeral": [], "consolidated": {}},
        "system_state": {"neuron_count": 1},
        "knowledge_graph": {"nodes": [], "edges": []},
        "candidate_knowledge": {"candidates": []},
    }, separators=(",", ":"))


def _write_manifest(state_path: str, state_hash: str, version: int = 49) -> None:
    manifest = {"writes": [{"state_version": version, "content_hash": state_hash}]}
    with open(state_path + ".manifest.json", "w") as f:
        json.dump(manifest, f)


@pytest.fixture(autouse=True)
def _reset_report():
    from core import persistence_safety as ps
    ps._LAST_BOOT_VERIFICATION.clear()
    ps._LAST_BOOT_VERIFICATION["checked"] = False
    yield


class TestJournalCrosscheckObservable:
    def test_consistent_boot_records_ok_report(self, tmp_path):
        p = str(tmp_path / "state.json")
        open(p, "w").write(_payload())
        _write_manifest(p, content_hash(open(p, "rb").read()))
        r = recovery_transaction(p)
        assert r.outcome in (StateOutcome.VALID, StateOutcome.VALID_EMPTY)
        rep = boot_verification_report()
        assert rep["checked"] is True
        assert rep["ok"] is True
        assert rep["journal_known"] is True

    def test_swap_recorded_as_mismatch_but_boot_not_blocked(self, tmp_path):
        p = str(tmp_path / "state.json")
        open(p, "w").write(_payload())
        _write_manifest(p, content_hash(b"different-bytes"), version=48)
        r = recovery_transaction(p)
        assert r.outcome in (StateOutcome.VALID, StateOutcome.VALID_EMPTY)
        rep = boot_verification_report()
        assert rep["checked"] is True
        assert rep["ok"] is False
        assert rep["reason"] == "content_hash mismatch vs last journal entry"
        assert rep["last_version"] == 48

    def test_mismatch_surfaced_in_state_meta(self, tmp_path):
        p = str(tmp_path / "state.json")
        open(p, "w").write(_payload())
        _write_manifest(p, content_hash(b"different-bytes"), version=48)
        recovery_transaction(p)
        data = {"_meta": {"state_version": 50}}
        note_boot_verification_in_meta(data)
        assert data["_meta"]["boot_verification"] == (
            "content_hash mismatch vs last journal entry"
        )
        state = {"evolutionary_memory": {}, "system_state": {}}
        note_boot_verification_in_meta(state)
        assert state.get("_meta", {}).get("boot_verification")

    def test_clean_boot_injects_nothing(self, tmp_path):
        p = str(tmp_path / "state.json")
        open(p, "w").write(_payload())
        _write_manifest(p, content_hash(open(p, "rb").read()))
        recovery_transaction(p)
        data = {"_meta": {"state_version": 1}}
        note_boot_verification_in_meta(data)
        assert "boot_verification" not in data["_meta"]

    def test_absent_journal_reported_unknown(self, tmp_path):
        p = str(tmp_path / "state.json")
        open(p, "w").write(_payload())
        recovery_transaction(p)
        rep = boot_verification_report()
        assert rep["checked"] is True
        assert rep["journal_known"] is False
        assert rep["ok"] is False
        assert rep["reason"] == "journal absent"


class TestHardGate:
    def test_enforced_journal_mismatch_refuses_boot(self, tmp_path, monkeypatch):
        monkeypatch.setenv("AEON_ENFORCE_JOURNAL", "1")
        p = str(tmp_path / "state.json")
        open(p, "w").write(_payload())
        _write_manifest(p, content_hash(b"different-bytes"), version=48)
        with pytest.raises(JournalMismatchError):
            recovery_transaction(p)

    def test_enforced_journal_consistent_boot_allowed(self, tmp_path):
        p = str(tmp_path / "state.json")
        open(p, "w").write(_payload())
        _write_manifest(p, content_hash(open(p, "rb").read()))
        r = recovery_transaction(p)
        assert r.outcome in (StateOutcome.VALID, StateOutcome.VALID_EMPTY)
