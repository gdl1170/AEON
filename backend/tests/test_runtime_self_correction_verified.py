"""RUNTIME SELF-CORRECTION VERIFIED — I-SCV invariant suite.

Closes RUNTIME_SELF_CORRECTION_VERIFICATION_AUDIT.md by proving the persisted
``SelfCorrectionStore`` episode ledger produces ONLY honest verdicts from the
real runtime evidence chain

    O₀ → L → A → B → O₁ → ΔOutcome

Every value an episode records (outcome_before/after, learning_signal,
adaptation_*, behavior_change, strategy_*, improvement) is copied from the
real wired stores (KnowledgeReuseStore / CognitiveAdaptationStore /
ReasoningPolicyStore / BehavioralAdaptationEngine / EvolutionContinuityStore).
No mocks, no LLM, no synthetic values, no forced verification:
SELF-CORRECTION NOT VERIFIED and INSUFFICIENT EVIDENCE are correct results.

Invariants:
- I-SCV-1  BASELINE REAL: a fresh store reports 0 episodes; the first
           observation with no evidence is INSUFFICIENT (never VERIFIED).
- I-SCV-2  NEGATIVE OUTCOME MEASURED: one real measured pair is recorded with
           the real before/after values and status LEARNING OBSERVED.
- I-SCV-3  NEGATIVE LEARNING SIGN PRESERVED: the learning signal keeps its real
           negative sign (never abs()ed, never flipped).
- I-SCV-4  REAL ADAPTATION: adaptation_before/after mirror the real
           CognitiveAdaptationStore confidence before/after the outcome.
- I-SCV-5  REAL BEHAVIOR CHANGE: no experience → no behavior change; a real
           preferred_order reorder backed by a recorded decision difference
           IS one.
- I-SCV-6  SECOND OUTCOME MEASURABLE: with 2 comparable outcomes the outcome
           gate is ok and the episode reaches SELF-CORRECTION CANDIDATE.
- I-SCV-7  COMPARABLE BEFORE/AFTER: improvement == last after − last before
           of the real measured pairs (never fabricated).
- I-SCV-8  IMPROVEMENT NOT FABRICATED: with < 2 comparable pairs improvement
           is None and the counterfactual is NOT MEASURABLE.
- I-SCV-9  VERIFICATION ONLY WITH SUFFICIENT EVIDENCE: never VERIFIED before
           every gate really holds; a contradiction forces NOT VERIFIED.
- I-SCV-10 INSUFFICIENT EVIDENCE: neutral/no-pair events → INSUFFICIENT, gates
           honestly report have=0/need=2.
- I-SCV-11 FULL PROVENANCE / DIRECT: the verified episode resolves every
           provenance id (learning_event_id, behavior_event_id, reuse_event_id)
           against the real stores.
- I-SCV-12 APPEND-ONLY LEDGER: episodes only grow; prior episodes are never
           mutated; episode ids are unique.
- I-SCV-13 RESTART PRESERVATION: reloading the same data dir restores the
           exact episodes and the verdict is re-derived honestly.
- I-SCV-14 IDENTITY CONTINUITY: a restart opens a NEW session
           (sessions_seen increments) and the ledger keeps working.
- I-SCV-15 UR END-TO-END: the loop closes over the real UR concept: real
           baseline → negative learning → adaptation → real behavior change →
           positive outcome → measured improvement → VERIFIED (honestly).
- I-SCV-16 NO MOCK / NO LLM in the self-correction path.
- I-SCV-17 PERSISTENCE FILES REAL: self_correction.json persists episodes and
           sessions_seen; every related store persists JSON.
- I-SCV-18 PROTECTED FILES BASELINE INTACT: no protected file was modified.
"""
import inspect
import json
import math
import os
import subprocess
import sys
import tempfile
import textwrap
import time
from typing import Any, Dict, List

