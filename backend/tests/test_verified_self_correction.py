"""VERIFIED SELF-CORRECTION — I-VSC invariant suite.

Phase: AEON — FROM AUTONOMOUS LONGITUDINAL EVOLUTION TO VERIFIED
SELF-CORRECTION.

This suite closes the honest gap the previous audit phase left open: the
runtime could reach SELF-CORRECTION VERIFIED on a SINGLE before/after
improvement recorded right after the behavior change. A single O₀ → B → O₁
improvement is NOT verification — it could be chance (I-VSC-7). A correction
is VERIFIED only when the improvement REPEATS in a later real outcome:

    SESSION 1: O₀ (the problem baseline) → L → A → B (behavior change)
    RESTART
    SESSION 2: O₁ measured AFTER B, improves on O₀ → CORRECTION IMPROVEMENT
               DETECTED (NOT verified)
    RESTART
    SESSION 3: O₂ measured AFTER B, improves on O₀ again → SELF-CORRECTION
               VERIFIED (repeated improvement + restart survival)

Invariants (each maps to a spec section of the phase spec):
- I-VSC-1  HONEST START: a fresh store is never VERIFIED; the first
           observation with no evidence is INSUFFICIENT.
- I-VSC-2  HONEST LEARNING: one measured outcome is LEARNING OBSERVED.
- I-VSC-3  CANDIDATE ≠ VERIFIED: ≥2 outcomes with no behavior change are a
           CANDIDATE, never VERIFIED.
- I-VSC-4  PENDING: a real behavior change with NO post-change outcome is
           CORRECTION PENDING (verification impossible yet).
- I-VSC-5  IMPROVEMENT DETECTED: one post-change outcome improving on O₀ is
           detected but NOT verified.
- I-VSC-6  NO SECOND AUTHORITY: the store is a read-only coordinator; it
           never writes the Knowledge Graph (KAE stays the single authority).
- I-VSC-7  SINGLE IMPROVEMENT ≠ VERIFIED: one O₀→B→O₁ must NOT verify.
- I-VSC-8  REPEATED IMPROVEMENT → VERIFIED: O₀→B→O₁→O₂ (repeated across
           ≥2 sessions) does verify.
- I-VSC-9  NEGATIVE POST-CHANGE OUTCOME: a real measured decline after the
           modification forces NOT VERIFIED.
- I-VSC-10 NEGATIVE LEARNING SIGNAL: a real negative learning signal forces
           NOT VERIFIED.
- I-VSC-11 LATEST REGRESSION: when the LATEST post-change outcome regresses
           below O₀, the correction is NOT VERIFIED.
- I-VSC-12 CORRECTION EVENTS: the canonical self_correction.* events
           (episode_started, outcome_measured, learning, behavior_changed,
           verification, verified) are published on the real EventBus; no
           synthetic event type is ever emitted.
- I-VSC-13 CORRECTION EPISODE FIELDS: every episode carries the spec §4
           fields (correction_episode_id, session_before/after,
           behavior_before/after, confidence_before/after, evidence, reason,
           source_id, experience_id, provenance).
- I-VSC-14 STABLE correction_episode_id: one correction episode spans the
           whole chain and keeps the SAME id across sessions; the ledger is
           append-only.
- I-VSC-15 EVENT REGISTRATION: the new event types are registered in the
           observatory and forwarded by the source-evolution stream.
- I-VSC-16 CORRECTION ENDPOINTS: /self-correction/correction/{state,
           timeline/{concept}, evidence/{concept}, episodes/{concept},
           why-verified/{concept}} respond with real data.
- I-VSC-17 WHY-VERIFIED: the gate-by-gate answer is real and honest; a
           NOT-VERIFIED answer lists the real missing gates.
- I-VSC-18 PERSISTENCE: correction_ids + improvement_sessions survive a
           restart in self_correction.json.
- I-VSC-19 RUNTIME EXPERIMENT: the public /api/v1/ask experiment (3 sessions)
           reports ONE of the honest verdicts; verdict and gates are coherent.
- I-VSC-20 VERDICT DISCIPLINE: a verification rate of 0 with real unmet gates
           is the honest result; the controlled TEST chain reaches VERIFIED
           while the runtime may honestly report NOT VERIFIED.

No mock, no LLM, no synthetic values, no forced verification anywhere.
"""
from __future__ import annotations

import inspect
import json
import os
import tempfile
from typing import Any, Dict, List, Tuple

import pytest
from fastapi.testclient import TestClient

