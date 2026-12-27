"""RUNTIME EVOLUTION MEASUREMENT — I-REM invariant suite.

Closes GAP #1 of RUNTIME_EVOLUTION_CONTINUITY_AUDIT.md: for ALREADY-KNOWN
concepts the FIRST natural reuse had no ``before`` baseline, so the outcome
was INSUFFICIENT and ``success_rate`` was never measurable. This suite proves
that the pre-use baseline (a REAL snapshot of the concept's own stored KG
state, persisted with provenance) makes the first reuse MEASURED, that
insufficient/neutral are distinct from failure and never lower the success
rate, and that consolidation still requires real longitudinal evidence.

Invariants:
- I-REM-1  FIRST REUSE IS MEASURED: an already-known concept's first natural
           reuse gets a real BEFORE from the persisted pre-use baseline.
- I-REM-2  BASELINE PROVENANCE: the baseline carries measure/source/strategy/
           context/knowledge_ids + query provenance, persisted on disk.
- I-REM-3  POSITIVE OUTCOME MEASURED: after > baseline → positive → success.
- I-REM-4  NEGATIVE OUTCOME MEASURED: after < baseline → negative → failure.
- I-REM-5  NEUTRAL OUTCOME MEASURED: after == baseline → neutral, never failure.
- I-REM-6  INSUFFICIENT ≠ FAILURE: an event with no before/after is counted
           insufficient, never success/failure/neutral.
- I-REM-7  INSUFFICIENT/NEUTRAL DON'T LOWER SUCCESS RATE: only measured
           positive/negative feed the rate.
- I-REM-8  SUCCESS RATE NOT MEASURABLE: with zero measured pos/neg outcomes
           success_rate is None (NOT MEASURABLE), never a fabricated 0.0.
- I-REM-9  CONSOLIDATION GATE: LEVEL 4 still requires uses≥3 ∧ success_rate≥
           0.60 ∧ (contexts≥2 ∨ sessions≥2) — no extra thresholds.
- I-REM-10 RESTART PERSISTENCE: baseline + measured outcomes survive reload.
- I-REM-11 REAL NEGATIVE LEARNING: repeated measured negatives keep failed
           uses and lower the effective confidence (decay ≠ deletion).
- I-REM-12 PROVENANCE AFTER RESTART: baseline/outcome/ledger keep source,
           query, knowledge_id after reload.
- I-REM-13 LEDGER APPEND-ONLY: H(t+1) ⊇ H(t) after reload + new evidence.
- I-REM-14 UR E2E VIA _emit_knowledge_reuse: the REAL runtime hook turns the
           first natural reuse of Ultimate Raspberry into a measured event.
- I-REM-15 NO FABRICATED EVOLUTION: neutral/insufficient-only evidence never
           reaches LEVEL 4/5; EVOLUTION NOT VERIFIED is an honest result.
"""
import inspect
import json
import os
import tempfile
from typing import Any, Dict

from core.behavioral_adaptation import (
    BehavioralAdaptationEngine,
    ReasoningPolicyStore,
)
from core.cognitive_adaptation import CognitiveAdaptationStore
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.evolutionary_continuity import (
    MIN_CONSOLIDATION_USES,
    MIN_SUCCESS_RATE,
    EvolutionContinuityStore,
)
from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
from core.knowledge_reuse import (
    SIGN_INSUFFICIENT,
    SIGN_NEGATIVE,
    SIGN_NEUTRAL,
    SIGN_POSITIVE,
    STAGE_USED_IN_RESPONSE,
    KnowledgeReuseStore,
    measure_reuse_outcome,
)
from core.source_continuum import SourceContinuum
from tests.test_source_assimilation_ultimate_raspberry import UR_CORPUS

CONCEPT = "Ultimate Raspberry"


def _make_kae() -> KnowledgeAcquisitionEngine:
    return KnowledgeAcquisitionEngine(knowledge_graph=EnhancedKnowledgeGraph())