from core.behavioral_adaptation import (
    DEFAULT_STRATEGY_ORDER,
    MEMORY_DEDUCTION,
    REASONING_ENGINE,
    BehavioralAdaptationEngine,
    ReasoningPolicyStore,
    _derive_reasoning_strategy,
    _sign_from_confidence,
    outcome_quality,
)
from core.cognitive_adaptation import CognitiveAdaptationStore
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.evolutionary_continuity import EvolutionContinuityStore
from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
from core.knowledge_reuse import (
    STAGE_USED_IN_RESPONSE,
    KnowledgeReuseStore,
)
from core.self_correction import (
    ATTR_DIRECT,
    ATTR_INSUFFICIENT,
    STATUS_CANDIDATE,
    STATUS_IMPROVEMENT,
    STATUS_INSUFFICIENT,
    STATUS_LEARNING,
    STATUS_NOT_VERIFIED,
    STATUS_PENDING,
    STATUS_VERIFIED,
    VERDICT_NOT_VERIFIED,
    VERDICT_VERIFIED,
    SelfCorrectionStore,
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
    scv = SelfCorrectionStore(data_dir=tmp)
    scv.set_reuse_store(reuse)
    scv.set_adaptation_store(adaptation)
    scv.set_reasoning_policy(policy)
    scv.set_behavioral_engine(eng)
    scv.set_continuity_store(continuity)
    return {"sc": sc, "reuse": reuse, "adaptation": adaptation,
            "policy": policy, "eng": eng, "continuity": continuity,
            "scv": scv}


def _assimilate_ur(rig: Dict[str, Any], origin: str = "scv_ur.pdf"):
    sc = rig["sc"]
    rec = sc.register_source("", origin=origin, source_type="file",
                             units=list(UR_CORPUS))
    sc.process_source(rec.source_id, max_units=len(UR_CORPUS))
    kg = sc.acquisition._kg
    node = next((n for n in getattr(kg, "nodes", {}).values()
                 if getattr(n, "label", "") == CONCEPT), None)
    assert node is not None
    return node, rec


def _path_for(strategy: str) -> List[str]:
    if strategy == MEMORY_DEDUCTION:
        return ["reasoning_module_deduce"]
    if strategy == REASONING_ENGINE:
        return ["reasoning_engine"]
    return ["intent_builder"]


def _event(rig: Dict[str, Any], node: Any, rec: Any, query_id: str,
           before: float, after: float,
           strategy: str = MEMORY_DEDUCTION) -> Dict[str, Any]:
    """A REAL knowledge.used event as the runtime emits it (strategy context
    nested under ``context``)."""
    ev = rig["reuse"].record_usage(
        concept_label=CONCEPT, concept_id=node.id,
        source_id=rec.source_id, query_id=query_id, query=query_id,
        retrieval_score=0.6, stage=STAGE_USED_IN_RESPONSE,
        confidence_before=before, confidence_after=after,
        error_before=None if after is None else 1.0 - after,
        error_after=None if before is None else 1.0 - before,
        doubt_before=None if after is None else 1.0 - after,
        doubt_after=None if before is None else 1.0 - before,
        reasoning_quality_before=before, reasoning_quality_after=after,
        context={"knowledge_status": "domain_knowledge",
                 "reasoning_path": _path_for(strategy)})
    assert ev is not None
    return dict(ev)


def _record_baseline(rig: Dict[str, Any], node: Any, rec: Any,
                     confidence: float = 0.4581) -> Dict[str, Any]:
    """The real pre-use baseline snapshot (O₀) the runtime persists for an
    already-known concept before its first natural reuse."""
    return rig["reuse"].record_baseline(
        concept_label=CONCEPT, confidence=confidence, retrieval_score=0.6,
        strategy="reasoning_module_deduce",
        context={"knowledge_status": "domain_knowledge",
                 "reasoning_path": ["reasoning_module_deduce"]},
        knowledge_ids=[node.id], source_id=rec.source_id,
        query="O0 baseline", query_id="O0")


def _self_correct(rig: Dict[str, Any], ev: Dict[str, Any],
                  query_id: str) -> Dict[str, Any]:
    """The REAL runtime handler body (mirrors state_manager
    _on_knowledge_reuse_event knowledge.used branch + SelfCorrectionStore): a
    single reuse event updates adaptation, policy, behavioral meta, continuity
    ledger and the self-correction episode ledger in one pass."""
    rig["adaptation"].apply_reuse_outcome(dict(ev))
    sign = _sign_from_confidence(ev.get("confidence_before"),
                                 ev.get("confidence_after"))
    quality = outcome_quality(sign, ev.get("confidence_before"),
                              ev.get("confidence_after"),
                              evidence_strength=1.0)
    strategy = _derive_reasoning_strategy(ev)
    rig["policy"].record_outcome(CONCEPT, strategy, sign=sign, quality=quality,
                                 event_id=ev.get("event_id", ""),
                                 source_id=ev.get("source_id", ""))
    rig["eng"].decide(CONCEPT, error=ev.get("error_after"),
                      doubt=ev.get("doubt_after"), trigger="knowledge_reuse")
    rig["continuity"].observe(
        CONCEPT, meta={"trigger": "knowledge_reuse",
                       "mode": ev.get("stage"),
                       "event_id": ev.get("event_id", ""),
                       "source_id": ev.get("source_id", ""),
                       "session_id": "scv"})
    return rig["scv"].observe(
        CONCEPT, meta={"trigger": "knowledge_reuse",
                       "source_id": ev.get("source_id", ""),
                       "query_id": query_id,
                       "session_id": "scv",
                       "event_id": ev.get("event_id", "")})


def _record_router_decision(rig: Dict[str, Any]) -> None:
    """Mirror the router (_reasoning_plan): when the learned preference
    reorders the real execution order, record the decision and emit
    behavior.changed — both real, both with event ids."""
    chosen = rig["policy"].preferred_order(CONCEPT)
    assert chosen != list(DEFAULT_STRATEGY_ORDER)
    dec = rig["policy"].decision_record(
        CONCEPT, default_order=list(DEFAULT_STRATEGY_ORDER),
        chosen_order=list(chosen),
        why="learned reasoning-strategy preference reordered the real "
            "execution order",
        evidence=[{"context": CONCEPT, "strategy": chosen[0],
                   "preference": rig["policy"].strategy_preference(
                       CONCEPT, chosen[0])}],
        behavior_changed=True)
    rig["eng"].record_behavior_change(
        CONCEPT, strategy=chosen[0],
        default_order=list(DEFAULT_STRATEGY_ORDER),
        chosen_order=list(chosen),
        evidence=dec["evidence"], why=dec["why"])


def _reload(tmp: str) -> Dict[str, Any]:
    rig = _rig(tmp)
    assert rig["scv"].reloaded_from_disk
    return rig


def _behavior_change_rig(tmp: str, *, baseline: float = 0.4581,
                         prefix: str = "scv") -> Dict[str, Any]:
    """SESSION 1: O₀ baseline → negative learning → ≥2 comparable outcomes →
    real router decision (behavior.changed). Returns the rig."""
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    _record_baseline(rig, node, rec, confidence=baseline)
    _self_correct(rig, _event(rig, node, rec, f"{prefix}_a1", baseline, 0.411,
                              REASONING_ENGINE), f"{prefix}_a1")
    _self_correct(rig, _event(rig, node, rec, f"{prefix}_a2", 0.45, 0.35,
                              REASONING_ENGINE), f"{prefix}_a2")
    _self_correct(rig, _event(rig, node, rec, f"{prefix}_b1", 0.3, 0.9,
                              MEMORY_DEDUCTION), f"{prefix}_b1")
    _self_correct(rig, _event(rig, node, rec, f"{prefix}_b2", 0.3, 0.95,
                              MEMORY_DEDUCTION), f"{prefix}_b2")
    assert rig["policy"].preferred_order(CONCEPT)[0] == MEMORY_DEDUCTION
    _record_router_decision(rig)
    # the runtime emits behavior.changed → state_manager observes it (PENDING:
    # the behavior changed but no outcome was measured after it yet)
    rig["scv"].observe(CONCEPT, meta={"trigger": "behavior.changed",
                                      "source_id": rec.source_id})
    assert rig["scv"].episodes(CONCEPT)[-1]["status"] == STATUS_PENDING
    return rig


def _post_change_session(tmp: str, rig: Dict[str, Any], *, origin: str,
                         query_id: str, before: float, after: float,
                         strategy: str = MEMORY_DEDUCTION) -> Dict[str, Any]:
    """A NEW process lifetime (restart): reload the stores from disk, measure
    a fresh post-change outcome O₁/O₂ under the STILL-ACTIVE corrected
    behavior, and return the observe result (real values only)."""
    rig2 = _reload(tmp)
    node2, rec2 = _assimilate_ur(rig2, origin=origin)
    assert len(rig2["eng"].behavior_changes(CONCEPT)) >= 1, (
        "the corrected behavior must survive the restart")
    return rig2, _self_correct(
        rig2, _event(rig2, node2, rec2, query_id, before, after, strategy),
        query_id)


# ── I-SCV-1: baseline real ──────────────────────────────────────────────
def test_i_scv_1_baseline_real():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    st = rig["scv"].state()
    assert st["total_episodes"] == 0
    assert st["verified"] == 0
    assert rig["scv"].episodes(CONCEPT) == []
    # an observation without any reuse evidence → INSUFFICIENT, honest
    r = rig["scv"].observe(CONCEPT, meta={"trigger": "knowledge_reuse"})
    assert r["status"] == STATUS_INSUFFICIENT
    assert r["verdict"] == VERDICT_NOT_VERIFIED
    ep = r["episode"]
    assert ep["outcomes"] == 0
    assert ep["outcome_before"] is None and ep["outcome_after"] is None
    assert ep["improvement_measurable"] is False
    assert ep["counterfactual"] == "NOT MEASURABLE"
    assert ep["status"] == STATUS_INSUFFICIENT
    assert ep["attribution"] == ATTR_INSUFFICIENT
    assert ep["gates"]["outcomes"] == {"have": 0, "need": 2, "ok": False}
    assert ep["gates"]["ok"] is False


# ── I-SCV-2: negative outcome measured ──────────────────────────────────
def test_i_scv_2_negative_outcome_measured():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    _record_baseline(rig, node, rec, confidence=0.4581)
    r = _self_correct(rig, _event(rig, node, rec, "scv2_q1", 0.4581, 0.4110,
                                  REASONING_ENGINE), "scv2_q1")
    ep = r["episode"]
    assert ep["outcome_before"] == 0.4581
    assert ep["outcome_after"] == 0.411
    assert ep["outcomes"] == 1
    assert ep["status"] == STATUS_LEARNING
    assert ep["verdict"] == VERDICT_NOT_VERIFIED  # 1 outcome can never verify
    assert ep["counterfactual"] == "NOT MEASURABLE"
    # the real outcome was negative and its (tiny) learning signal keeps the
    # negative sign — never abs()ed, never flipped
    assert _sign_from_confidence(0.4581, 0.411) == "failure"
    assert ep["learning_signal"] is not None
    assert math.copysign(1.0, ep["learning_signal"]) == -1.0
    st = rig["scv"].state()
    assert st["total_episodes"] == 1
    assert st["learning_observed"] == 1
    assert st["verified"] == 0


# ── I-SCV-3: negative learning sign preserved ───────────────────────────
def test_i_scv_3_negative_learning_sign_preserved():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    _record_baseline(rig, node, rec, confidence=0.9)
    _self_correct(rig, _event(rig, node, rec, "scv3_q1", 0.9, 0.3,
                              REASONING_ENGINE), "scv3_q1")
    real = rig["adaptation"]._learning_deltas[CONCEPT][-1]["learning_delta"]
    assert real is not None and real < 0
    ep = rig["scv"].episodes(CONCEPT)[-1]
    # the sign is the REAL negative delta — never abs()ed, never flipped
    assert ep["learning_signal"] == round(real, 4)
    assert ep["learning_signal"] < 0
    assert ep["outcome_before"] == 0.9 and ep["outcome_after"] == 0.3


# ── I-SCV-4: real adaptation ────────────────────────────────────────────
def test_i_scv_4_real_adaptation():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    assert rig["adaptation"]._adaptations.get(CONCEPT) is None
    _self_correct(rig, _event(rig, node, rec, "scv4_q1", 0.9, 0.4,
                              REASONING_ENGINE), "scv4_q1")
    real = rig["adaptation"]._learning_deltas[CONCEPT][-1]
    ep = rig["scv"].episodes(CONCEPT)[-1]
    # adaptation before/after = the real adaptation confidence before/after
    assert ep["adaptation_before"] == round(float(real["confidence_before"]), 4)
    assert ep["adaptation_after"] == round(float(real["confidence_after"]), 4)
    # the negative outcome really lowered the adaptation confidence
    assert ep["adaptation_after"] < ep["adaptation_before"]
    # the retrieval overlay is real (a priority is derived, KG untouched)
    assert rig["adaptation"].retrieval_priority(CONCEPT) is not None
    assert ep["status"] == STATUS_LEARNING


# ── I-SCV-5: real behavior change ───────────────────────────────────────
def test_i_scv_5_real_behavior_change():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    # no experience → default order, NO behavior change
    assert rig["policy"].preferred_order(CONCEPT) == list(DEFAULT_STRATEGY_ORDER)
    assert len(rig["eng"].behavior_changes(CONCEPT)) == 0
    r = rig["scv"].observe(CONCEPT, meta={"trigger": "knowledge_reuse"})
    assert r["episode"]["behavior_change"] is False
    assert r["episode"]["strategy_before"] == r["episode"]["strategy_after"]

    # two real NEG on A + two real POS on B → real reorder
    for i in range(2):
        _self_correct(rig, _event(rig, node, rec, f"scv5_na{i}", 0.9, 0.3,
                                  REASONING_ENGINE), f"scv5_na{i}")
    for i in range(2):
        _self_correct(rig, _event(rig, node, rec, f"scv5_pb{i}", 0.3, 0.95,
                                  MEMORY_DEDUCTION), f"scv5_pb{i}")
    chosen = rig["policy"].preferred_order(CONCEPT)
    assert chosen != list(DEFAULT_STRATEGY_ORDER)
    assert chosen[0] == MEMORY_DEDUCTION
    # the ledger sees the real reorder (behavior_change=True)
    ep = rig["scv"].episodes(CONCEPT)[-1]
    assert ep["behavior_change"] is True
    assert ep["strategy_after"][0] == MEMORY_DEDUCTION
    assert ep["strategy_before"] != ep["strategy_after"]


# ── I-SCV-6: second outcome measurable → CANDIDATE ──────────────────────
def test_i_scv_6_second_outcome_measurable_candidate():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    _record_baseline(rig, node, rec, confidence=0.4581)
    _self_correct(rig, _event(rig, node, rec, "scv6_q1", 0.4581, 0.411,
                              REASONING_ENGINE), "scv6_q1")
    r2 = _self_correct(rig, _event(rig, node, rec, "scv6_q2", 0.4, 0.9,
                                   MEMORY_DEDUCTION), "scv6_q2")
    ep = r2["episode"]
    assert ep["outcomes"] == 2
    assert ep["gates"]["outcomes"]["ok"] is True
    assert ep["improvement_measurable"] is True
    assert ep["counterfactual"] == "IMPROVEMENT MEASURED"
    # only 2 comparable outcomes, no recorded decision difference yet → CANDIDATE
    assert ep["status"] == STATUS_CANDIDATE
    assert ep["verdict"] == VERDICT_NOT_VERIFIED
    st = rig["scv"].state()
    assert st["candidates"] >= 1
    assert st["verified"] == 0


# ── I-SCV-7: comparable before/after ────────────────────────────────────
def test_i_scv_7_comparable_before_after():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    _self_correct(rig, _event(rig, node, rec, "scv7_q1", 0.4581, 0.411,
                              REASONING_ENGINE), "scv7_q1")
    _self_correct(rig, _event(rig, node, rec, "scv7_q2", 0.40, 0.90,
                              MEMORY_DEDUCTION), "scv7_q2")
    ep = rig["scv"].episodes(CONCEPT)[-1]
    # improvement = last real after − last real before (NOT fabricated)
    assert ep["improvement"] == round(0.90 - 0.40, 4)
    assert ep["outcome_before"] == 0.40 and ep["outcome_after"] == 0.90
    # only comparable pairs count: both events carried before AND after
    assert ep["outcomes"] == 2


# ── I-SCV-8: improvement NOT fabricated ─────────────────────────────────
def test_i_scv_8_improvement_not_fabricated():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    # a single measured pair → improvement is NOT MEASURABLE (never zero)
    _self_correct(rig, _event(rig, node, rec, "scv8_q1", 0.4581, 0.411,
                              REASONING_ENGINE), "scv8_q1")
    ep = rig["scv"].episodes(CONCEPT)[-1]
    assert ep["improvement"] is None
    assert ep["improvement_measurable"] is False
    assert ep["counterfactual"] == "NOT MEASURABLE"
    m = rig["scv"].metrics()
    # the mean-improvement metric excludes unmeasurable episodes (no 0 fill)
    assert m["mean_improvement"] is None
    assert m["improvement_measurable"] == 0


# ── I-SCV-9: verification only with sufficient (REPEATED) evidence ───────
def test_i_scv_9_verification_only_with_sufficient_evidence():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    _record_baseline(rig, node, rec, confidence=0.4581)

    # two outcomes but NO reorder yet → CANDIDATE, never VERIFIED
    _self_correct(rig, _event(rig, node, rec, "scv9_q1", 0.4581, 0.411,
                              REASONING_ENGINE), "scv9_q1")
    r = _self_correct(rig, _event(rig, node, rec, "scv9_q2", 0.40, 0.90,
                                  MEMORY_DEDUCTION), "scv9_q2")
    assert r["episode"]["status"] == STATUS_CANDIDATE
    assert r["episode"]["verdict"] == VERDICT_NOT_VERIFIED
    assert r["episode"]["gates"]["behavior_change"]["ok"] is False

    # a real reorder (2nd POS for B) makes the policy change its real order,
    # and a recorded decision difference opens the behavior gate, but NO
    # outcome was measured AFTER the modification yet → CORRECTION PENDING
    _self_correct(rig, _event(rig, node, rec, "scv9_q3", 0.45, 0.35,
                              REASONING_ENGINE), "scv9_q3")
    _self_correct(rig, _event(rig, node, rec, "scv9_q4", 0.3, 0.95,
                              MEMORY_DEDUCTION), "scv9_q4")
    _record_router_decision(rig)
    rv = rig["scv"].observe(CONCEPT, meta={"trigger": "behavior.changed",
                                           "source_id": rec.source_id})
    assert rv["episode"]["gates"]["behavior_change"]["ok"] is True
    assert rv["status"] == STATUS_PENDING
    assert rv["verdict"] == VERDICT_NOT_VERIFIED
    assert rv["episode"]["gates"]["outcome_after_behavior"]["have"] == 0
    assert rv["episode"]["gates"]["ok"] is False

    # RESTART → SESSION 2: ONE post-change outcome improves on O₀ → the
    # improvement is DETECTED but NOT verified (a single improvement could be
    # chance — I-VSC-7)
    rig2, r1 = _post_change_session(tmp, rig, origin="scv9_after1.pdf",
                                    query_id="scv9_o1", before=0.3, after=0.9)
    assert r1["status"] == STATUS_IMPROVEMENT
    assert r1["verdict"] == VERDICT_NOT_VERIFIED
    assert r1["episode"]["gates"]["repeated_improvement"]["have"] == 1
    assert r1["episode"]["gates"]["repeated_across_sessions"]["have"] == 1
    assert r1["episode"]["gates"]["ok"] is False

    # RESTART → SESSION 3: the improvement REPEATS (O₂ > O₀) → VERIFIED
    rig3, r2 = _post_change_session(tmp, rig2, origin="scv9_after2.pdf",
                                    query_id="scv9_o2", before=0.3, after=0.95)
    assert r2["episode"]["gates"]["behavior_change"]["ok"] is True
    assert r2["episode"]["gates"]["outcome_after_behavior"]["ok"] is True
    assert r2["episode"]["gates"]["repeated_improvement"]["have"] >= 2
    assert r2["episode"]["gates"]["repeated_across_sessions"]["have"] >= 2
    assert r2["episode"]["gates"]["latest_outcome_improves"]["ok"] is True
    assert r2["episode"]["gates"]["ok"] is True
    assert r2["status"] == STATUS_VERIFIED
    assert r2["verdict"] == VERDICT_VERIFIED
    assert r2["episode"]["baseline_before_change"] == 0.4581

    # a real contradiction between the outcomes → NOT VERIFIED (never VERIFIED)
    rig3["reuse"].record_contradiction(
        CONCEPT, evidence_a="scv9 q1", evidence_b="scv9 q2", confidence=0.8)
    rc = rig3["scv"].observe(CONCEPT, meta={"trigger": "contradiction.detected",
                                            "source_id": rec.source_id})
    assert rc["status"] == STATUS_NOT_VERIFIED
    assert rc["episode"]["attribution"] == "CONTRADICTED"


# ── I-SCV-10: insufficient evidence ─────────────────────────────────────
def test_i_scv_10_insufficient_evidence():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    # reuse events WITHOUT a measured before/after pair carry no comparable
    # outcome → INSUFFICIENT EVIDENCE, honest verdict, never VERIFIED
    for i in range(4):
        ev = rig["reuse"].record_usage(
            concept_label=CONCEPT, concept_id=node.id,
            source_id=rec.source_id, query_id=f"scv10_{i}", query="q?",
            retrieval_score=0.6, stage=STAGE_USED_IN_RESPONSE,
            confidence_before=None, confidence_after=None,
            error_before=None, error_after=None,
            doubt_before=None, doubt_after=None)
        _self_correct(rig, dict(ev), f"scv10_{i}")
    ep = rig["scv"].episodes(CONCEPT)[-1]
    assert ep["status"] == STATUS_INSUFFICIENT
    assert ep["verdict"] == VERDICT_NOT_VERIFIED
    assert ep["gates"]["outcomes"]["have"] == 0
    assert ep["gates"]["outcomes"]["need"] == 2
    assert ep["gates"]["behavior_change"]["have"] is False
    assert ep["improvement_measurable"] is False
    # never reorders, never verifies, honest verdict
    assert rig["policy"].preferred_order(CONCEPT) == list(DEFAULT_STRATEGY_ORDER)
    st = rig["scv"].state()
    assert st["verified"] == 0 and st["candidates"] == 0


# ── I-SCV-11: full provenance / DIRECT attribution ──────────────────────
def test_i_scv_11_full_provenance_direct():
    tmp = tempfile.mkdtemp()
    rig = _behavior_change_rig(tmp, prefix="scv11")
    # after the behavior change the correction is PENDING (no O₁ yet)
    assert rig["scv"].episodes(CONCEPT)[-1]["status"] == STATUS_PENDING

    # SESSION 2: O₁ post-change improvement
    rig2, r1 = _post_change_session(
        tmp, rig, origin="scv11_after1.pdf", query_id="scv11_o1",
        before=0.3, after=0.9)
    assert r1["status"] == STATUS_IMPROVEMENT

    # SESSION 3: O₂ repeats the improvement → VERIFIED with DIRECT attribution
    rig3, rv = _post_change_session(
        tmp, rig2, origin="scv11_after2.pdf", query_id="scv11_o2",
        before=0.3, after=0.95)
    ep = rv["episode"]
    assert ep["status"] == STATUS_VERIFIED
    assert ep["attribution"] == ATTR_DIRECT
    assert ep["improvement"] == round(0.95 - 0.30, 4)
    prov = ep["provenance"]
    assert prov["learning_event_id"] and prov["behavior_event_id"]
    assert prov["reuse_event_id"]
    # every provenance id resolves against the real stores
    reuse_ids = {e["event_id"] for e in rig3["reuse"].use_events(CONCEPT)}
    assert prov["reuse_event_id"] in reuse_ids
    delta_ev = rig3["adaptation"]._learning_deltas[CONCEPT][-1]["evidence"]
    assert prov["learning_event_id"] in {d.get("event_id") for d in delta_ev}
    change_ids = {c["event_id"] for c in rig3["eng"].behavior_changes(CONCEPT)}
    assert prov["behavior_event_id"] in change_ids
    # why() explains the DIRECT claim with the resolved ids
    why = rig3["scv"].why(ep["episode_id"])
    assert why["attribution"] == ATTR_DIRECT
    assert prov["behavior_event_id"] in why["attribution_reason"]


# ── I-SCV-12: append-only ledger ────────────────────────────────────────
def test_i_scv_12_append_only_ledger():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    _self_correct(rig, _event(rig, node, rec, "scv12_q1", 0.9, 0.4,
                              REASONING_ENGINE), "scv12_q1")
    snapshot = [dict(e) for e in rig["scv"].episodes(CONCEPT)]
    _self_correct(rig, _event(rig, node, rec, "scv12_q2", 0.4, 0.9,
                              MEMORY_DEDUCTION), "scv12_q2")
    _self_correct(rig, _event(rig, node, rec, "scv12_q3", 0.3, 0.95,
                              MEMORY_DEDUCTION), "scv12_q3")
    after = rig["scv"].episodes(CONCEPT)
    # history only grows: H(t+1) ⊇ H(t), old episodes untouched
    assert len(after) == len(snapshot) + 2
    for old in snapshot:
        assert old in after  # exact dict equality → never mutated
    ids = [e["episode_id"] for e in after]
    assert len(ids) == len(set(ids))  # episode ids unique


# ── I-SCV-13: restart preservation of a REPEATED VERIFIED correction ────
def test_i_scv_13_restart_preservation():
    tmp = tempfile.mkdtemp()
    rig = _behavior_change_rig(tmp, prefix="scv13")
    rig2, r1 = _post_change_session(
        tmp, rig, origin="scv13_after1.pdf", query_id="scv13_o1",
        before=0.3, after=0.9)
    assert r1["status"] == STATUS_IMPROVEMENT
    rig3, rv = _post_change_session(
        tmp, rig2, origin="scv13_after2.pdf", query_id="scv13_o2",
        before=0.3, after=0.95)
    assert rv["status"] == STATUS_VERIFIED
    before = [dict(e) for e in rig3["scv"].episodes(CONCEPT)]
    assert before[-1]["status"] == STATUS_VERIFIED

    # ONE MORE restart: the exact episodes survive; the verdict is re-derived
    # honestly from the real reloaded stores (repeated gate still holds)
    rig4 = _reload(tmp)
    after = rig4["scv"].episodes(CONCEPT)
    assert [e["episode_id"] for e in after] == [e["episode_id"] for e in before]
    assert after[-1]["status"] == STATUS_VERIFIED
    assert after[-1]["provenance"] == before[-1]["provenance"]
    st = rig4["scv"].state()
    assert st["total_episodes"] == len(before)
    assert st["verified"] >= 1
    assert after[-1]["attribution"] == ATTR_DIRECT
    assert st["reloaded_from_disk"] is True
    # the repeated gate is re-derived from the real reloaded stores
    assert rig4["reuse"].baseline(CONCEPT)["confidence"] == 0.4581
    assert len(rig4["eng"].behavior_changes(CONCEPT)) >= 1


# ── I-SCV-14: identity continuity ───────────────────────────────────────
def test_i_scv_14_identity_continuity():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    _self_correct(rig, _event(rig, node, rec, "scv14_q1", 0.9, 0.4,
                              REASONING_ENGINE), "scv14_q1")
    assert rig["scv"].sessions_seen[CONCEPT] == 1
    assert rig["scv"].state()["sessions_seen"][CONCEPT] == 1

    # restart opens a NEW process-lifetime session over the same concept
    rig2 = _reload(tmp)
    assert rig2["scv"].reloaded_from_disk
    assert rig2["scv"].sessions_seen[CONCEPT] == 1  # persisted pre-restart
    node2, rec2 = _assimilate_ur(rig2, origin="scv14_after.pdf")
    r = _self_correct(rig2, _event(rig2, node2, rec2, "scv14_q2", 0.4, 0.9,
                                   MEMORY_DEDUCTION), "scv14_q2")
    assert r["session"] == "s2"
    assert rig2["scv"].sessions_seen[CONCEPT] == 2  # new session observed
    # identity continuity is stable (never forced, never broken)
    assert r["episode"]["gates"]["learning_measured"]["ok"] is True
    ev = rig2["scv"].evidence(r["episode"]["episode_id"])["evidence"]
    assert ev["identity_stable"] is True
    # the ledger keeps working across sessions
    assert rig2["scv"].state()["total_episodes"] >= 2


# ── I-SCV-15: UR end-to-end (real loop → REPEATED VERIFIED) ─────────────
def test_i_scv_15_ur_end_to_end():
    tmp = tempfile.mkdtemp()
    rig = _behavior_change_rig(tmp, baseline=0.9, prefix="scv15")
    eps = rig["scv"].episodes(CONCEPT)

    # O₀ → L: real baseline + negative outcome → negative learning signal
    ep1 = eps[0]
    assert ep1["status"] == STATUS_LEARNING
    assert ep1["learning_signal"] < 0  # clearly negative, sign preserved

    # A: real adaptation moved the confidence down
    assert ep1["adaptation_after"] < ep1["adaptation_before"]

    # B recorded but NO post-change outcome yet → CORRECTION PENDING
    last = eps[-1]
    assert last["behavior_change"] is True
    assert last["status"] == STATUS_PENDING
    assert last["gates"]["outcome_after_behavior"]["have"] == 0

    # RESTART → SESSION 2: O₁ (0.9) improves on O₀=0.9? NO — O₁ must beat the
    # baseline. Use 0.3 → 0.97 (> 0.9) so the improvement is real.
    rig2, r1 = _post_change_session(
        tmp, rig, origin="scv15_after1.pdf", query_id="scv15_o1",
        before=0.3, after=0.97)
    assert r1["status"] == STATUS_IMPROVEMENT
    assert r1["verdict"] == VERDICT_NOT_VERIFIED
    assert r1["episode"]["gates"]["repeated_improvement"]["have"] == 1

    # RESTART → SESSION 3: O₂ repeats the improvement → VERIFIED
    rig3, rv = _post_change_session(
        tmp, rig2, origin="scv15_after2.pdf", query_id="scv15_o2",
        before=0.3, after=0.98)
    epv = rv["episode"]
    assert epv["status"] == STATUS_VERIFIED
    assert epv["verdict"] == VERDICT_VERIFIED
    assert epv["attribution"] == ATTR_DIRECT
    assert epv["outcome_after"] == 0.98
    assert epv["improvement"] == round(0.98 - 0.30, 4)
    assert epv["counterfactual"] == "IMPROVEMENT MEASURED"
    assert epv["baseline_before_change"] == 0.9
    assert len(epv["improvements_after"]) >= 2
    assert epv["gates"]["repeated_across_sessions"]["have"] >= 2
    assert epv["gates"]["latest_outcome_improves"]["ok"] is True
    # the negative learning episode is preserved in the ledger (first step)
    assert rig3["scv"].episodes(CONCEPT)[0]["learning_signal"] < 0
    st = rig3["scv"].state()
    assert st["verified"] >= 1

    # timeline narrates the full repeated chain with real values
    tl = rig3["scv"].timeline(CONCEPT)
    assert tl["status"] == STATUS_VERIFIED
    assert len(tl["steps"]) == 8
    assert tl["steps"][0]["step"] == "OUTCOME BEFORE" and tl["steps"][0]["ok"]
    assert tl["steps"][1]["step"] == "LEARNING" and tl["steps"][1]["ok"]
    assert tl["steps"][3]["step"] == "BEHAVIOR" and tl["steps"][3]["ok"]
    assert tl["steps"][5]["step"] == "POST-CHANGE OUTCOME" and tl["steps"][5]["ok"]
    assert tl["steps"][6]["step"] == "REPEATED IMPROVEMENT" and tl["steps"][6]["ok"]
    assert tl["steps"][7]["step"] == "IMPROVEMENT" and tl["steps"][7]["ok"]
    m = rig3["scv"].metrics()
    assert m["verified"] >= 1
    assert m["improvement_detected"] >= 0
    assert m["mean_improvement"] is not None
    assert m["improvement_measurable"] >= 1

    # the verified correction survives one more restart and re-derives the
    # repeated gate honestly
    rig4 = _reload(tmp)
    assert rig4["scv"].episodes(CONCEPT)[-1]["status"] == STATUS_VERIFIED


# ── I-SCV-16: no mock / no LLM ──────────────────────────────────────────
def test_i_scv_16_no_mock_no_llm():
    import core.self_correction as sc_mod
    import core.state_manager as sm
    src = inspect.getsource(sc_mod) + inspect.getsource(sm)
    # no mock/LLM machinery is imported or invoked anywhere in the path
    for token in ("unittest.mock", "from mock", "MagicMock", "mock.patch",
                  "openai", "anthropic", "langchain", "transformers"):
        assert token not in src.lower()
    # the store is a read-only coordinator: it never writes the KG
    s = inspect.getsource(sc_mod)
    assert ".add_node" not in s and ".add_edge" not in s
    # no silent bare/Exception pass handler anywhere in the module (AST-level)
    import ast
    tree = ast.parse(s)
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler) and len(node.body) == 1:
            assert not isinstance(node.body[0], ast.Pass), (
                "silent except handler found")
    # the runtime handlers never invent an event. `_on_self_correction_event`
    # never existed in git history (a nonexistent method name made this check
    # vacuous for the wrong reason: AttributeError, not a real assertion). The
    # real handlers subscribed to the runtime buses are checked here on their
    # CODE only: comments/strings are stripped, since the honest-attribution
    # guard legitimately *explains in a comment* that the bridge must not
    # fabricate a second outcome.
    import io
    import tokenize

    def _code_only(src: str) -> str:
        parts = []
        for tok in tokenize.generate_tokens(io.StringIO(src).readline):
            if tok.type in (tokenize.COMMENT, tokenize.STRING):
                continue
            parts.append(tok.string)
        return " ".join(parts).lower()

    for handler_name in ("_on_knowledge_reuse_event",
                         "_on_contradiction_detected"):
        handler = inspect.getsource(getattr(sm.AEONState, handler_name))
        code = _code_only(handler)
        for token in ("random", "uniform", "synthetic", "fabricate"):
            assert token not in code, (
                f"{handler_name} may fabricate an event")