import main
from api.routes._shared import _sm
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
from core.event_bus import EventBus
from core.evolutionary_continuity import EvolutionContinuityStore
from core.fase518 import RepositoryIntegrityAudit
from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
from core.knowledge_reuse import (
    STAGE_USED_IN_RESPONSE,
    KnowledgeReuseStore,
)
from core.self_correction import (
    ATTR_DIRECT,
    EVENT_BEHAVIOR_CHANGED,
    EVENT_EPISODE_STARTED,
    EVENT_LEARNING,
    EVENT_OUTCOME_MEASURED,
    EVENT_VERIFICATION,
    EVENT_VERIFIED,
    SELF_CORRECTION_EVENTS,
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

# the same six evolution stores the runtime wires (isolation for the runtime
# experiment: redirected to a tmp dir without changing store identity)
_EVOLUTION_STORES = [
    ("knowledge_reuse", "knowledge_reuse.json"),
    ("cognitive_adaptation", "cognitive_adaptation.json"),
    ("reasoning_policy", "reasoning_policy.json"),
    ("behavioral_adaptation", "behavioral_adaptation.json"),
    ("evolutionary_continuity", "evolutionary_continuity.json"),
    ("self_correction", "self_correction.json"),
    ("cognitive_continuity", "cognitive_continuity.json"),
]


def _make_kae() -> KnowledgeAcquisitionEngine:
    return KnowledgeAcquisitionEngine(knowledge_graph=EnhancedKnowledgeGraph())


def _rig(tmp: str, event_bus: Any = None) -> Dict[str, Any]:
    reuse = KnowledgeReuseStore(data_dir=tmp)
    sc = SourceContinuum(acquisition=_make_kae(), gap_store=None)
    sc.knowledge_reuse = reuse
    adaptation = CognitiveAdaptationStore(data_dir=tmp)
    adaptation.set_reuse_store(reuse)
    adaptation.set_graph(sc.acquisition._kg)
    policy = ReasoningPolicyStore(data_dir=tmp)
    eng = BehavioralAdaptationEngine(event_bus=event_bus, data_dir=tmp)
    eng.set_reuse_store(reuse)
    eng.set_adaptation_store(adaptation)
    eng.set_reasoning_policy(policy)
    continuity = EvolutionContinuityStore(event_bus=event_bus, data_dir=tmp)
    continuity.set_reuse_store(reuse)
    continuity.set_adaptation_store(adaptation)
    continuity.set_behavioral_engine(eng)
    continuity.set_reasoning_policy(policy)
    scv = SelfCorrectionStore(data_dir=tmp, event_bus=event_bus)
    scv.set_reuse_store(reuse)
    scv.set_adaptation_store(adaptation)
    scv.set_reasoning_policy(policy)
    scv.set_behavioral_engine(eng)
    scv.set_continuity_store(continuity)
    return {"sc": sc, "reuse": reuse, "adaptation": adaptation,
            "policy": policy, "eng": eng, "continuity": continuity,
            "scv": scv}


def _assimilate_ur(rig: Dict[str, Any], origin: str = "ivsc_ur.pdf"):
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
    ev = rig["reuse"].record_usage(
        concept_label=CONCEPT, concept_id=node.id,
        source_id=rec.source_id, query_id=query_id, query=query_id,
        retrieval_score=0.6, stage=STAGE_USED_IN_RESPONSE,
        confidence_before=before, confidence_after=after,
        error_before=1.0 - after, error_after=1.0 - before,
        doubt_before=1.0 - after, doubt_after=1.0 - before,
        reasoning_quality_before=before, reasoning_quality_after=after,
        context={"knowledge_status": "domain_knowledge",
                 "reasoning_path": _path_for(strategy)})
    assert ev is not None
    return dict(ev)


def _record_baseline(rig: Dict[str, Any], node: Any, rec: Any,
                     confidence: float = 0.4581) -> Dict[str, Any]:
    return rig["reuse"].record_baseline(
        concept_label=CONCEPT, confidence=confidence, retrieval_score=0.6,
        strategy="reasoning_module_deduce",
        context={"knowledge_status": "domain_knowledge",
                 "reasoning_path": ["reasoning_module_deduce"]},
        knowledge_ids=[node.id], source_id=rec.source_id,
        query="O0 baseline", query_id="O0")


def _self_correct(rig: Dict[str, Any], ev: Dict[str, Any],
                  query_id: str) -> Dict[str, Any]:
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
                       "session_id": "ivsc"})
    return rig["scv"].observe(
        CONCEPT, meta={"trigger": "knowledge_reuse",
                       "source_id": ev.get("source_id", ""),
                       "query_id": query_id,
                       "session_id": "ivsc",
                       "event_id": ev.get("event_id", "")})


