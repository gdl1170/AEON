"""FASE 5.5 — mandatory tests (5.5.F).

Covers:
  * test_convergence_report_no_side_effects
  * test_legacy_bypass_detected
  * test_shadow_diff_consistent
  * test_revalidation_dry_run_safe
  * test_revalidation_append_only
  * test_pilot_flag_off_keeps_legacy
  * test_consolidation_gate_blocks_missing_provenance
  * test_knowledge_state_remains_authority
"""
from __future__ import annotations

import os

import pytest

from core.candidate_knowledge import (
    STATE_PENDING,
    STATE_REJECTED,
    STATE_VALIDATED,
    CandidateKnowledge,
    CandidateKnowledgeStore,
)
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.evolutionary_memory import EvolutionaryMemory, KnowledgeItem
from core.fase55 import (
    MODE_LEGACY,
    LegacyConsolidationDetector,
    PilotSafetyGate,
    build_convergence_report,
    compute_migration_diff,
    revalidate_candidates_safe,
)
from core.fase54 import run_shadow_knowledge_pipeline
from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
from core.knowledge_facts import Provenance
from core.knowledge_state import KnowledgeState, KnowledgeStateBuilder

DOC = """# Trading Strategy
A momentum strategy buys assets that have recently exhibited strong upward
price movement. The strategy uses a lookback window of 20 days.
"""


# ── helpers ──
def _candidate(store, subj, pred, obj, state=STATE_PENDING,
               source="file:doc.py", source_reliability=0.9, provenance=True):
    c = CandidateKnowledge(
        subject=subj, predicate=pred, object=obj,
        source=source, state=state, source_reliability=source_reliability,
        extraction_confidence=0.9,
    )
    if provenance:
        c.provenance = [Provenance(source=source, excerpt="evidence")]
    store._candidates[c.id] = c
    return c


def test_convergence_report_no_side_effects():
    kg = EnhancedKnowledgeGraph()
    store = CandidateKnowledgeStore()
    before_nodes = len(kg.nodes)
    before_total = store.total()
    rep = build_convergence_report(
        store, kg, legacy_path_used=True, knowledge_path_used=False)
    assert rep.legacy_path_used is True
    assert rep.knowledge_path_used is False
    assert rep.consolidation_allowed is False
    # NO side effects: nothing written to KG or store.
    assert len(kg.nodes) == before_nodes
    assert store.total() == before_total


def test_legacy_bypass_detected():
    det = LegacyConsolidationDetector()
    det.record(point="web_files")
    rec = det.records()[0]
    assert rec.missing_candidate_id is True
    assert rec.missing_validation is True
    assert rec.missing_provenance is True
    assert len(det.unsafe_writes()) == 1
    # Detection does not modify anything.
    assert det.count() == 1


def test_shadow_diff_consistent():
    legacy = {"success": True, "candidates_validated": 0}
    shadow = run_shadow_knowledge_pipeline(DOC)
    det = LegacyConsolidationDetector()
    det.record(point="web_files")
    diff = compute_migration_diff(
        legacy_output=legacy, knowledge_output=shadow, detector=det)
    # consistency: candidates split fully into validated + failures
    assert diff.added_by_new_pipeline >= 0
    assert diff.missing_validation == shadow.validation_failures
    assert diff.unsafe_consolidations_detected == 1
    # read-only
    assert len(legacy) == 2


def test_revalidation_dry_run_safe():
    store = CandidateKnowledgeStore()
    _candidate(store, "Roma", "is_a", "citta", state=STATE_REJECTED)
    _candidate(store, "Py", "is_a", "lingua", state=STATE_VALIDATED)
    r = revalidate_candidates_safe(store, dry_run=True)
    assert r["scanned"] == 2
    assert r["eligible"] == 2
    assert r["already_validated"] == 1
    assert r["rejected"] == 1
    assert r["would_promote"] == 1
    # dry_run: NO history appended, NO state change.
    for c in store.all():
        assert not getattr(c, "validation_history", [])
        assert c.state in (STATE_REJECTED, STATE_VALIDATED)