# ── I-SCV-17: persistence files real ────────────────────────────────────
def test_i_scv_17_persistence_files_real():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    _self_correct(rig, _event(rig, node, rec, "scv17_q1", 0.9, 0.4,
                              REASONING_ENGINE), "scv17_q1")
    p = os.path.join(tmp, "self_correction.json")
    assert os.path.exists(p)
    data = json.load(open(p))
    assert "episodes" in data and "sessions_seen" in data
    assert data["episodes"].get(CONCEPT)
    for f in ("knowledge_reuse.json", "cognitive_adaptation.json",
              "behavioral_adaptation.json", "reasoning_policy.json",
              "evolutionary_continuity.json"):
        assert os.path.exists(os.path.join(tmp, f)), f"{f} missing"
        json.load(open(os.path.join(tmp, f)))


# ── I-SCV-18: protected files baseline intact ───────────────────────────
def test_i_scv_18_protected_files_baseline_intact():
    import hashlib

    from core.fase518 import PROTECTED_FILES_BASELINE

    def _sha256(p: str) -> str:
        h = hashlib.sha256()
        with open(p, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()[:16]

    root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    for rel, expected in PROTECTED_FILES_BASELINE.items():
        path = os.path.join(root, rel)
        assert os.path.exists(path), f"protected file missing: {rel}"
        actual = _sha256(path)
        assert actual == expected, (
            f"protected file modified: {rel} expected={expected} got={actual}")


# ══════════════════════════════════════════════════════════════════════════
# EPIC C.7 — CONTROLLED PRE/POST COMPARISON (unit + correction scoped)
#
# The controlled path is opt-in and exercised ONLY through the explicit
# `compare_controlled` method + the authorized store methods. It never runs in
# the live pipeline and never generates an evaluation unit for generic traffic.
# Every group links REAL events by their own persistent ids:
#   pre_event_id / behavior_event_id / post_event_id (event_id)
# with the temporal invariant  pre.timestamp <= behavior.timestamp < post.ts.
# ══════════════════════════════════════════════════════════════════════════

UNIT_U1 = "eval_u1"
UNIT_U2 = "eval_u2"


def _controlled_rig(tmp: str) -> Dict[str, Any]:
    """Minimal isolated rig (reuse + behavioral + self-correction) with no
    live wiring: the controlled comparison is a pure store-level contract."""
    reuse = KnowledgeReuseStore(data_dir=tmp)
    eng = BehavioralAdaptationEngine(event_bus=None, data_dir=tmp)
    eng.set_reuse_store(reuse)
    scv = SelfCorrectionStore(data_dir=tmp)
    scv.set_reuse_store(reuse)
    scv.set_behavioral_engine(eng)
    return {"reuse": reuse, "eng": eng, "scv": scv}


def _tick() -> None:
    """Guarantee strict temporal order across successive persisted events."""
    time.sleep(0.002)


def _controlled_baseline(rig: Dict[str, Any], unit: str,
                         confidence: float) -> str:
    """Record the REAL pre-correction baseline for `unit` and return its own
    persistent event_id (no correction_id: it did not exist yet)."""
    rig["reuse"].record_outcome(
        CONCEPT, error=round(1.0 - confidence, 4),
        doubt=round(1.0 - confidence, 4), confidence=confidence,
        knowledge_available=False, query="O0 baseline", query_id="O0",
        evaluation_unit_id=unit)
    return str(rig["reuse"].outcome_history(CONCEPT)[-1]["event_id"])


def _controlled_behavior(rig: Dict[str, Any]) -> str:
    """Emit ONE real behavior change and return its real event_id."""
    chosen = [MEMORY_DEDUCTION] + [
        s for s in DEFAULT_STRATEGY_ORDER if s != MEMORY_DEDUCTION]
    ch = rig["eng"].record_behavior_change(
        CONCEPT, strategy=MEMORY_DEDUCTION,
        default_order=list(DEFAULT_STRATEGY_ORDER),
        chosen_order=chosen,
        evidence=[{"context": CONCEPT, "strategy": MEMORY_DEDUCTION}],
        why="controlled post-change behavior")
    assert ch.get("event_id")
    return str(ch["event_id"])


def _controlled_post(rig: Dict[str, Any], unit: str, correction_id: str,
                     before: float, after: float, session: str) -> str:
    """Record ONE real post outcome event for `unit`/`correction_id` and return
    its real event_id."""
    ev = rig["reuse"].record_usage(
        concept_label=CONCEPT, stage=STAGE_USED_IN_RESPONSE,
        query_id="q_%s" % session, confidence_before=before,
        confidence_after=after,
        error_before=round(1.0 - after, 4),
        error_after=round(1.0 - before, 4),
        doubt_before=round(1.0 - after, 4),
        doubt_after=round(1.0 - before, 4),
        reasoning_quality_before=before, reasoning_quality_after=after,
        evaluation_unit_id=unit, correction_id=correction_id,
        context={"knowledge_status": "domain_knowledge"})
    assert ev is not None
    return str(ev["event_id"])


# ── T1 — the controlled group is comparable and links REAL events ──────────
def test_c7_t1_valid_pair_links_real_events():
    tmp = tempfile.mkdtemp()
    rig = _controlled_rig(tmp)
    pre_id = _controlled_baseline(rig, UNIT_U1, 0.40)
    _tick()
    bid = _controlled_behavior(rig)
    _tick()
    post_id = _controlled_post(rig, UNIT_U1, bid, 0.30, 0.90, "s1")

    g = rig["scv"].compare_controlled(
        CONCEPT, evaluation_unit_id=UNIT_U1,
        behavior_event_id=bid, session="s1")

    assert g["comparable"] is True
    assert g["comparability_reason"] == "same_unit_same_correction_same_metric"
    assert g["pre_event_id"] == pre_id
    assert g["behavior_event_id"] == bid
    assert g["post_events"][0]["event_id"] == post_id
    # history is never rewritten: the baseline keeps its own identity
    hist = rig["reuse"].outcome_history(CONCEPT)
    base = next(e for e in hist if e["event_id"] == pre_id)
    assert base["correction_id"] == ""
    assert base["evaluation_unit_id"] == UNIT_U1


# ── T2 — the baseline is the real pre-correction entry (temporal order) ────
def test_c7_t2_baseline_predates_the_correction():
    tmp = tempfile.mkdtemp()
    rig = _controlled_rig(tmp)
    pre_id = _controlled_baseline(rig, UNIT_U1, 0.35)
    _tick()
    bid = _controlled_behavior(rig)
    _tick()
    _controlled_post(rig, UNIT_U1, bid, 0.30, 0.85, "s1")

    g = rig["scv"].compare_controlled(
        CONCEPT, evaluation_unit_id=UNIT_U1,
        behavior_event_id=bid, session="s1")
    hist = rig["reuse"].outcome_history(CONCEPT)
    base = next(e for e in hist if e["event_id"] == pre_id)
    assert base["timestamp"] <= g["behavior_timestamp"]
    assert base["correction_id"] == ""
    assert g["pre_confidence"] == 0.35


# ── T3 — different units never mix outcomes ────────────────────────────────
def test_c7_t3_different_units_are_isolated():
    tmp = tempfile.mkdtemp()
    rig = _controlled_rig(tmp)
    _controlled_baseline(rig, UNIT_U1, 0.40)
    _tick()
    bid = _controlled_behavior(rig)
    _tick()
    p1 = _controlled_post(rig, UNIT_U1, bid, 0.30, 0.90, "s1")
    p2 = _controlled_post(rig, UNIT_U2, bid, 0.30, 0.95, "s1")

    g1 = rig["scv"].compare_controlled(
        CONCEPT, evaluation_unit_id=UNIT_U1,
        behavior_event_id=bid, session="s1")
    assert [e["event_id"] for e in g1["post_events"]] == [p1]
    assert p2 not in [e["event_id"] for e in g1["post_events"]]

    # U2 has no baseline of its own -> not comparable, never VERIFIED
    g2 = rig["scv"].compare_controlled(
        CONCEPT, evaluation_unit_id=UNIT_U2,
        behavior_event_id=bid, session="s1")
    assert g2["comparable"] is False
    assert g2["comparability_reason"] == "baseline_missing"
    assert g2["verdict"] == VERDICT_NOT_VERIFIED


# ── T4 — different corrections are distinct groups ─────────────────────────
def test_c7_t4_different_corrections_are_distinct_groups():
    tmp = tempfile.mkdtemp()
    rig = _controlled_rig(tmp)
    _controlled_baseline(rig, UNIT_U1, 0.20)
    _tick()
    b17 = _controlled_behavior(rig)
    _tick()
    b18 = _controlled_behavior(rig)
    _tick()
    p17 = _controlled_post(rig, UNIT_U1, b17, 0.20, 0.90, "s1")
    p18 = _controlled_post(rig, UNIT_U1, b18, 0.20, 0.50, "s1")

    g17 = rig["scv"].compare_controlled(
        CONCEPT, evaluation_unit_id=UNIT_U1,
        behavior_event_id=b17, session="s1")
    g18 = rig["scv"].compare_controlled(
        CONCEPT, evaluation_unit_id=UNIT_U1,
        behavior_event_id=b18, session="s1")

    assert b17 != b18
    assert g17["comparison_id"] != g18["comparison_id"]
    assert [e["event_id"] for e in g17["post_events"]] == [p17]
    assert [e["event_id"] for e in g18["post_events"]] == [p18]


# ── T5 — baseline semantics (two counterexamples) ──────────────────────────
def test_c7_t5_baseline_semantics_counterexamples():
    # Caso A: post (0.70) above the pre-event value (0.40) but BELOW the real
    # baseline (0.90) -> not positive evidence and not a new negative gate.
    tmp = tempfile.mkdtemp()
    rig = _controlled_rig(tmp)
    _controlled_baseline(rig, UNIT_U1, 0.90)
    _tick()
    bid = _controlled_behavior(rig)
    _tick()
    _controlled_post(rig, UNIT_U1, bid, 0.40, 0.70, "s1")
    ga = rig["scv"].compare_controlled(
        CONCEPT, evaluation_unit_id=UNIT_U1,
        behavior_event_id=bid, session="s1")
    ev_a = ga["post_events"][0]
    assert ev_a["improved_vs_baseline"] is False
    assert ev_a["declined_intra_event"] is False
    assert ga["improvements_after"] == []
    assert ga["negative_outcome"] is False
    assert ga["verdict"] == VERDICT_NOT_VERIFIED

    # Caso B: post (0.92) below the pre-event value (0.90) but ABOVE the real
    # baseline (0.20) -> positive evidence, no intra-event decline gate.
    tmp = tempfile.mkdtemp()
    rig = _controlled_rig(tmp)
    _controlled_baseline(rig, UNIT_U1, 0.20)
    _tick()
    bid = _controlled_behavior(rig)
    _tick()
    _controlled_post(rig, UNIT_U1, bid, 0.90, 0.92, "s1")
    gb = rig["scv"].compare_controlled(
        CONCEPT, evaluation_unit_id=UNIT_U1,
        behavior_event_id=bid, session="s1")
    ev_b = gb["post_events"][0]
    assert ev_b["improved_vs_baseline"] is True
    assert ev_b["declined_intra_event"] is False
    assert gb["improvements_after"] == [0.92]


# ── T6 — favorable + unfavorable sequence, latest_improves honesty ─────────
def test_c7_t6_unfavorable_last_outcome_is_honest():
    tmp = tempfile.mkdtemp()
    rig = _controlled_rig(tmp)
    _controlled_baseline(rig, UNIT_U1, 0.50)
    _tick()
    bid = _controlled_behavior(rig)
    _tick()
    _controlled_post(rig, UNIT_U1, bid, 0.30, 0.90, "s1")
    _tick()
    _controlled_post(rig, UNIT_U1, bid, 0.30, 0.95, "s2")
    _tick()
    _controlled_post(rig, UNIT_U1, bid, 0.30, 0.45, "s3")  # below 0.50

    g = rig["scv"].compare_controlled(
        CONCEPT, evaluation_unit_id=UNIT_U1,
        behavior_event_id=bid, session="s3")
    assert len(g["post_events"]) == 3
    assert g["improvements_after"] == [0.90, 0.95]  # only above baseline
    assert g["latest_improves"] is False
    assert g["negative_outcome"] is False  # 0.45 > 0.30: no intra-event decline
    assert g["verdict"] == VERDICT_NOT_VERIFIED


# ── T7 — certification needs repeated improvement across sessions ──────────
def test_c7_t7_certification_requires_repetition_and_sessions():
    # single improvement -> IMPROVEMENT, never VERIFIED
    tmp = tempfile.mkdtemp()
    rig = _controlled_rig(tmp)
    _controlled_baseline(rig, UNIT_U1, 0.20)
    _tick()
    bid = _controlled_behavior(rig)
    _tick()
    _controlled_post(rig, UNIT_U1, bid, 0.20, 0.90, "s1")
    g1 = rig["scv"].compare_controlled(
        CONCEPT, evaluation_unit_id=UNIT_U1,
        behavior_event_id=bid, session="s1")
    assert g1["status"] == STATUS_IMPROVEMENT
    assert g1["verdict"] == VERDICT_NOT_VERIFIED

    # repeated improvements across two distinct sessions -> VERIFIED
    tmp = tempfile.mkdtemp()
    rig = _controlled_rig(tmp)
    _controlled_baseline(rig, UNIT_U1, 0.20)
    _tick()
    bid = _controlled_behavior(rig)
    _tick()
    _controlled_post(rig, UNIT_U1, bid, 0.20, 0.90, "s1")
    rig["scv"].compare_controlled(
        CONCEPT, evaluation_unit_id=UNIT_U1,
        behavior_event_id=bid, session="s1")
    _tick()
    _controlled_post(rig, UNIT_U1, bid, 0.20, 0.95, "s2")
    g2 = rig["scv"].compare_controlled(
        CONCEPT, evaluation_unit_id=UNIT_U1,
        behavior_event_id=bid, session="s2")
    assert g2["repeated_improvement"] is True
    assert g2["repeated_sessions"] is True
    assert g2["latest_improves"] is True
    assert g2["status"] == STATUS_VERIFIED
    assert g2["verdict"] == VERDICT_VERIFIED

    # repeated improvements but only ONE session -> never VERIFIED
    tmp = tempfile.mkdtemp()
    rig = _controlled_rig(tmp)
    _controlled_baseline(rig, UNIT_U1, 0.20)
    _tick()
    bid = _controlled_behavior(rig)
    _tick()
    _controlled_post(rig, UNIT_U1, bid, 0.20, 0.90, "s1")
    _tick()
    _controlled_post(rig, UNIT_U1, bid, 0.20, 0.95, "s1")
    g3 = rig["scv"].compare_controlled(
        CONCEPT, evaluation_unit_id=UNIT_U1,
        behavior_event_id=bid, session="s1")
    assert g3["repeated_improvement"] is True
    assert g3["repeated_sessions"] is False
    assert g3["verdict"] == VERDICT_NOT_VERIFIED


# ── T8 — the negative gate stays intra-event (decline) ─────────────────────
def test_c7_t8_intra_event_decline_is_the_negative_gate():
    tmp = tempfile.mkdtemp()
    rig = _controlled_rig(tmp)
    _controlled_baseline(rig, UNIT_U1, 0.20)
    _tick()
    bid = _controlled_behavior(rig)
    _tick()
    _controlled_post(rig, UNIT_U1, bid, 0.90, 0.50, "s1")
    g = rig["scv"].compare_controlled(
        CONCEPT, evaluation_unit_id=UNIT_U1,
        behavior_event_id=bid, session="s1")
    ev = g["post_events"][0]
    assert ev["declined_intra_event"] is True
    assert ev["improved_vs_baseline"] is True  # 0.50 > baseline 0.20
    assert g["negative_outcome"] is True
    assert g["verdict"] == VERDICT_NOT_VERIFIED


# ── T9 — fail-safe: missing / truncated / incomplete link never verifies ───
def test_c7_t9_incomparable_never_verifies():
    # (a) baseline missing entirely
    tmp = tempfile.mkdtemp()
    rig = _controlled_rig(tmp)
    _tick()
    bid = _controlled_behavior(rig)
    _tick()
    _controlled_post(rig, UNIT_U1, bid, 0.30, 0.90, "s1")
    g = rig["scv"].compare_controlled(
        CONCEPT, evaluation_unit_id=UNIT_U1,
        behavior_event_id=bid, session="s1")
    assert g["comparable"] is False
    assert g["comparability_reason"] == "baseline_missing"
    assert g["verdict"] == VERDICT_NOT_VERIFIED

    # (b) the correction link cannot be resolved to a real event
    tmp = tempfile.mkdtemp()
    rig = _controlled_rig(tmp)
    _controlled_baseline(rig, UNIT_U1, 0.40)
    _tick()
    g = rig["scv"].compare_controlled(
        CONCEPT, evaluation_unit_id=UNIT_U1,
        behavior_event_id="does-not-exist", session="s1")
    assert g["comparable"] is False
    assert g["comparability_reason"] == "behavior_event_not_found"
    assert g["verdict"] == VERDICT_NOT_VERIFIED

    # (c) an event without the correction link is not admitted as a post event
    tmp = tempfile.mkdtemp()
    rig = _controlled_rig(tmp)
    _controlled_baseline(rig, UNIT_U1, 0.40)
    _tick()
    bid = _controlled_behavior(rig)
    _tick()
    orphan = _controlled_post(rig, UNIT_U1, "", 0.30, 0.95, "s1")
    g = rig["scv"].compare_controlled(
        CONCEPT, evaluation_unit_id=UNIT_U1,
        behavior_event_id=bid, session="s1")
    assert orphan  # the orphan event exists but is not part of the group
    assert g["post_events"] == []
    assert g["status"] == STATUS_PENDING


# ── T10 — replay / duplicate reprocessing is idempotent ────────────────────
def test_c7_t10_replay_is_idempotent():
    tmp = tempfile.mkdtemp()
    rig = _controlled_rig(tmp)
    _controlled_baseline(rig, UNIT_U1, 0.20)
    _tick()
    bid = _controlled_behavior(rig)
    _tick()
    _controlled_post(rig, UNIT_U1, bid, 0.20, 0.90, "s1")
    _tick()
    _controlled_post(rig, UNIT_U1, bid, 0.20, 0.95, "s2")

    first = rig["scv"].compare_controlled(
        CONCEPT, evaluation_unit_id=UNIT_U1,
        behavior_event_id=bid, session="s2")
    n = len(first["post_events"])
    again = first
    for _ in range(3):
        again = rig["scv"].compare_controlled(
            CONCEPT, evaluation_unit_id=UNIT_U1,
            behavior_event_id=bid, session="s2")
        assert len(again["post_events"]) == n
        assert again["improvements_after"] == first["improvements_after"]
        assert again["session_ids"] == first["session_ids"]
        assert again["comparison_id"] == first["comparison_id"]


# ── T11 — restart / persistence preserves the group honestly ───────────────
def test_c7_t11_restart_preserves_comparisons():
    tmp = tempfile.mkdtemp()
    rig = _controlled_rig(tmp)
    _controlled_baseline(rig, UNIT_U1, 0.20)
    _tick()
    bid = _controlled_behavior(rig)
    _tick()
    _controlled_post(rig, UNIT_U1, bid, 0.20, 0.90, "s1")
    rig["scv"].compare_controlled(
        CONCEPT, evaluation_unit_id=UNIT_U1,
        behavior_event_id=bid, session="s1")
    _tick()
    _controlled_post(rig, UNIT_U1, bid, 0.20, 0.95, "s2")
    before = rig["scv"].compare_controlled(
        CONCEPT, evaluation_unit_id=UNIT_U1,
        behavior_event_id=bid, session="s2")
    assert before["status"] == STATUS_VERIFIED

    # fresh stores from the same data dir (restart)
    reuse2 = KnowledgeReuseStore(data_dir=tmp)
    eng2 = BehavioralAdaptationEngine(event_bus=None, data_dir=tmp)
    eng2.set_reuse_store(reuse2)
    scv2 = SelfCorrectionStore(data_dir=tmp)
    scv2.set_reuse_store(reuse2)
    scv2.set_behavioral_engine(eng2)

    after = scv2.find_comparison(CONCEPT, UNIT_U1, bid)
    assert after is not None
    assert after["status"] == before["status"]
    assert after["verdict"] == before["verdict"]
    assert after["post_events"] == before["post_events"]
    assert after["improvement_sessions"] == before["improvement_sessions"]

    # recompute on the reloaded store keeps the same counts (no inflation)
    recomputed = scv2.compare_controlled(
        CONCEPT, evaluation_unit_id=UNIT_U1,
        behavior_event_id=bid, session="s2")
    assert len(recomputed["post_events"]) == len(before["post_events"])
    assert recomputed["status"] == before["status"]


# ── T12 — determinism across isolated subprocesses ─────────────────────────
C7_RUNNER = textwrap.dedent(
    """
    import hashlib, json, sys
    sys.path.insert(0, sys.argv[1])
    data_dir = sys.argv[2]
    bid = sys.argv[3]

    from core.knowledge_reuse import KnowledgeReuseStore
    from core.behavioral_adaptation import BehavioralAdaptationEngine
    from core.self_correction import SelfCorrectionStore

    concept = "Ultimate Raspberry"
    unit = "eval_u1"

    reuse = KnowledgeReuseStore(data_dir=data_dir)
    eng = BehavioralAdaptationEngine(event_bus=None, data_dir=data_dir)
    eng.set_reuse_store(reuse)
    scv = SelfCorrectionStore(data_dir=data_dir)
    scv.set_reuse_store(reuse)
    scv.set_behavioral_engine(eng)

    g = scv.compare_controlled(concept, evaluation_unit_id=unit,
                               behavior_event_id=bid, session="s2")
    proj = {
        "comparison_id": g["comparison_id"],
        "concept": g["concept"],
        "evaluation_unit_id": g["evaluation_unit_id"],
        "behavior_event_id": g["behavior_event_id"],
        "pre_event_id": g["pre_event_id"],
        "pre_confidence": g["pre_confidence"],
        "post_events": g["post_events"],
        "session_ids": g["session_ids"],
        "improvement_sessions": g["improvement_sessions"],
        "repeated_sessions": g["repeated_sessions"],
        "latest_post_event_id": g["latest_post_event_id"],
        "latest_improves": g["latest_improves"],
        "comparable": g["comparable"],
        "comparability_reason": g["comparability_reason"],
        "improvements_after": g["improvements_after"],
        "repeated_improvement": g["repeated_improvement"],
        "negative_outcome": g["negative_outcome"],
        "status": g["status"],
        "verdict": g["verdict"],
    }
    payload = json.dumps(proj, sort_keys=True, default=str)
    print(hashlib.sha256(payload.encode("utf-8")).hexdigest())
    """
)


def test_c7_t12_determinism_across_subprocesses():
    tmp = tempfile.mkdtemp()
    rig = _controlled_rig(tmp)
    _controlled_baseline(rig, UNIT_U1, 0.20)
    _tick()
    bid = _controlled_behavior(rig)
    _tick()
    _controlled_post(rig, UNIT_U1, bid, 0.20, 0.90, "s1")
    rig["scv"].compare_controlled(
        CONCEPT, evaluation_unit_id=UNIT_U1,
        behavior_event_id=bid, session="s1")
    _tick()
    _controlled_post(rig, UNIT_U1, bid, 0.20, 0.95, "s2")
    # persist the group so the subprocesses recompute from IDENTICAL events
    rig["scv"].compare_controlled(
        CONCEPT, evaluation_unit_id=UNIT_U1,
        behavior_event_id=bid, session="s2")

    backend_dir = os.path.abspath(
        os.path.join(os.path.dirname(__file__), ".."))
    digests = set()
    for seed in (0, 1, 42, 7, 123, 987654):
        env = dict(os.environ)
        env["PYTHONPATH"] = backend_dir + os.pathsep + env.get("PYTHONPATH", "")
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["PYTHONHASHSEED"] = str(seed)
        proc = subprocess.run(
            [sys.executable, "-c", C7_RUNNER, backend_dir, tmp, bid],
            capture_output=True, text=True, env=env, cwd=backend_dir)
        assert proc.returncode == 0, proc.stderr
        digests.add(proc.stdout.strip())
    assert len(digests) == 1, digests