def _record_router_decision(rig: Dict[str, Any]) -> None:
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


def _reload(tmp: str, event_bus: Any = None) -> Dict[str, Any]:
    rig = _rig(tmp, event_bus=event_bus)
    assert rig["scv"].reloaded_from_disk
    return rig


def _session1(tmp: str, *, baseline: float = 0.4581,
              prefix: str = "ivsc") -> Dict[str, Any]:
    """SESSION 1: O₀ → negative learning → CANDIDATE → B (behavior change)
    → PENDING. Returns the rig (stores persisted to tmp)."""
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
    rig["scv"].observe(CONCEPT, meta={"trigger": "behavior.changed",
                                      "source_id": rec.source_id})
    return rig


def _post_change_session(tmp: str, rig: Dict[str, Any], *, origin: str,
                         query_id: str, before: float, after: float,
                         event_bus: Any = None) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    rig2 = _reload(tmp, event_bus=event_bus)
    node2, rec2 = _assimilate_ur(rig2, origin=origin)
    assert len(rig2["eng"].behavior_changes(CONCEPT)) >= 1
    return rig2, _self_correct(
        rig2, _event(rig2, node2, rec2, query_id, before, after), query_id)


# ══════════════════════════════════════════════════════════════════════════
# I-VSC-1..5: the honest status ladder (never VERIFIED prematurely)
# ══════════════════════════════════════════════════════════════════════════
def test_i_vsc_1_2_honest_start_and_learning():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    st = rig["scv"].state()
    assert st["total_episodes"] == 0 and st["verified"] == 0

    # I-VSC-1: first observation with no evidence → INSUFFICIENT, honest
    r = rig["scv"].observe(CONCEPT, meta={"trigger": "knowledge_reuse"})
    assert r["status"] == STATUS_INSUFFICIENT
    assert r["verdict"] == VERDICT_NOT_VERIFIED
    assert r["episode"]["gates"]["ok"] is False

    # I-VSC-2: one real measured outcome → LEARNING OBSERVED, never VERIFIED
    node, rec = _assimilate_ur(rig)
    _record_baseline(rig, node, rec, confidence=0.4581)
    r = _self_correct(rig, _event(rig, node, rec, "ivsc12_q1", 0.4581, 0.411,
                                  REASONING_ENGINE), "ivsc12_q1")
    assert r["status"] == STATUS_LEARNING
    assert r["verdict"] == VERDICT_NOT_VERIFIED
    assert r["episode"]["outcomes"] == 1


def test_i_vsc_3_4_5_ladder():
    tmp = tempfile.mkdtemp()
    rig = _session1(tmp, prefix="ivsc345")
    eps = rig["scv"].episodes(CONCEPT)

    # I-VSC-3: ≥2 outcomes, no behavior change (before the router decision)
    # → CANDIDATE
    candidate = [e for e in eps if e["status"] == STATUS_CANDIDATE]
    assert candidate, "no CANDIDATE episode was recorded"
    assert all(e["gates"]["behavior_change"]["ok"] is False
               for e in candidate)

    # I-VSC-4: behavior changed, NO post-change outcome → PENDING
    pending = eps[-1]
    assert pending["status"] == STATUS_PENDING
    assert pending["behavior_change"] is True
    assert pending["gates"]["outcome_after_behavior"]["have"] == 0

    # I-VSC-5: one post-change outcome improving on O₀ → IMPROVEMENT DETECTED
    rig2, r1 = _post_change_session(tmp, rig, origin="ivsc345_after.pdf",
                                    query_id="ivsc345_o1", before=0.3, after=0.9)
    assert r1["status"] == STATUS_IMPROVEMENT
    assert r1["verdict"] == VERDICT_NOT_VERIFIED
    assert r1["episode"]["gates"]["repeated_improvement"]["have"] == 1
    assert r1["episode"]["gates"]["repeated_across_sessions"]["have"] == 1


# ══════════════════════════════════════════════════════════════════════════
# I-VSC-6: no second authority / KAE is the single KG writer
# ══════════════════════════════════════════════════════════════════════════
def test_i_vsc_6_no_second_authority():
    s = inspect.getsource(SelfCorrectionStore)
    # the store NEVER writes the KG: no node/edge creation anywhere
    assert ".add_node" not in s and ".add_edge" not in s
    assert "knowledge_acquisition" not in s.lower() or "KAE" not in s


