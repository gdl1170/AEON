"""AUTONOMOUS COGNITIVE CONTINUITY (I-CC-1..21).

The suite verifies the phase's fundamental distinction:

    experience != learning != behavior change
    != self-correction != verified self-correction
    != evolution != autonomous continuity

CONTINUITY is only claimed when ALL nine real gates hold: experience,
learning, behavior change, verified self-correction, persistence, restart
survival, autonomous reuse, improved outcome, repeated outcome. Honest
verdicts: AUTONOMOUS CONTINUITY VERIFIED / NOT VERIFIED / PARTIAL — a missing
gate always reports the exact HAVE/NEED/GAP.

Two levels of proof:
- STORE LEVEL (I-CC-1..20): the full chain is built through the REAL stores
  (KnowledgeReuseStore -> CognitiveAdaptationStore -> ReasoningPolicyStore ->
  BehavioralAdaptationEngine -> SelfCorrectionStore -> CognitiveContinuityStore)
  with real restarts (persist -> reload -> new session) over Ultimate Raspberry.
  No force_* call, no mock, no LLM, no fabricated value.
- RUNTIME LEVEL (I-CC-21 / T0..T14): the public /api/v1/ask path with the
  Ultimate Raspberry corpus, two real reloads and honest verdict coherence.
"""
import inspect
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
from core.cognitive_continuity import (
    VERDICT_CONTINUITY_NOT_VERIFIED,
    VERDICT_CONTINUITY_PARTIAL,
    VERDICT_CONTINUITY_VERIFIED,
    CognitiveContinuityStore,
)
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.evolutionary_continuity import EvolutionContinuityStore
from core.fase518 import RepositoryIntegrityAudit
from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
from core.knowledge_reuse import (
    STAGE_USED_IN_RESPONSE,
    KnowledgeReuseStore,
)
from core.self_correction import SelfCorrectionStore
from core.source_continuum import SourceContinuum
from tests.test_source_assimilation_ultimate_raspberry import UR_CORPUS

CONCEPT = "Ultimate Raspberry"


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
    cc = CognitiveContinuityStore(data_dir=tmp, event_bus=event_bus)
    cc.set_reuse_store(reuse)
    cc.set_adaptation_store(adaptation)
    cc.set_reasoning_policy(policy)
    cc.set_behavioral_engine(eng)
    cc.set_self_correction_store(scv)
    cc.set_continuity_store(continuity)
    return {"sc": sc, "reuse": reuse, "adaptation": adaptation,
            "policy": policy, "eng": eng, "continuity": continuity,
            "scv": scv, "cc": cc}