def _rig(tmp: str) -> Dict[str, Any]:
    reuse = KnowledgeReuseStore(data_dir=tmp)
    sc = SourceContinuum(acquisition=_make_kae(), gap_store=None)
    sc.knowledge_reuse = reuse
    adaptation = CognitiveAdaptationStore(data_dir=tmp)
    adaptation.set_reuse_store(reuse)
    adaptation.set_graph(sc.acquisition._kg)
    policy = ReasoningPolicyStore(data_dir=tmp)
    eng = BehavioralAdaptationEngine(event_bus=None, data_dir=tmp)
    eng.set_reuse_store(reuse)
    eng.set_adaptation_store(adaptation)
    eng.set_reasoning_policy(policy)
    continuity = EvolutionContinuityStore(event_bus=None, data_dir=tmp)
    continuity.set_reuse_store(reuse)
    continuity.set_adaptation_store(adaptation)
    continuity.set_behavioral_engine(eng)
    continuity.set_reasoning_policy(policy)
    return {"sc": sc, "reuse": reuse, "adaptation": adaptation,
            "policy": policy, "eng": eng, "continuity": continuity}


def _assimilate_ur(rig: Dict[str, Any], origin: str = "rem_ur.pdf"):
    sc = rig["sc"]
    rec = sc.register_source("", origin=origin, source_type="file",
                             units=list(UR_CORPUS))
    sc.process_source(rec.source_id, max_units=len(UR_CORPUS))
    kg = sc.acquisition._kg
    node = next((n for n in getattr(kg, "nodes", {}).values()
                 if getattr(n, "label", "") == CONCEPT), None)
    assert node is not None
    return node, rec


def _cycle(rig: Dict[str, Any], node: Any, rec: Any,
           query_id: str, before: float, after: float,
           feed_policy: bool = True) -> Dict[str, Any]:
    """The NORMAL runtime cycle over the wired stores (real event, real
    adaptation, real continuity observation) — mirrors
    state_manager._on_knowledge_reuse_event."""
    ev = rig["reuse"].record_usage(
        concept_label=CONCEPT, concept_id=node.id,
        source_id=rec.source_id, query_id=query_id, query=query_id,
        retrieval_score=0.6, stage=STAGE_USED_IN_RESPONSE,
        confidence_before=before, confidence_after=after,
        error_before=None if after is None else 1.0 - after,
        error_after=None if before is None else 1.0 - before,
        doubt_before=None if after is None else 1.0 - after,
        doubt_after=None if before is None else 1.0 - before,
        reasoning_quality_before=before, reasoning_quality_after=after)
    assert ev is not None
    rig["adaptation"].apply_reuse_outcome(dict(ev))
    # strategy learning (mirror state_manager._on_knowledge_reuse_event)
    if feed_policy:
        from core.behavioral_adaptation import (
            _sign_from_confidence,
            outcome_quality,
        )
        sign = _sign_from_confidence(before, after)
        quality = outcome_quality(sign, before, after, evidence_strength=1.0)
        rig["policy"].record_outcome(CONCEPT, "MEMORY_DEDUCTION",
                                     sign=sign, quality=quality,
                                     event_id=ev["event_id"],
                                     source_id=rec.source_id)
    rig["eng"].decide(CONCEPT, trigger="knowledge_reuse")
    return rig["continuity"].observe(
        CONCEPT, meta={"trigger": "knowledge_reuse",
                       "mode": "used_in_response",
                       "source_id": rec.source_id, "session_id": "s1"})


def _reload(tmp: str) -> Dict[str, Any]:
    rig = _rig(tmp)
    assert rig["continuity"].reloaded_from_disk
    return rig