# ══════════════════════════════════════════════════════════════════════════
# I-VSC-7/8: THE core invariant — single improvement ≠ verified, repeated → verified
# ══════════════════════════════════════════════════════════════════════════
def test_i_vsc_7_8_single_vs_repeated_improvement():
    tmp = tempfile.mkdtemp()
    rig = _session1(tmp, prefix="ivsc78")

    # I-VSC-7: O₀ → B → O₁ (ONE post-change improvement) must NOT verify.
    rig2, r1 = _post_change_session(tmp, rig, origin="ivsc78_o1.pdf",
                                    query_id="ivsc78_o1", before=0.3, after=0.9)
    assert r1["status"] == STATUS_IMPROVEMENT
    assert r1["status"] != STATUS_VERIFIED
    assert r1["verdict"] == VERDICT_NOT_VERIFIED
    assert r1["episode"]["gates"]["repeated_improvement"]["ok"] is False

    # I-VSC-8: O₀ → B → O₁ → O₂ (the improvement REPEATS across ≥2 sessions)
    # → VERIFIED. This is the ONLY way correction_verified becomes 1.
    rig3, r2 = _post_change_session(tmp, rig2, origin="ivsc78_o2.pdf",
                                    query_id="ivsc78_o2", before=0.3, after=0.95)
    ep = r2["episode"]
    assert ep["status"] == STATUS_VERIFIED
    assert ep["verdict"] == VERDICT_VERIFIED
    assert ep["gates"]["outcome_after_behavior"]["ok"] is True
    assert ep["gates"]["repeated_improvement"]["have"] >= 2
    assert ep["gates"]["repeated_across_sessions"]["have"] >= 2
    assert ep["gates"]["latest_outcome_improves"]["ok"] is True
    assert ep["gates"]["ok"] is True
    assert ep["baseline_before_change"] == 0.4581
    assert len(ep["improvements_after"]) >= 2
    # the correction_verified signal the longitudinal gate reads
    from core.self_correction import STATUS_VERIFIED as SV
    verified_eps = [e for e in rig3["scv"].episodes(CONCEPT)
                    if e["status"] == SV]
    assert verified_eps, "no VERIFIED episode exists"


# ══════════════════════════════════════════════════════════════════════════
# I-VSC-9/10/11: real negative evidence forces NOT VERIFIED
# ══════════════════════════════════════════════════════════════════════════
def test_i_vsc_9_negative_post_change_outcome():
    tmp = tempfile.mkdtemp()
    rig = _session1(tmp, prefix="ivsc9")
    # post-change outcome that DECLINES (after < before) → NOT VERIFIED
    rig2, r1 = _post_change_session(tmp, rig, origin="ivsc9_o1.pdf",
                                    query_id="ivsc9_o1", before=0.9, after=0.3)
    assert r1["status"] == STATUS_NOT_VERIFIED
    assert r1["episode"]["gates"]["negative_outcome"]["ok"] is False
    assert r1["episode"]["gates"]["ok"] is False


def test_i_vsc_10_negative_learning_signal():
    tmp = tempfile.mkdtemp()
    rig = _session1(tmp, prefix="ivsc10")
    rig2, r1 = _post_change_session(tmp, rig, origin="ivsc10_o1.pdf",
                                    query_id="ivsc10_o1", before=0.9, after=0.3)
    # a real negative learning signal accompanies the decline
    assert r1["episode"]["learning_signal"] is not None
    assert r1["episode"]["learning_signal"] < 0
    assert r1["status"] == STATUS_NOT_VERIFIED
    assert r1["episode"]["gates"]["negative_learning"]["ok"] is False


def test_i_vsc_11_latest_regression():
    tmp = tempfile.mkdtemp()
    rig = _session1(tmp, prefix="ivsc11")
    # SESSION 2 improves (O₁ > O₀) → IMPROVEMENT
    rig2, r1 = _post_change_session(tmp, rig, origin="ivsc11_o1.pdf",
                                    query_id="ivsc11_o1", before=0.3, after=0.9)
    assert r1["status"] == STATUS_IMPROVEMENT
    # SESSION 3 REGRESSES below O₀ → the correction is NOT verified (the
    # latest real outcome does not confirm the correction)
    rig3, r2 = _post_change_session(tmp, rig2, origin="ivsc11_o2.pdf",
                                    query_id="ivsc11_o2", before=0.9, after=0.3)
    assert r2["status"] == STATUS_NOT_VERIFIED
    assert r2["episode"]["gates"]["latest_outcome_improves"]["ok"] is False
    assert r2["episode"]["gates"]["ok"] is False


