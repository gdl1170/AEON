"""Audit F5-01/F5-02 — snapshot-coverage invariants (FASE 1 · persistenza).

Guarantees:
  1. A state missing CRITICAL_SECTIONS never *silently* wins recovery over a
     complete candidate (tiered ranking).
  2. An incomplete candidate remains eligible as the ONLY option (lose-lose
     fail-closed fallback) but the recovery emits an explicit PARTIAL_RESTORE
     error so the operator is never left without knowledge of the loss.
  3. Boot-time observability: STATE_INCOMPLETE + JOURNAL_MISMATCH warnings.
  4. Journal <-> state hash crosscheck (journal_consistency).
"""
from __future__ import annotations

import json
import logging
import os

import pytest

from core.persistence_safety import (
    CRITICAL_SECTIONS,
    StateOutcome,
    assess_backup,
    atomic_write,
    journal_consistency,
    missing_critical_sections,
    recovery_transaction,
    select_recovery_candidate,
)


def _complete_payload(n: int = 0) -> str:
    """Schema-valid full-canonical skeleton covering ALL critical sections."""
    data = {
        "_meta": {"schema_version": 2, "state_version": 1},
        "evolutionary_memory": {
            "ephemeral": [],
            "consolidated": {str(i): {"id": str(i), "content": f"c{i}"}
                             for i in range(n)},
        },
        "system_state": {"neuron_count": n + 1},
        "knowledge_graph": {"nodes": [], "edges": []},
        "candidate_knowledge": {"candidates": []},
    }
    for k in [k for k in CRITICAL_SECTIONS
              if k not in ("_meta", "evolutionary_memory")]:
        data[k] = {}
    return json.dumps(data, separators=(",", ":"))


def _lossy_payload(n: int = 0) -> str:
    """The real 37-key-era shape: schema-valid but mutilated (no ontology,
    no strategy stores, no _meta) — exactly the pinned baks from 12-08."""
    return json.dumps({
        "evolutionary_memory": {
            "ephemeral": [],
            "consolidated": {str(i): {"id": str(i), "content": f"c{i}"}
                             for i in range(n)},
        },
        "system_state": {"neuron_count": n + 1},
    }, separators=(",", ":"))


class TestCoverageDetector:
    def test_minimal_payload_missing_flagged(self):
        miss = missing_critical_sections(json.loads(_lossy_payload()))
        assert "knowledge_graph" in miss
        assert "ontology_engine" in miss
        assert "strategy_exploration_policy" in miss
        assert "strategy_comparison_store" in miss
        assert "_meta" in miss

    def test_complete_payload_has_no_missing(self):
        assert missing_critical_sections(json.loads(_complete_payload())) == []

    @pytest.mark.skipif(
        not __import__("os").path.exists("state.json"),
        reason="canonical state.json not present",
    )
    def test_current_canonical_covers_all_critical(self):
        with open("state.json") as f:
            data = json.load(f)
        assert missing_critical_sections(data) == []

    @pytest.mark.skipif(
        not __import__("os").path.exists(
            "state.json.degraded_1_2mb_19_19_27.save"),
        reason="degraded artifact not present",
    )
    def test_degraded_artifact_flagged_lossy(self):
        with open("state.json.degraded_1_2mb_19_19_27.save") as f:
            data = json.load(f)
        miss = missing_critical_sections(data)
        assert "strategy_comparison_store" in miss
        assert "strategy_exploration_policy" in miss


class TestTieredBackupRanking:
    def test_complete_beats_richer_lossy(self, tmp_path):
        p = str(tmp_path / "state.json")
        complete = str(p) + ".bak.complete"
        lossy_rich = str(p) + ".bak.lossy"
        atomic_write(complete, _complete_payload(2))          # all sections
        atomic_write(lossy_rich, _lossy_payload(100))          # rich, mutilato
        best = select_recovery_candidate([lossy_rich, complete])
        assert os.path.basename(best.path) == "state.json.bak.complete"
        assert best.complete is True
        assert best.missing == []

    def test_lossy_reference_backup_ranked_below_any_complete(self, tmp_path):
        p = str(tmp_path / "state.json")
        lossy_path = str(p) + ".bak.lossy37"
        with open(lossy_path, "w") as f:
            f.write(_lossy_payload(1000))
        complete_path = str(p) + ".bak.complete"
        atomic_write(complete_path, _complete_payload(2))
        a_lossy = assess_backup(lossy_path)
        assert a_lossy.complete is False
        assert a_lossy.missing  # mutilated despite 1000 consolidated items
        best = select_recovery_candidate([lossy_path, complete_path])
        assert os.path.basename(best.path) == "state.json.bak.complete"

    def test_incomplete_only_candidate_still_selected(self, tmp_path):
        """Lose-lose fallback preserved: partial-only recovery still works."""
        p = tmp_path / "state.json"
        p.write_text("garbage current")
        atomic_write(str(p) + ".bak.only", _complete_payload(0))
        # strip the critical sections to reproduce a mutilated-only option
        path_bak = str(p) + ".bak.only"
        import json as _j
        d = _j.loads(open(path_bak).read())
        for k in list(d.keys()):
            if k in CRITICAL_SECTIONS:
                d.pop(k)
        d["evolutionary_memory"] = {"ephemeral": [], "consolidated": {}}
        d["system_state"] = {"neuron_count": 1}
        with open(path_bak, "w") as f:
            f.write(_j.dumps(d))
        best = select_recovery_candidate([path_bak])
        assert best is not None
        assert best.missing  # lossy
        r = recovery_transaction(str(p), skip_preserve=True)
        assert r.outcome == StateOutcome.RECOVERED

    def test_partial_restore_emits_error_log(self, tmp_path, caplog):
        p = tmp_path / "state.json"
        p.write_text("garbage current")
        bak = str(p) + ".bak.lossy"
        with open(bak, "w") as f:
            f.write(_lossy_payload(3))
        with caplog.at_level(logging.ERROR, logger="aeon"):
            recovery_transaction(str(p), skip_preserve=True)
        assert any("PARTIAL_RESTORE" in r.message for r in caplog.records if r.name == "aeon")

    def test_complete_candidate_logs_recovery_ok(self, tmp_path, caplog):
        p = tmp_path / "state.json"
        p.write_text("garbage current")
        bak = str(p) + ".bak.complete"
        with open(bak, "w") as f:
            f.write(_complete_payload(2))
        with caplog.at_level(logging.INFO, logger="aeon"):
            recovery_transaction(str(p), skip_preserve=True)
        assert any("RECOVERY_CANDIDATE_COMPLETE" in r.message
                   for r in caplog.records if r.name == "aeon")
        assert not any("PARTIAL_RESTORE" in r.message
                       for r in caplog.records if r.name == "aeon")