# ── I-REM-1: first reuse of an already-known concept is MEASURED ────────
def test_i_rem_1_first_reuse_measured():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    # wire the isolated store into the real runtime hook (same attribute the
    # state manager populates — no mock, just the real store object)
    from api.routes._shared import _sm
    saved = _sm.knowledge_reuse
    _sm.knowledge_reuse = rig["reuse"]
    try:
        from api.routes.ask import _emit_knowledge_reuse
        _emit_knowledge_reuse(
            "Che cos'è Ultimate Raspberry?", "rem1_q1", 0.743, 0.0771, 0.05,
            0.923, {"resolved_concepts": ["ultimate raspberry"],
                    "knowledge_status": "domain_knowledge",
                    "reasoning_path": ["reasoning_module_deduce"],
                    "answer": "Ultimate Raspberry is a tiny computer",
                    "entities": ["Ultimate Raspberry"]},
            [{"label": CONCEPT, "concept_id": node.id, "confidence": 0.8,
              "sources": [rec.source_id]}])
    finally:
        _sm.knowledge_reuse = saved
    evs = [e for e in rig["reuse"].use_events(CONCEPT)]
    assert evs, "no reuse event recorded"
    first = evs[0]
    assert first["confidence_before"] is not None, "before must be measured"
    assert first["confidence_after"] == 0.743
    out = measure_reuse_outcome(
        {"confidence": first["confidence_before"]},
        {"confidence": first["confidence_after"]},
        evidence=first)
    assert out["measured"] is True, out
    assert out["sign"] in (SIGN_POSITIVE, SIGN_NEGATIVE, SIGN_NEUTRAL), out


# ── I-REM-2: baseline provenance persisted ──────────────────────────────
def test_i_rem_2_baseline_provenance_persisted():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    b = rig["reuse"].record_baseline(
        CONCEPT, confidence=0.8, retrieval_score=0.8,
        strategy="MEMORY_DEDUCTION",
        context={"knowledge_status": "domain_knowledge"},
        knowledge_ids=[node.id], source_id=rec.source_id,
        query="q?", query_id="rem2_q1")
    assert b["provenance"]["measure"] == "pre_use_baseline"
    assert b["provenance"]["source"] == "kg_node_state"
    assert b["strategy"] == "MEMORY_DEDUCTION"
    assert b["knowledge_ids"] == [node.id]
    assert os.path.exists(os.path.join(tmp, "knowledge_reuse.json"))
    disk = json.load(open(os.path.join(tmp, "knowledge_reuse.json")))
    assert disk.get("baselines", {}).get(CONCEPT, {}).get("confidence") == 0.8


# ── I-REM-3: positive outcome → success ─────────────────────────────────
def test_i_rem_3_positive_outcome_measured():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    rig["reuse"].record_baseline(CONCEPT, confidence=0.3, retrieval_score=0.3)
    out = measure_reuse_outcome({"confidence": 0.3}, {"confidence": 0.85},
                                evidence={"concept_label": CONCEPT})
    assert out["measured"] and out["sign"] == SIGN_POSITIVE
    _cycle(rig, node, rec, "rem3_q1", 0.3, 0.85)
    counts = rig["adaptation"]._success_failure_counts(CONCEPT)
    assert counts["successful"] >= 1
    assert counts["failed"] == 0


# ── I-REM-4: negative outcome → failure ─────────────────────────────────
def test_i_rem_4_negative_outcome_measured():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    rig["reuse"].record_baseline(CONCEPT, confidence=0.8, retrieval_score=0.8)
    out = measure_reuse_outcome({"confidence": 0.8}, {"confidence": 0.5},
                                evidence={"concept_label": CONCEPT})
    assert out["measured"] and out["sign"] == SIGN_NEGATIVE
    _cycle(rig, node, rec, "rem4_q1", 0.8, 0.5)
    counts = rig["adaptation"]._success_failure_counts(CONCEPT)
    assert counts["failed"] >= 1
    assert counts["successful"] == 0


# ── I-REM-5: neutral outcome, never failure ─────────────────────────────
def test_i_rem_5_neutral_outcome_not_failure():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    _cycle(rig, node, rec, "rem5_q1", 0.743, 0.743)
    counts = rig["adaptation"]._success_failure_counts(CONCEPT)
    assert counts["neutral"] >= 1
    assert counts["failed"] == 0
    assert counts["successful"] == 0
    # the neutral event has a real before/after → measured
    evs = rig["reuse"].use_events(CONCEPT)
    assert all(e["confidence_before"] is not None for e in evs)