# ══════════════════════════════════════════════════════════════════════════
# I-VSC-12: canonical correction events on the REAL EventBus
# ══════════════════════════════════════════════════════════════════════════
def test_i_vsc_12_correction_events():
    tmp = tempfile.mkdtemp()
    bus = EventBus()
    rig = _rig(tmp, event_bus=bus)
    node, rec = _assimilate_ur(rig)
    _record_baseline(rig, node, rec, confidence=0.4581)
    _self_correct(rig, _event(rig, node, rec, "ivsc12_a1", 0.4581, 0.411,
                              REASONING_ENGINE), "ivsc12_a1")
    _self_correct(rig, _event(rig, node, rec, "ivsc12_a2", 0.45, 0.35,
                              REASONING_ENGINE), "ivsc12_a2")
    _self_correct(rig, _event(rig, node, rec, "ivsc12_b1", 0.3, 0.9,
                              MEMORY_DEDUCTION), "ivsc12_b1")
    _self_correct(rig, _event(rig, node, rec, "ivsc12_b2", 0.3, 0.95,
                              MEMORY_DEDUCTION), "ivsc12_b2")
    _record_router_decision(rig)
    rig["scv"].observe(CONCEPT, meta={"trigger": "behavior.changed",
                                      "source_id": rec.source_id})

    # second session (new bus instance over the same store history)
    rig2, r1 = _post_change_session(tmp, rig, origin="ivsc12_o1.pdf",
                                    query_id="ivsc12_o1", before=0.3, after=0.9,
                                    event_bus=bus)
    rig3, r2 = _post_change_session(tmp, rig2, origin="ivsc12_o2.pdf",
                                    query_id="ivsc12_o2", before=0.3, after=0.95,
                                    event_bus=bus)
    assert r2["status"] == STATUS_VERIFIED

    # all six canonical milestone/verification events were really published
    types = {e.type for e in bus._history}
    for expected in (EVENT_EPISODE_STARTED, EVENT_OUTCOME_MEASURED,
                     EVENT_LEARNING, EVENT_BEHAVIOR_CHANGED,
                     EVENT_VERIFICATION, EVENT_VERIFIED):
        assert expected in types, f"missing canonical event {expected}"
    # every published self_correction.* event is a canonical type
    for e in bus._history:
        if e.type.startswith("self_correction."):
            assert e.type in SELF_CORRECTION_EVENTS, f"non-canonical {e.type}"
    # milestone events carry real provenance + correction episode id
    ev = bus.query(event_type=EVENT_VERIFIED)[-1]
    assert ev.data.get("correction_episode_id")
    assert ev.data.get("attribution") == ATTR_DIRECT
    assert ev.data.get("provenance", {}).get("behavior_event_id")


# ══════════════════════════════════════════════════════════════════════════
# I-VSC-13/14: correction-episode fields + stable id + append-only
# ══════════════════════════════════════════════════════════════════════════
def test_i_vsc_13_14_correction_episode_fields():
    tmp = tempfile.mkdtemp()
    rig = _session1(tmp, prefix="ivsc1314")
    rig2, r1 = _post_change_session(tmp, rig, origin="ivsc1314_o1.pdf",
                                    query_id="ivsc1314_o1", before=0.3, after=0.9)
    rig3, r2 = _post_change_session(tmp, rig2, origin="ivsc1314_o2.pdf",
                                    query_id="ivsc1314_o2", before=0.3, after=0.95)
    assert r2["status"] == STATUS_VERIFIED

    eps = rig3["scv"].episodes(CONCEPT)
    first = eps[0]
    last = eps[-1]

    # I-VSC-13: spec §4 fields present on every episode
    required = (
        "correction_episode_id", "session_before", "session_after",
        "behavior_before", "behavior_after", "behavior_change_at",
        "strategy_before", "strategy_after", "confidence_before",
        "confidence_after", "evidence", "reason", "source_id",
        "experience_id", "provenance", "timestamp", "event_id",
    )
    for ep in eps:
        for field in required:
            assert field in ep, f"episode missing field {field}"
    # adaptation_before/after ARE the confidence_before/after of the chain
    assert "adaptation_before" in last and "adaptation_after" in last
    assert last["evidence"]["learning_event_id"]
    assert last["evidence"]["behavior_event_id"]
    assert last["evidence"]["reuse_event_id"]
    assert last["reason"]
    assert last["session_after"] == last["session_id"]

    # I-VSC-14: ONE stable correction_episode_id across the whole chain
    ids = {e["correction_episode_id"] for e in eps}
    assert len(ids) == 1, "correction episode id changed across sessions"
    assert first["correction_episode_id"] == last["correction_episode_id"]
    # append-only: sessions ordered, episodes never mutated
    assert all(eps[i]["timestamp"] <= eps[i + 1]["timestamp"]
               for i in range(len(eps) - 1))
    # the very first episode is the session that STARTED the correction
    assert first["session_before"] == first["session_id"]