class TestPrefixRecoveryRegression:
    def test_prefix_still_beats_valid_empty(self, tmp_path):
        """PHASE 1 regression: recoverable prefix must still outrank a
        complete-but-empty valid backup (richness tier, both incomplete)."""
        p = str(tmp_path / "state.json")
        rich_bak = str(p) + ".bak.rich"
        with open(rich_bak, "wb") as f:
            f.write(_complete_payload(100).encode() + b"\n{garbage")
        empty_bak = str(p) + ".bak.empty"
        # empty-bak rendered incomplete to match real 37-key era semantics
        with open(empty_bak, "w") as f:
            f.write(_lossy_payload(0))
        best = select_recovery_candidate([rich_bak, empty_bak])
        assert best is not None
        assert os.path.basename(best.path) == "state.json.bak.rich"

    def test_prefix_complete_beats_empty_incomplete(self, tmp_path):
        """New tier: a complete prefix beats any incomplete candidate."""
        p = str(tmp_path / "state.json")
        rich_bak = str(p) + ".bak.richprefix"
        # complete payload truncated: parse.full=False but ALL critical sections
        # are inside the prefix -> missing_critical_sections sees them.
        with open(rich_bak, "wb") as f:
            f.write(_complete_payload(10).encode() + b"\n{garbage")
        empty_bak = str(p) + ".bak.empty"
        with open(empty_bak, "w") as f:
            f.write(_lossy_payload(0))
        best = select_recovery_candidate([rich_bak, empty_bak])
        assert os.path.basename(best.path) == "state.json.bak.richprefix"


class TestJournalConsistency:
    def test_matching_journal_ok(self, tmp_path):
        p = str(tmp_path / "state.json")
        h = atomic_write(p, _complete_payload())
        jp = p + ".manifest.json"
        with open(jp, "w") as f:
            json.dump({"writes": [{
                "content_hash": h, "state_version": 1, "writer": "test",
            }]}, f)
        jc = journal_consistency(p, journal_path=jp)
        assert jc["known"] is True
        assert jc["ok"] is True
        assert jc["last_hash"] == h

    def test_detects_mismatch(self, tmp_path):
        p = str(tmp_path / "state.json")
        h = atomic_write(p, _complete_payload())
        jp = p + ".manifest.json"
        with open(jp, "w") as f:
            json.dump({"writes": [{
                "content_hash": h, "state_version": 1, "writer": "test",
            }]}, f)
        # simulate a subsequent out-of-band write without a journal entry
        with open(p, "w") as f:
            f.write(_complete_payload(7))
        jc = journal_consistency(p, journal_path=jp)
        assert jc["known"] is True
        assert jc["ok"] is False
        assert jc["last_hash"] == h
        assert jc["current_hash"] != h

    def test_absent_journal_unknown(self, tmp_path):
        p = str(tmp_path / "state.json")
        atomic_write(p, _complete_payload())
        jc = journal_consistency(p, journal_path=str(tmp_path / "nope.json"))
        assert jc["known"] is False

    def test_recovery_transaction_warns_state_incomplete(self, tmp_path, caplog):
        p = tmp_path / "state.json"
        with open(p, "w") as f:
            f.write(_lossy_payload(1))
        with caplog.at_level(logging.WARNING, logger="aeon"):
            recovery_transaction(str(p), skip_preserve=True)
        assert any("STATE_INCOMPLETE" in r.message
                   for r in caplog.records if r.name == "aeon")