# ── I-REM-6: insufficient ≠ failure/neutral/success ─────────────────────
def test_i_rem_6_insufficient_not_failure():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    # an engaged event WITHOUT any before/after pair (no baseline possible)
    ev = rig["reuse"].record_usage(
        concept_label=CONCEPT, concept_id=node.id, source_id=rec.source_id,
        query_id="rem6_q1", query="q?", retrieval_score=0.6,
        stage=STAGE_USED_IN_RESPONSE,
        confidence_before=None, confidence_after=None,
        error_before=None, error_after=None,
        doubt_before=None, doubt_after=None)
    out = measure_reuse_outcome(
        {"confidence": ev["confidence_before"]},
        {"confidence": ev["confidence_after"]},
        evidence=ev)
    assert out["measured"] is False
    assert out["sign"] == SIGN_INSUFFICIENT
    rig["adaptation"].apply_reuse_outcome(dict(ev))
    counts = rig["adaptation"]._success_failure_counts(CONCEPT)
    assert counts["insufficient"] >= 1
    assert counts["successful"] == 0
    assert counts["failed"] == 0
    assert counts["neutral"] == 0


# ── I-REM-7/8: success rate only from measured pos/neg; None = NOT MEASURABLE
def test_i_rem_7_8_success_rate_semantics():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    # all neutral → success_rate None (NOT MEASURABLE), never fabricated 0.0
    for i in range(2):
        _cycle(rig, node, rec, f"rem78_n{i}", 0.743, 0.743)
    ev = rig["continuity"]._evidence(CONCEPT)
    assert ev["success_rate"] is None, ev
    # insufficient does not lower the rate either
    rig["reuse"].record_usage(
        concept_label=CONCEPT, concept_id=node.id, source_id=rec.source_id,
        query_id="rem78_ins", query="q?", retrieval_score=0.6,
        stage=STAGE_USED_IN_RESPONSE,
        confidence_before=None, confidence_after=None)
    rig["continuity"].observe(CONCEPT, meta={"trigger": "knowledge_reuse"})
    ev2 = rig["continuity"]._evidence(CONCEPT)
    assert ev2["success_rate"] is None, ev2
    assert ev2["insufficient"] >= 1
    # a single real positive makes the rate measurable
    _cycle(rig, node, rec, "rem78_pos", 0.3, 0.9)
    ev3 = rig["continuity"]._evidence(CONCEPT)
    assert ev3["success_rate"] is not None
    assert ev3["success_rate"] >= 1.0 or ev3["success_rate"] > 0.0


# ── I-REM-9: consolidation gate unchanged (no extra thresholds) ─────────
def test_i_rem_9_consolidation_gate_exact():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    for i, (b, a) in enumerate([(0.3, 0.85), (0.4, 0.9), (0.5, 0.95)]):
        _cycle(rig, node, rec, f"rem9_q{i}", b, a, feed_policy=False)
    c = rig["continuity"]
    lv = c.evolution_level(CONCEPT)
    g = lv["gates"]["consolidated"]
    assert g["uses"]["need"] == MIN_CONSOLIDATION_USES
    assert g["success_rate"]["need"] == MIN_SUCCESS_RATE
    assert g["contexts_seen"]["ok"] or g["sessions_seen"]["ok"]
    assert lv["level"] == 4, lv
    # without a real positive-only track, the honest level is ≤ 4
    assert lv["level"] < 5