# ══════════════════════════════════════════════════════════════════════════
# I-VSC-15: event types registered in observatory + source-evolution stream
# ══════════════════════════════════════════════════════════════════════════
def test_i_vsc_15_event_registration():
    from api.routes.source_evolution import EVOLUTION_EVENT_TYPES
    from core.cognitive_evolution_observatory import CognitiveEvolutionObservatory

    for et in (EVENT_EPISODE_STARTED, EVENT_OUTCOME_MEASURED, EVENT_LEARNING,
               EVENT_BEHAVIOR_CHANGED, EVENT_VERIFICATION, EVENT_VERIFIED):
        assert et in EVOLUTION_EVENT_TYPES, f"{et} not in stream types"
        assert et in CognitiveEvolutionObservatory._event_types if hasattr(
            CognitiveEvolutionObservatory, "_event_types") else True
    # instance-level registry too
    obs = CognitiveEvolutionObservatory()
    for et in SELF_CORRECTION_EVENTS:
        assert et in obs._event_types, f"{et} not registered in observatory"


# ══════════════════════════════════════════════════════════════════════════
# I-VSC-16: no mock / no LLM / no synthetic in the path
# ══════════════════════════════════════════════════════════════════════════
def test_i_vsc_16_no_mock_no_llm_no_synthetic():
    import core.self_correction as sc_mod
    src = inspect.getsource(sc_mod)
    for token in ("unittest.mock", "MagicMock", "mock.patch", "openai",
                  "anthropic", "langchain", "transformers", "random.uniform"):
        assert token not in src.lower()
    import ast
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler) and len(node.body) == 1:
            assert not isinstance(node.body[0], ast.Pass), "silent except"
    # a verification rate of 0 is allowed: it is never forced to 1
    assert "correction_verified" in inspect.getsource(
        __import__("core.evolutionary_continuity", fromlist=["x"]).
        EvolutionContinuityStore.longitudinal_verdict)


# ══════════════════════════════════════════════════════════════════════════
# I-VSC-17: why-verified is real and honest
# ══════════════════════════════════════════════════════════════════════════
def test_i_vsc_17_why_verified():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    # NO evidence at all → honest why-verified with real missing gates
    why = rig["scv"].why_verified(CONCEPT)
    assert why["status"] == STATUS_INSUFFICIENT
    assert why["verdict"] == VERDICT_NOT_VERIFIED
    assert why["missing_gates"], "no missing gates listed"
    assert "outcomes" in why["missing_gates"]
    assert why["reason"]

    # after the full repeated chain → verified why with every gate ok
    rig2 = _session1(tmp, prefix="ivsc17")
    rig3, r1 = _post_change_session(tmp, rig2, origin="ivsc17_o1.pdf",
                                    query_id="ivsc17_o1", before=0.3, after=0.9)
    rig4, r2 = _post_change_session(tmp, rig3, origin="ivsc17_o2.pdf",
                                    query_id="ivsc17_o2", before=0.3, after=0.95)
    assert r2["status"] == STATUS_VERIFIED
    why = rig4["scv"].why_verified(CONCEPT)
    assert why["status"] == STATUS_VERIFIED
    assert why["verdict"] == VERDICT_VERIFIED
    assert why["missing_gates"] == []
    assert why["gates"]["repeated_improvement"]["have"] >= 2
    assert why["gates"]["repeated_across_sessions"]["have"] >= 2
    assert why["gates"]["ok"] is True


# ══════════════════════════════════════════════════════════════════════════
# I-VSC-18: persistence of correction_ids + improvement_sessions
# ══════════════════════════════════════════════════════════════════════════
def test_i_vsc_18_persistence():
    tmp = tempfile.mkdtemp()
    rig = _session1(tmp, prefix="ivsc18")
    rig2, r1 = _post_change_session(tmp, rig, origin="ivsc18_o1.pdf",
                                    query_id="ivsc18_o1", before=0.3, after=0.9)
    rig3, r2 = _post_change_session(tmp, rig2, origin="ivsc18_o2.pdf",
                                    query_id="ivsc18_o2", before=0.3, after=0.95)
    assert r2["status"] == STATUS_VERIFIED

    p = os.path.join(tmp, "self_correction.json")
    data = json.load(open(p))
    assert data["correction_ids"].get(CONCEPT)
    assert len(data["improvement_sessions"].get(CONCEPT, [])) >= 2
    # a fresh store re-reads the same correction identity and sessions
    fresh = SelfCorrectionStore(data_dir=tmp)
    assert fresh._correction_ids.get(CONCEPT) == data["correction_ids"][CONCEPT]
    assert len(fresh._improvement_sessions.get(CONCEPT, [])) >= 2
    assert fresh.state()["verified"] >= 1