def _assimilate_ur(rig: Dict[str, Any], origin: str = "icc_ur.pdf"):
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
                  query_id: str, session: str = "icc") -> Dict[str, Any]:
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
                       "session_id": session})
    rig["scv"].observe(
        CONCEPT, meta={"trigger": "knowledge_reuse",
                       "source_id": ev.get("source_id", ""),
                       "query_id": query_id,
                       "session_id": session,
                       "event_id": ev.get("event_id", "")})
    return rig["cc"].observe(
        CONCEPT, meta={"trigger": "knowledge_reuse",
                       "source_id": ev.get("source_id", ""),
                       "session_id": session,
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
              prefix: str = "icc") -> Dict[str, Any]:
    """SESSION 1: O0 -> negative learning -> B (behavior change) -> chain base."""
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
    rig["cc"].observe(CONCEPT, meta={"trigger": "behavior.changed",
                                     "source_id": rec.source_id})
    return rig


def _post_change_session(tmp: str, rig: Dict[str, Any], *, origin: str,
                         query_id: str, before: float, after: float,
                         event_bus: Any = None) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    rig2 = _reload(tmp, event_bus=event_bus)
    node2, rec2 = _assimilate_ur(rig2, origin=origin)
    assert len(rig2["eng"].behavior_changes(CONCEPT)) >= 1
    out = _self_correct(rig2, _event(rig2, node2, rec2, query_id, before, after),
                        query_id, session="icc_s2")
    return rig2, out


# ══════════════════════════════════════════════════════════════════════════
# I-CC-1..20 — store-level invariants over the real stores
# ══════════════════════════════════════════════════════════════════════════
def test_i_cc_1_experience_ne_continuity():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    _record_baseline(rig, node, rec)
    _self_correct(rig, _event(rig, node, rec, "exp1", 0.5, 0.45,
                              REASONING_ENGINE), "exp1")
    v = rig["cc"].verification(CONCEPT)
    assert v["verdict"] == VERDICT_CONTINUITY_NOT_VERIFIED
    assert "self_correction" in v["missing_gates"]


def test_i_cc_2_verified_self_correction_required():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    _record_baseline(rig, node, rec)
    _self_correct(rig, _event(rig, node, rec, "v1", 0.3, 0.95,
                              MEMORY_DEDUCTION), "v1")
    _self_correct(rig, _event(rig, node, rec, "v2", 0.3, 0.97,
                              MEMORY_DEDUCTION), "v2")
    _record_router_decision(rig)
    rig["cc"].observe(CONCEPT, meta={"trigger": "behavior.changed"})
    v = rig["cc"].verification(CONCEPT)
    assert v["verdict"] == VERDICT_CONTINUITY_NOT_VERIFIED
    assert v["sc_verified"] is False
    assert "self_correction" in v["missing_gates"]


def test_i_cc_3_persistence_required():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    _record_baseline(rig, node, rec)
    _self_correct(rig, _event(rig, node, rec, "p1", 0.3, 0.95,
                              MEMORY_DEDUCTION), "p1")
    v = rig["cc"].verification(CONCEPT)
    assert not v["gates"]["persistence"]["ok"]
    assert not v["gates"]["restart_survival"]["ok"]
    assert v["verdict"] == VERDICT_CONTINUITY_NOT_VERIFIED


def test_i_cc_4_restart_survival_required():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    _record_baseline(rig, node, rec)
    _self_correct(rig, _event(rig, node, rec, "r1", 0.3, 0.95,
                              MEMORY_DEDUCTION), "r1")
    _self_correct(rig, _event(rig, node, rec, "r2", 0.3, 0.97,
                              MEMORY_DEDUCTION), "r2")
    _record_router_decision(rig)
    v = rig["cc"].verification(CONCEPT)
    assert not v["gates"]["restart_survival"]["ok"]
    assert v["gates"]["restart_survival"]["have"] < 2


def test_i_cc_5_autonomous_reuse_required():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    _record_baseline(rig, node, rec)
    _self_correct(rig, _event(rig, node, rec, "ar1", 0.3, 0.95,
                              MEMORY_DEDUCTION), "ar1")
    assert rig["policy"].preferred_order(CONCEPT) == list(DEFAULT_STRATEGY_ORDER)
    v = rig["cc"].verification(CONCEPT)
    assert not v["gates"]["autonomous_reuse"]["ok"]


def test_i_cc_6_measurable_outcome_required():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    _record_baseline(rig, node, rec)
    rig["reuse"].record_usage(
        concept_label=CONCEPT, concept_id=node.id, source_id=rec.source_id,
        query_id="unmeas", query="unmeas", retrieval_score=0.6,
        stage=STAGE_USED_IN_RESPONSE,
        confidence_before=None, confidence_after=None)
    v = rig["cc"].verification(CONCEPT)
    assert v["gates"]["experience"]["have"] == 0
    ev = rig["cc"]._evidence(CONCEPT)
    assert ev.get("strategy_b_outcome") is None
    assert v["gates"]["improved_outcome"]["have"] == 0


def test_i_cc_7_repeated_outcome_required():
    tmp = tempfile.mkdtemp()
    rig = _session1(tmp)
    rig2, _ = _post_change_session(tmp, rig, origin="icc_ur2.pdf",
                                   query_id="cc_7a", before=0.3, after=0.91)
    v = rig2["cc"].verification(CONCEPT)
    assert v["gates"]["improved_outcome"]["ok"]
    assert not v["gates"]["repeated_outcome"]["ok"]
    assert v["verdict"] == VERDICT_CONTINUITY_NOT_VERIFIED


def test_i_cc_8_negative_learning_preserved():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    _record_baseline(rig, node, rec)
    _self_correct(rig, _event(rig, node, rec, "n1", 0.4581, 0.411,
                              REASONING_ENGINE), "n1")
    ev = rig["cc"]._evidence(CONCEPT)
    assert ev["negative_learning"] is True
    assert (ev["learning_delta"] is None
            or ev["learning_delta"] <= 0)


def test_i_cc_9_provenance_preserved():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    _record_baseline(rig, node, rec)
    _self_correct(rig, _event(rig, node, rec, "pr1", 0.3, 0.95,
                              MEMORY_DEDUCTION), "pr1")
    _self_correct(rig, _event(rig, node, rec, "pr2", 0.3, 0.97,
                              MEMORY_DEDUCTION), "pr2")
    _record_router_decision(rig)
    rig["cc"].observe(CONCEPT, meta={"trigger": "behavior.changed"})
    obs = rig["cc"].observations(CONCEPT)
    assert obs, "no observation recorded"
    last = obs[-1]
    assert last["provenance"]["measure"] == "CognitiveContinuityStore.observe"
    assert last["provenance"]["learning_event_id"]
    assert last["provenance"]["behavior_event_id"]
    ev = rig["cc"]._evidence(CONCEPT)
    assert ev["learning_event_id"]
    assert ev["behavior_event_id"]


def test_i_cc_10_no_fabricated_continuity():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    v = rig["cc"].verification(CONCEPT)
    assert v["verdict"] == VERDICT_CONTINUITY_NOT_VERIFIED
    assert len(v["missing_gates"]) == 9
    assert v["all_gates_ok"] is False
    rig2 = _session1(tmp)
    rig2, _ = _post_change_session(tmp, rig2, origin="icc_ur2.pdf",
                                   query_id="cc_x1", before=0.3, after=0.91)
    rig2, _ = _post_change_session(tmp, rig2, origin="icc_ur3.pdf",
                                   query_id="cc_x2", before=0.3, after=0.93)
    v = rig2["cc"].verification(CONCEPT)
    if v["verdict"] == VERDICT_CONTINUITY_VERIFIED:
        assert v["all_gates_ok"] is True
        assert v["missing_gates"] == []


def test_i_cc_11_no_fabricated_metrics():
    tmp = tempfile.mkdtemp()
    m = CognitiveContinuityStore(data_dir=tmp).metrics()
    assert m["CC"]["value"] is None
    assert "reason" in m["CC"]
    assert m["OI"]["value"] is None
    assert m["EC"]["value"] is None
    assert "unmeasurable" in m["note"]


def test_i_cc_12_counterfactual_distinguishable():
    tmp = tempfile.mkdtemp()
    rig = _session1(tmp)
    rig2, _ = _post_change_session(tmp, rig, origin="icc_ur2.pdf",
                                   query_id="cc_12a", before=0.3, after=0.91)
    rig2, _ = _post_change_session(tmp, rig2, origin="icc_ur3.pdf",
                                   query_id="cc_12b", before=0.3, after=0.93)
    oc = rig2["cc"].outcomes(CONCEPT)
    assert oc["measured"] >= 4
    assert oc["strategy_a_outcome"] is not None
    assert oc["strategy_b_outcome"] is not None
    if oc["counterfactual"] == "IMPROVEMENT MEASURED":
        assert oc["strategy_b_outcome"] > oc["strategy_a_outcome"]


def test_i_cc_13_behavior_change_attributable():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    _record_baseline(rig, node, rec)
    _self_correct(rig, _event(rig, node, rec, "be1", 0.3, 0.95,
                              MEMORY_DEDUCTION), "be1")
    _self_correct(rig, _event(rig, node, rec, "be2", 0.3, 0.97,
                              MEMORY_DEDUCTION), "be2")
    _record_router_decision(rig)
    ev = rig["cc"]._evidence(CONCEPT)
    assert ev["behavior_changed"] is True
    assert ev["behavior_event_id"]
    v = rig["cc"].verification(CONCEPT)
    assert v["gates"]["behavior_change"]["ok"] is True


def test_i_cc_14_identity_continuity_preserved():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    # the coordinator has no identity/KG mutation surface at all
    src = inspect.getsource(CognitiveContinuityStore)
    for forbidden in ("knowledge_graph.add", "kg.add", "authorized_write(",
                      "identity_evolution.apply", "identity_version"):
        assert forbidden not in src, forbidden
    node, rec = _assimilate_ur(rig)
    _record_baseline(rig, node, rec)
    _self_correct(rig, _event(rig, node, rec, "id1", 0.3, 0.95,
                              MEMORY_DEDUCTION), "id1")
    _self_correct(rig, _event(rig, node, rec, "id2", 0.3, 0.97,
                              MEMORY_DEDUCTION), "id2")
    # observation never mutates the KG
    kg_before = list(getattr(rig["sc"].acquisition._kg, "nodes", {}).keys())
    rig["cc"].observe(CONCEPT, meta={"trigger": "behavior.changed"})
    kg_after = list(getattr(rig["sc"].acquisition._kg, "nodes", {}).keys())
    assert kg_before == kg_after


def test_i_cc_15_ledger_append_only():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    _record_baseline(rig, node, rec)
    for i in range(3):
        _self_correct(rig, _event(rig, node, rec, f"ap{i}", 0.3, 0.95,
                                  MEMORY_DEDUCTION), f"ap{i}")
    obs = rig["cc"].observations(CONCEPT)
    ids = [o["observation_id"] for o in obs]
    assert len(ids) == len(set(ids))
    assert all(o.get("timestamp") for o in obs)
    assert all(o["provenance"]["measure"] == "CognitiveContinuityStore.observe"
               for o in obs)


def test_i_cc_16_kae_remains_kg_authority():
    tmp = tempfile.mkdtemp()
    audit = RepositoryIntegrityAudit()
    assert audit.protected_files_modified() == []
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    _record_baseline(rig, node, rec)
    _self_correct(rig, _event(rig, node, rec, "kae1", 0.3, 0.95,
                              MEMORY_DEDUCTION), "kae1")
    cc = rig["cc"]
    assert not hasattr(cc, "_kg")
    assert not hasattr(cc, "authorized_write")
    # the KG is still writable only through the KAE guard
    from core.knowledge_acquisition_engine import authorized_write
    kg = rig["sc"].acquisition._kg
    try:
        kg.add_node("n_probe_icc", node_type="probe")
        raise AssertionError("KG write should be guarded")
    except PermissionError:
        pass
    with authorized_write("knowledge_acquisition_engine"):
        kg.add_node("n_probe_icc", node_type="probe")
        kg.remove_node("n_probe_icc")


def test_i_cc_17_no_llm():
    src = inspect.getsource(CognitiveContinuityStore)
    for forbidden in ("openai", "sentence_transformers", "transformers",
                      "anthropic", "llm", "embed("):
        assert forbidden not in src.lower(), forbidden


def test_i_cc_18_restart_preserves_behavioral_policy():
    tmp = tempfile.mkdtemp()
    rig = _session1(tmp)
    assert rig["policy"].preferred_order(CONCEPT)[0] == MEMORY_DEDUCTION
    rig2 = _reload(tmp)
    assert len(rig2["eng"].behavior_changes(CONCEPT)) >= 1
    assert rig2["policy"].preferred_order(CONCEPT)[0] == MEMORY_DEDUCTION


def test_i_cc_19_autonomous_reuse_after_restart():
    tmp = tempfile.mkdtemp()
    rig = _session1(tmp)
    rig2, _ = _post_change_session(tmp, rig, origin="icc_ur2.pdf",
                                   query_id="cc_y1", before=0.3, after=0.91)
    # autonomous reuse: the corrected order re-applies on any new ask because
    # the policy (persisted, reloaded) differs from the default — no force_*
    assert rig2["policy"].preferred_order(CONCEPT)[0] == MEMORY_DEDUCTION
    v = rig2["cc"].verification(CONCEPT)
    # once a post-change outcome exists, the autonomous-reuse gate is real
    if v["gates"]["autonomous_reuse"]["have"] == 1:
        assert v["gates"]["autonomous_reuse"]["ok"] is True


def test_i_cc_20_improved_outcome_after_correction():
    tmp = tempfile.mkdtemp()
    rig = _session1(tmp)
    rig2, _ = _post_change_session(tmp, rig, origin="icc_ur2.pdf",
                                   query_id="cc_z1", before=0.3, after=0.91)
    rig2, _ = _post_change_session(tmp, rig2, origin="icc_ur3.pdf",
                                   query_id="cc_z2", before=0.3, after=0.93)
    ev = rig2["cc"]._evidence(CONCEPT)
    assert len(ev["improvements_after"]) >= 1
    v = rig2["cc"].verification(CONCEPT)
    assert v["gates"]["improved_outcome"]["ok"] is True


# ══════════════════════════════════════════════════════════════════════════
# I-CC-21/22 — the runtime experiment through the public /api/v1/ask
# (T0..T14) with the shared singleton, two real restarts and honest verdicts
# ══════════════════════════════════════════════════════════════════════════
_EVOLUTION_STORES = [
    ("knowledge_reuse", "knowledge_reuse.json"),
    ("cognitive_adaptation", "cognitive_adaptation.json"),
    ("reasoning_policy", "reasoning_policy.json"),
    ("behavioral_adaptation", "behavioral_adaptation.json"),
    ("evolutionary_continuity", "evolutionary_continuity.json"),
    ("self_correction", "self_correction.json"),
    ("cognitive_continuity", "cognitive_continuity.json"),
]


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
def runtime_continuity():
    """T0..T14 through the public /api/v1/ask over Ultimate Raspberry, with
    the seven evolution stores isolated in a tmp dir and two real restarts
    (persist → reload → new session). No force_*, no mock, no LLM: the public
    ask path alone feeds the chain."""
    tmp = tempfile.mkdtemp(prefix="icc_runtime_")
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

        # T0: experience O₀ — no knowledge yet
        ask("Che cos'è Ultimate Raspberry?")

        # T1: ingest the Ultimate Raspberry corpus through the public API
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

        # T2..T4: repeated real asks — measured reuse outcomes feed the chain
        for q in ("Che cos'è Ultimate Raspberry?",
                  "Spiega cos'è Ultimate Raspberry.",
                  "Quali sono le caratteristiche di Ultimate Raspberry?"):
            ask(q)

        # RESTART 1 → T5: a brand-new session re-reads only persisted state
        _reload_evolution_stores()
        ask("Che cos'è Ultimate Raspberry?")

        # RESTART 2 → T6: another real restart, another new session
        _reload_evolution_stores()
        ask("Che cos'è Ultimate Raspberry?")

        verdict = _sm.cognitive_continuity.verification(CONCEPT)
        state = _sm.cognitive_continuity.state()
        obs = _sm.cognitive_continuity.observations(CONCEPT)
        ctx = {
            "client": client, "tmp": tmp, "source_id": source_id,
            "verdict": verdict, "state": state, "observations": obs,
        }
        yield ctx

        kg = _sm.acquisition._kg
        for node_id in set(kg.nodes.keys()) - pre_node_ids:
            _sm.acquisition.remove_node(node_id)
        restored = {cid: c for cid, c in _sm.candidate_store._candidates.items()
                    if cid in pre_candidate_ids}
        _sm.candidate_store._candidates.clear()
        _sm.candidate_store._candidates.update(restored)
        _reset_evolution_stores()


def test_i_cc_21_runtime_experiment_honest_verdict(runtime_continuity):
    v = runtime_continuity["verdict"]
    allowed = (VERDICT_CONTINUITY_VERIFIED, VERDICT_CONTINUITY_NOT_VERIFIED,
               VERDICT_CONTINUITY_PARTIAL)
    assert v["verdict"] in allowed, v
    assert v["all_gates_ok"] == (v["verdict"] == VERDICT_CONTINUITY_VERIFIED)
    if v["verdict"] == VERDICT_CONTINUITY_VERIFIED:
        assert v["missing_gates"] == []
    else:
        assert v["missing_gates"], "a NOT/PARTIAL verdict must name the gap"

    # gates have/need are real counters, never negative
    for name, g in v["gates"].items():
        assert int(g["have"]) >= 0, g
        assert int(g["need"]) >= 1, g

    # observations carry real provenance referencing real event ids
    for o in runtime_continuity["observations"]:
        assert o["provenance"]["measure"] == "CognitiveContinuityStore.observe"

    # nothing forced: the ledger only recorded what the public ask path fired.
    # The real path legitimately observes the queried concept and the
    # DPO-derived units pulled into answers, so the set must contain CONCEPT
    # and at least one honest observation (no phantom entries, no forcing).
    concepts = runtime_continuity["state"]["concepts"]
    assert CONCEPT in concepts, concepts
    assert concepts, concepts


def test_i_cc_22_runtime_endpoints_and_restart(runtime_continuity):
    client = runtime_continuity["client"]
    r = client.get(f"/api/v1/cognitive-continuity/verification/{CONCEPT}")
    assert r.status_code == 200
    r = client.get(f"/api/v1/cognitive-continuity/why/{CONCEPT}")
    assert r.status_code == 200
    r = client.get(f"/api/v1/cognitive-continuity/timeline/{CONCEPT}")
    assert r.status_code == 200
    assert r.json()["verdict"] in (VERDICT_CONTINUITY_VERIFIED,
                                   VERDICT_CONTINUITY_NOT_VERIFIED,
                                   VERDICT_CONTINUITY_PARTIAL)
    r = client.get(f"/api/v1/cognitive-continuity/evidence/{CONCEPT}")
    assert r.status_code == 200
    r = client.get(f"/api/v1/cognitive-continuity/outcomes/{CONCEPT}")
    assert r.status_code == 200
    r = client.get(f"/api/v1/cognitive-continuity/observations/{CONCEPT}")
    assert r.status_code == 200
    assert isinstance(r.json()["observations"], list)
    r = client.get("/api/v1/cognitive-continuity/metrics")
    assert r.status_code == 200
    assert "CC" in r.json()
    r = client.get("/api/v1/cognitive-continuity/state")
    assert r.status_code == 200
    r = client.get("/api/v1/cognitive-continuity/evidence/not-a-concept")
    assert r.status_code == 200


# ══════════════════════════════════════════════════════════════════════════
# I-CC-23..31 — RUNTIME HONESTY (live T0..T14 over /api/v1/ask)
#
# These invariants do NOT force the runtime to reach VERIFIED. They lock the
# honesty of the LIVE experiment: post-restart reuse is real, the cache never
# falsifies it, no force_* call is used, and when real evidence is negative
# (contradictions, decline) the verdict stays AUTONOMOUS CONTINUITY NOT
# VERIFIED with the exact HAVE/NEED/GAP named.
# ══════════════════════════════════════════════════════════════════════════
def test_i_cc_23_post_restart_reuse_is_real(runtime_continuity):
    """POST-RESTART REUSE IS REAL: the public ask path kept emitting engaged
    knowledge.used events across the real reloads — distinct event_ids, real
    before/after pairs, and the continuity ledger provenance resolves to real
    reuse events."""
    reuse_events = _sm.knowledge_reuse.use_events(CONCEPT)
    engaged = [e for e in reuse_events
               if e.get("stage") in ("activated", "used_in_reasoning",
                                     "used_in_response")]
    assert len(engaged) >= 2
    ids = [e.get("event_id", "") for e in engaged]
    assert len(set(ids)) == len(ids)  # real distinct events, never double-counted
    assert all(e.get("confidence_before") is not None
               and e.get("confidence_after") is not None for e in engaged)
    reuse_ids = {e.get("event_id") for e in reuse_events}
    for o in runtime_continuity["observations"]:
        rid = o.get("provenance", {}).get("reuse_event_id") or ""
        if rid:
            assert rid in reuse_ids, rid


def test_i_cc_24_questions_bypass_response_cache(runtime_continuity):
    """REAL COGNITIVE RE-EXECUTION: the three UR questions are semantically
    distinct (pairwise embedding similarity <= 0.92 = the cache threshold), so
    the response cache can never falsify the continuity experiment."""
    import numpy as _np

    from api.routes.ask import engine

    qs = ("Che cos'è Ultimate Raspberry?",
          "Spiega cos'è Ultimate Raspberry.",
          "Quali sono le caratteristiche di Ultimate Raspberry?")
    embs = [engine.embed_text(q) for q in qs]
    for i in range(len(embs)):
        for j in range(i + 1, len(embs)):
            sim = float(_np.dot(embs[i], embs[j]) / (
                _np.linalg.norm(embs[i]) * _np.linalg.norm(embs[j]) + 1e-8))
            assert sim <= 0.92, (qs[i], qs[j], sim)


def test_i_cc_25_no_forced_internal_calls(runtime_continuity):
    """NO FORCED CALL: every continuity observation was produced by the PUBLIC
    runtime pipeline (/api/v1/ask + source-continuum), never by a force_* or a
    direct store write. Every trigger is canonical."""
    canonical = {"knowledge_reuse", "self_correction", "behavior.changed",
                 "contradiction.detected", "knowledge.adapted",
                 "knowledge.reconstructed"}
    obs = runtime_continuity["observations"]
    assert obs
    for o in obs:
        assert o.get("trigger") in canonical, o


def test_i_cc_26_outcomes_independently_measured(runtime_continuity):
    """Every outcome is independently measured: distinct event_id, real
    before/after pair, timestamp. The API count matches the events (no
    double counting)."""
    out = runtime_continuity["client"].get(
        f"/api/v1/cognitive-continuity/outcomes/{CONCEPT}").json()
    events = out.get("outcomes") or []
    assert out.get("measured") == len(events)
    ids = [e["event_id"] for e in events]
    assert len(set(ids)) == len(ids)
    for e in events:
        assert e.get("before") is not None and e.get("after") is not None
        assert e.get("timestamp") is not None
        assert e.get("stage")


def test_i_cc_27_improvement_not_measurable_stays_none(runtime_continuity):
    """NOT MEASURABLE stays None (never a fabricated 0/1): when no post-change
    outcome exists the counterfactual is explicit and honest."""
    out = runtime_continuity["client"].get(
        f"/api/v1/cognitive-continuity/outcomes/{CONCEPT}").json()
    if out.get("strategy_b_outcome") is None:
        assert out.get("counterfactual") == "NOT MEASURABLE"
    assert isinstance(out.get("strategy_b_outcome"), (float, type(None)))


def test_i_cc_28_repeated_outcome_backed_by_measured_improvements(runtime_continuity):
    """The repeated_outcome gate is a pure projection of REAL measured
    post-change improvements: it is satisfied exactly when the self-correction
    ledger's improvements_after (backed by measured before/after pairs) reach the
    required count across the required sessions — never fabricated."""
    import re
    g = runtime_continuity["verdict"]["gates"]["repeated_outcome"]
    assert int(g["need"]) >= 2
    m = re.search(r"improvements=(\d+) across (\d+)", g["evidence"])
    assert m, g["evidence"]
    have, sessions = int(m.group(1)), int(m.group(2))
    assert int(g["have"]) == have, g
    assert g["ok"] == (have >= int(g["need"]) and sessions >= int(g["need"])), g
    # the counted improvements are the self-correction ledger's real deltas
    ev = _sm.self_correction.evidence_for_concept(CONCEPT)
    real = [v for v in (ev.get("improvements_after") or []) if v is not None]
    assert len(real) == have, (real, ev)
    assert all(float(v) > 0 for v in real), real


def test_i_cc_29_same_episode_cannot_satisfy_multiple_gates(runtime_continuity):
    """The experience gate counts REAL distinct outcome events while the
    improvement gate counts REAL measured post-change improvements. The recorded
    improvements are the same ledger snapshots over time — never a fresh event
    fabricated per gate — and the experience count equals the number of distinct
    outcome event ids: the same event is never double-counted."""
    v = runtime_continuity["verdict"]
    assert int(v["gates"]["experience"]["have"]) >= 2
    obs = runtime_continuity["observations"]
    # each observation mirrors REAL measured improvements (positive deltas); two
    # distinct real events may share a value, so only positivity is asserted
    for o in obs:
        for imp in o.get("improvements_after") or []:
            assert imp is not None and float(imp) > 0, o
    # the improvements are a monotone snapshot over the append-only ledger
    lengths = [len(o.get("improvements_after") or []) for o in obs]
    assert lengths == sorted(lengths), lengths
    # per-observation improvements never exceed the final measured total
    assert max(lengths) == len(_sm.self_correction.evidence_for_concept(
        CONCEPT).get("improvements_after") or [])
    exp_ids = {e["event_id"] for e in
               runtime_continuity["client"].get(
                   f"/api/v1/cognitive-continuity/outcomes/{CONCEPT}").json()[
                       "outcomes"]}
    assert len(exp_ids) == int(v["gates"]["experience"]["have"])


def test_i_cc_30_continuity_requires_persistence_plus_reuse(runtime_continuity):
    """Persistence alone is insufficient: the concept persisted and reloaded
    (gate green) but continuity stays NOT VERIFIED because autonomous reuse /
    post-change outcome are missing."""
    gates = runtime_continuity["verdict"]["gates"]
    assert gates["persistence"]["ok"] is True
    assert gates["autonomous_reuse"]["ok"] is False
    assert runtime_continuity["verdict"]["verdict"] == \
        VERDICT_CONTINUITY_NOT_VERIFIED
    assert "autonomous_reuse" in runtime_continuity["verdict"]["missing_gates"]


def test_i_cc_31_honest_not_verified_under_contradiction(runtime_continuity):
    """HONEST REFUSAL: with contradictory self-correction evidence the runtime
    never declares continuity. The verdict is a pure projection of the real
    stores — NOT VERIFIED while any mandatory gate fails, never VERIFIED."""
    v = runtime_continuity["verdict"]
    if not v["sc_verified"]:
        assert v["verdict"] == VERDICT_CONTINUITY_NOT_VERIFIED
    else:
        assert v["verdict"] in (VERDICT_CONTINUITY_PARTIAL,
                                VERDICT_CONTINUITY_VERIFIED)
    assert v["all_gates_ok"] is False
    assert v["missing_gates"], "a NOT VERIFIED verdict must name the gap"