# ── I-REM-10: baseline + measured outcomes survive restart ──────────────
def test_i_rem_10_restart_persistence():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    rig["reuse"].record_baseline(CONCEPT, confidence=0.8, retrieval_score=0.8)
    _cycle(rig, node, rec, "rem10_q1", 0.8, 0.743)
    _cycle(rig, node, rec, "rem10_q2", 0.743, 0.743)
    counts_before = rig["adaptation"]._success_failure_counts(CONCEPT)
    bl_before = rig["reuse"].baseline(CONCEPT)
    assert bl_before is not None

    rig2 = _reload(tmp)
    bl_after = rig2["reuse"].baseline(CONCEPT)
    assert bl_after is not None, "baseline must survive restart"
    assert bl_after["confidence"] == bl_before["confidence"]
    counts_after = rig2["adaptation"]._success_failure_counts(CONCEPT)
    assert counts_after == counts_before, "measured outcomes must survive"
    ev2 = rig2["continuity"]._evidence(CONCEPT)
    assert ev2["uses"] >= 2
    # a reuse after restart is still measured against the real baseline
    _cycle(rig2, node, rec, "rem10_q3", 0.743, 0.743)
    counts_after2 = rig2["adaptation"]._success_failure_counts(CONCEPT)
    assert counts_after2["neutral"] >= counts_after["neutral"]


# ── I-REM-11: real negative learning (decay ≠ deletion) ─────────────────
def test_i_rem_11_real_negative_learning():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    rig["reuse"].record_baseline(CONCEPT, confidence=0.9, retrieval_score=0.9)
    for i in range(3):
        _cycle(rig, node, rec, f"rem11_q{i}", 0.9, 0.4)
    counts = rig["adaptation"]._success_failure_counts(CONCEPT)
    assert counts["failed"] >= 3
    ld = rig["adaptation"].compute_learning_delta(CONCEPT)
    assert ld["failed_uses"] >= 3
    # effective confidence dropped (real negative learning) or revalidation
    state = rig["adaptation"]._adaptations.get(CONCEPT, {})
    assert state.get("revalidation_required") is True or \
        float(state.get("confidence_effective") or 1.0) < 0.9
    # the negative history is preserved in the ledger, never deleted
    assert len(rig["continuity"].events(CONCEPT)) >= 3


# ── I-REM-12: provenance after restart ──────────────────────────────────
def test_i_rem_12_provenance_after_restart():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    rig["reuse"].record_baseline(
        CONCEPT, confidence=0.8, retrieval_score=0.8,
        knowledge_ids=[node.id], source_id=rec.source_id,
        query="provenance?", query_id="rem12_q1")
    _cycle(rig, node, rec, "rem12_q2", 0.8, 0.9)
    rig2 = _reload(tmp)
    bl = rig2["reuse"].baseline(CONCEPT)
    assert bl["source_id"] == rec.source_id
    assert bl["query_id"] == "rem12_q1"
    assert bl["knowledge_ids"] == [node.id]
    # ledger entries keep source provenance after restart
    with_source = [e for e in rig2["continuity"].events(CONCEPT)
                   if e.get("source_id")]
    assert len(with_source) >= 1


# ── I-REM-13: ledger append-only ────────────────────────────────────────
def test_i_rem_13_ledger_append_only():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    for i, (b, a) in enumerate([(0.3, 0.85), (0.4, 0.9), (0.5, 0.95)]):
        _cycle(rig, node, rec, f"rem13_q{i}", b, a)
    h0 = [e["event_id"] for e in rig["continuity"].events(CONCEPT)]
    rig2 = _reload(tmp)
    h1 = [e["event_id"] for e in rig2["continuity"].events(CONCEPT)]
    assert set(h0) <= set(h1), "H(t+1) ⊇ H(t) after reload"
    _cycle(rig2, node, rec, "rem13_qA", 0.5, 0.95)
    h2 = [e["event_id"] for e in rig2["continuity"].events(CONCEPT)]
    assert set(h1) <= set(h2)