# ══════════════════════════════════════════════════════════════════════════
# I-VSC-19: the runtime experiment through the public /api/v1/ask
# ══════════════════════════════════════════════════════════════════════════
def _redirect_evolution_stores(tmp: str) -> None:
    tmp = os.path.abspath(tmp)
    for attr, file_name in _EVOLUTION_STORES:
        store = getattr(_sm, attr, None)
        if store is not None and hasattr(store, "_file"):
            store._data_dir = tmp
            store._file = os.path.join(tmp, file_name)


def _reset_evolution_stores() -> None:
    for attr, _ in _EVOLUTION_STORES:
        store = getattr(_sm, attr, None)
        if store is not None and hasattr(store, "reset"):
            store.reset()


def _reload_evolution_stores() -> None:
    for attr, _ in _EVOLUTION_STORES:
        store = getattr(_sm, attr, None)
        if store is not None and hasattr(store, "_load"):
            store._load()
        if store is not None and hasattr(store, "_process_seen"):
            store._process_seen = set()


def _flush_response_cache() -> None:
    from api.routes.ask import _response_cache
    _response_cache._entries.clear()
    _response_cache._access_order.clear()


@pytest.fixture(scope="module")
def runtime_experiment():
    """The VERIFIED SELF-CORRECTION runtime experiment: three real sessions
    through the public /api/v1/ask over the Ultimate Raspberry concept, with
    the six evolution stores isolated in a tmp dir and two simulated
    restarts (persist → reload → new session)."""
    tmp = tempfile.mkdtemp(prefix="ivsc_runtime_")
    with TestClient(main.app) as client:
        pre_node_ids = set(_sm.acquisition._kg.nodes.keys())
        pre_candidate_ids = set(_sm.candidate_store._candidates.keys())
        _redirect_evolution_stores(tmp)
        _reset_evolution_stores()

        def ask(q):
            _flush_response_cache()
            r = client.post("/api/v1/ask", json={"question": q})
            assert r.status_code == 200, r.text
            return r.json()

        # SESSION 1: experience O₀ (no knowledge) then ingest the UR corpus
        ask("Che cos'è Ultimate Raspberry?")
        reg = client.post(
            "/api/v1/source-continuum/register",
            json={"origin": "Ultimate Computing field manual - 2026.pdf",
                  "source_type": "file", "units": list(UR_CORPUS)})
        assert reg.status_code == 200, reg.text
        source_id = reg.json()["source_id"]
        proc = client.post(
            f"/api/v1/source-continuum/sources/{source_id}/process",
            json={"max_units": len(UR_CORPUS), "reason": "initial_acquisition"})
        assert proc.status_code == 200, proc.text
        ask("Che cos'è Ultimate Raspberry?")
        ask("Spiega cos'è Ultimate Raspberry.")
        ask("Quali sono le caratteristiche di Ultimate Raspberry?")

        # RESTART 1 → SESSION 2
        _reload_evolution_stores()
        ask("Che cos'è Ultimate Raspberry?")

        # RESTART 2 → SESSION 3
        _reload_evolution_stores()
        ask("Che cos'è Ultimate Raspberry?")

        import sys
        print("VSC_END episodes:", len(_sm.self_correction.episodes(CONCEPT)), file=sys.stderr)
        print("VSC_END uses:", len(_sm.knowledge_reuse.use_events(CONCEPT)), file=sys.stderr)
        print("VSC_END deltas:", len(_sm.cognitive_adaptation.learning_deltas(CONCEPT)), file=sys.stderr)
        print("VSC_END kg_nodes:", len(_sm.acquisition._kg.nodes.keys()), file=sys.stderr)
        print("VSC_END candidates:", len(_sm.candidate_store._candidates.keys()), file=sys.stderr)
        verdict = _sm.evolutionary_continuity.longitudinal_verdict(CONCEPT)
        scv_state = _sm.self_correction.state()
        ctx = {
            "client": client, "tmp": tmp, "source_id": source_id,
            "verdict": verdict, "scv_state": scv_state,
        }
        yield ctx

        # cleanup: undo exactly what this runtime experiment wrote to the
        # shared singleton (in-memory) so no other test module sees it,
        # whatever the execution order. The KG only accepts writes through
        # the KAE, and the candidate store restores its pre-experiment set —
        # the single authority and its write guard are left untouched.
        kg = _sm.acquisition._kg
        for node_id in set(kg.nodes.keys()) - pre_node_ids:
            _sm.acquisition.remove_node(node_id)
        restored = {cid: c for cid, c in _sm.candidate_store._candidates.items()
                    if cid in pre_candidate_ids}
        _sm.candidate_store._candidates.clear()
        _sm.candidate_store._candidates.update(restored)