def test_revalidation_append_only():
    store = CandidateKnowledgeStore()
    c = _candidate(store, "Roma", "is_a", "citta", state=STATE_REJECTED)
    c.validation_history.append({
        "ts": 1.0, "outcome": "previous", "reason": "old", "confidence": 0.0,
    })
    first = revalidate_candidates_safe(store, dry_run=False)
    assert len(c.validation_history) == 2
    # original run untouched and first.
    assert c.validation_history[0]["ts"] == 1.0
    assert c.validation_history[0]["outcome"] == "previous"
    assert c.validation_history[1]["outcome"] == "rechecked"
    # state NOT auto-promoted (append-only, no automatic promotion).
    assert c.state == STATE_REJECTED


def test_pilot_flag_off_keeps_legacy():
    os.environ.pop("KNOWLEDGE_PIPELINE_SAFE_PILOT", None)
    os.environ.pop("KNOWLEDGE_PIPELINE_UPLOAD_ENABLED", None)
    os.environ.pop("KNOWLEDGE_PIPELINE_SHADOW", None)
    os.environ.pop("KNOWLEDGE_PIPELINE_PILOT_DOMAINS", None)
    gate = PilotSafetyGate.from_env()
    assert gate.safe_pilot is False
    assert gate.mode_for("trading") == MODE_LEGACY
    assert gate.consolidation_allowed("trading") is True


def test_consolidation_gate_blocks_missing_provenance():
    ks = KnowledgeState(domain="d")
    assert ks.consolidation_write_allowed(
        candidate_id="c1", candidate_state=STATE_VALIDATED,
        has_provenance=False, kg_verified=True) is False


def test_knowledge_state_remains_authority():
    # Memory knowledge alone must not raise KnowledgeState consolidation.
    import numpy as np
    mem = EvolutionaryMemory()
    mem.consolidated.add(KnowledgeItem(
        id="m1", content="fragment", embedding=np.zeros(64),
        confidence=0.9, creation_time=1.0, last_access=1.0,
        access_count=1, source="file:x.py", verified=True))
    store = CandidateKnowledgeStore()
    kg = EnhancedKnowledgeGraph()
    ks = KnowledgeStateBuilder.build("d", candidate_store=store, knowledge_graph=kg)
    assert ks.consolidation == 0.0


def test_pilot_gate_resolves_modes_and_default_legacy():
    from core.fase55 import (
        MODE_BLOCK,
        MODE_PILOT,
        MODE_SHADOW,
        MODE_LEGACY,
    )
    # default (all flags off) -> legacy
    g0 = PilotSafetyGate()
    assert g0.mode_for("anything") == MODE_LEGACY
    # safe pilot on + enabled + authorized domain -> PILOT
    g_p = PilotSafetyGate(safe_pilot=True, enabled=True, pilot_domains=["trading"])
    assert g_p.mode_for("trading") == MODE_PILOT
    assert g_p.consolidation_allowed("trading") is True
    # enabled WITHOUT safe pilot -> BLOCK for any domain (no unverified writes)
    g_b = PilotSafetyGate(safe_pilot=False, enabled=True)
    assert g_b.mode_for("trading") == MODE_BLOCK
    assert g_b.consolidation_allowed("trading") is False
    # shadow -> SHADOW
    g_s = PilotSafetyGate(shadow=True)
    assert g_s.mode_for("x") == MODE_SHADOW


def test_consolidation_gate_blocks_missing_each_element():
    ks = KnowledgeState(domain="d")
    full = dict(candidate_id="c1", candidate_state=STATE_VALIDATED,
                has_provenance=True, kg_verified=True)
    assert ks.consolidation_write_allowed(**full) is True
    # remove each element one at a time -> denied.
    assert ks.consolidation_write_allowed(**{**full, "candidate_id": None}) is False
    assert ks.consolidation_write_allowed(
        **{**full, "candidate_state": STATE_PENDING}) is False
    assert ks.consolidation_write_allowed(**{**full, "has_provenance": False}) is False
    assert ks.consolidation_write_allowed(**{**full, "kg_verified": False}) is False