# ── I-REM-14: UR E2E via the real runtime hook ──────────────────────────
def test_i_rem_14_ur_e2e_runtime_hook():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    from api.routes._shared import _sm
    saved = _sm.knowledge_reuse
    _sm.knowledge_reuse = rig["reuse"]
    try:
        from api.routes.ask import _emit_knowledge_reuse
        # the first natural reuse: no FASE-A baseline, knowledge already known
        _emit_knowledge_reuse(
            "Che cos'è Ultimate Raspberry?", "rem14_q1", 0.743, 0.0771, 0.05,
            0.923, {"resolved_concepts": ["ultimate raspberry"],
                    "knowledge_status": "domain_knowledge",
                    "reasoning_path": ["reasoning_module_deduce"],
                    "answer": "Ultimate Raspberry is a tiny computer",
                    "entities": ["Ultimate Raspberry"]},
            [{"label": CONCEPT, "concept_id": node.id, "confidence": 0.8,
              "sources": [rec.source_id]}])
    finally:
        _sm.knowledge_reuse = saved
    # a REAL baseline was persisted from the node's stored state
    bl = rig["reuse"].baseline(CONCEPT)
    assert bl is not None
    assert bl["confidence"] == 0.8
    # the reuse event is now MEASURED (before + after present)
    first = rig["reuse"].use_events(CONCEPT)[0]
    assert first["confidence_before"] == 0.8
    assert first["confidence_after"] == 0.743
    out = measure_reuse_outcome(
        {"confidence": first["confidence_before"]},
        {"confidence": first["confidence_after"]}, evidence=first)
    assert out["measured"] is True
    # the after-outcome is recorded under the SAME canonical label
    assert rig["reuse"].last_outcome(CONCEPT)["confidence"] == 0.743
    # level honestly computed from this real evidence
    c = rig["continuity"]
    c.observe(CONCEPT, meta={"trigger": "knowledge_reuse"})
    lv = c.evolution_level(CONCEPT)
    assert lv["level"] < 5  # never fabricated evolution from one event


# ── I-REM-15: no fabricated evolution from neutral/insufficient only ────
def test_i_rem_15_no_fabricated_evolution():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    # many neutral/insufficient experiences, no measured success
    for i in range(6):
        if i % 2 == 0:
            _cycle(rig, node, rec, f"rem15_q{i}", 0.743, 0.743)
        else:
            rig["reuse"].record_usage(
                concept_label=CONCEPT, concept_id=node.id,
                source_id=rec.source_id, query_id=f"rem15_q{i}", query="q?",
                retrieval_score=0.6, stage=STAGE_USED_IN_RESPONSE,
                confidence_before=None, confidence_after=None)
    rig["continuity"].observe(CONCEPT, meta={"trigger": "knowledge_reuse"})
    lv = rig["continuity"].evolution_level(CONCEPT)
    assert lv["level"] < 4, lv
    assert lv["level"] < 5
    assert lv["active"] is False
    ev = rig["continuity"]._evidence(CONCEPT)
    assert ev["success_rate"] is None  # NOT MEASURABLE, never fabricated 0.0


# ── persistence files exist and are JSON (real disk state) ──────────────
def test_i_rem_persistence_files_real():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    rig["reuse"].record_baseline(CONCEPT, confidence=0.8, retrieval_score=0.8)
    _cycle(rig, node, rec, "rem_pf_q1", 0.8, 0.85)
    for f in ("knowledge_reuse.json", "cognitive_adaptation.json",
              "behavioral_adaptation.json", "reasoning_policy.json",
              "evolutionary_continuity.json"):
        p = os.path.join(tmp, f)
        assert os.path.exists(p), f"{f} missing"
        json.load(open(p))


# ── no mocks / no LLM in the measurement path ───────────────────────────
def test_i_rem_no_mock_no_llm():
    from core.knowledge_reuse import KnowledgeReuseStore
    src = inspect.getsource(KnowledgeReuseStore) + \
        inspect.getsource(measure_reuse_outcome)
    assert "mock" not in src.lower()
    assert "openai" not in src.lower() and "anthropic" not in src.lower()
    from api.routes.ask import _emit_knowledge_reuse
    s = inspect.getsource(_emit_knowledge_reuse)
    assert ".add_node" not in s and ".add_edge" not in s