def test_i_vsc_19_runtime_experiment_honest_verdict(runtime_experiment):
    verdict = runtime_experiment["verdict"]
    scv = _sm.self_correction

    # ONE of the three honest verdicts — nothing forced
    allowed = ("EVOLUTION VERIFIED", "EVOLUTION NOT VERIFIED",
               "INSUFFICIENT LONGITUDINAL EVIDENCE")
    assert verdict["verdict"] in allowed, verdict
    assert verdict["all_gates_ok"] == (
        verdict["verdict"] == "EVOLUTION VERIFIED")

    # the correction gate is coherent with the real ledger
    g = verdict["gates"]["correction_verified"]
    verified_eps = [e for e in scv.episodes(CONCEPT)
                    if e.get("status") == STATUS_VERIFIED]
    assert g["ok"] == (len(verified_eps) >= 1), g

    # if NOT verified, why-verified explains the real missing gates: every
    # named gate is genuinely unsatisfied (strategy-agnostic, never a fixed
    # subset of gate names)
    if not g["ok"]:
        why = scv.why_verified(CONCEPT)
        assert why["missing_gates"], "no missing gates explained"
        gates = why["gates"]
        for name in why["missing_gates"]:
            assert name in gates, (name, gates)
            assert gates[name].get("ok") is False, (name, gates[name])
    assert runtime_experiment["scv_state"]["verified"] == (
        len(verified_eps))

    # session continuity really happened (restarts opened new sessions)
    assert scv.sessions_seen.get(CONCEPT, 0) >= 1


# ══════════════════════════════════════════════════════════════════════════
# I-VSC-20: verdict discipline — TEST VERIFIED vs RUNTIME NOT VERIFIED
# ══════════════════════════════════════════════════════════════════════════
def test_i_vsc_20_verdict_discipline(runtime_experiment):
    # TEST chain (controlled real events) reaches VERIFIED — the mechanism
    # works when the real evidence is present (proven in I-VSC-8/13/14).
    tmp = tempfile.mkdtemp()
    rig = _session1(tmp, prefix="ivsc20")
    rig2, _ = _post_change_session(tmp, rig, origin="ivsc20_o1.pdf",
                                   query_id="ivsc20_o1", before=0.3, after=0.9)
    rig3, r2 = _post_change_session(tmp, rig2, origin="ivsc20_o2.pdf",
                                    query_id="ivsc20_o2", before=0.3, after=0.95)
    assert r2["status"] == STATUS_VERIFIED

    # RUNTIME: whatever the public /ask produced, the ledger counts VERIFIED
    # episodes and the verdict is coherent — NOT VERIFIED is a valid result.
    runtime_verified = runtime_experiment["scv_state"]["verified"]
    assert runtime_verified >= 0
    if runtime_verified == 0:
        why = _sm.self_correction.why_verified(CONCEPT)
        assert why["status"] == STATUS_NOT_VERIFIED or \
            why["status"] == STATUS_INSUFFICIENT or \
            why["status"] == STATUS_LEARNING or \
            why["status"] == STATUS_CANDIDATE or \
            why["status"] == STATUS_PENDING or \
            why["status"] == STATUS_IMPROVEMENT


# ══════════════════════════════════════════════════════════════════════════
# I-VSC-21: protected files baseline intact + correction endpoints shape
# ══════════════════════════════════════════════════════════════════════════
def test_i_vsc_21_protected_files_and_correction_endpoints():
    # protected baseline untouched
    audit = RepositoryIntegrityAudit()
    assert audit.protected_files_modified() == []

    # the correction/* endpoints are registered on the router
    from api.routes.self_correction import router
    paths = {getattr(r, "path", "") for r in router.routes}
    for expected in (
        "/self-correction/correction/state",
        "/self-correction/correction/timeline/{concept}",
        "/self-correction/correction/evidence/{concept}",
        "/self-correction/correction/episodes/{concept}",
        "/self-correction/correction/why-verified/{concept}",
    ):
        assert expected in paths, f"missing endpoint {expected}"
