"""BEHAVIORAL COGNITIVE ADAPTATION — I-BEH invariant suite.

The audit that separates REAL behavioral change from retrieval-only change,
built on the same "Ultimate Raspberry" lineage used by the reuse/adaptation
suites. The whole suite is grounded in real stores (no mocks, no LLM).

Invariants covered:
- I-BEH-1  LEARNING ≠ BEHAVIORAL CHANGE: knowledge.adapted / reuse alone NEVER
           emits `behavior.changed`; with no experience the router uses the
           DEFAULT strategy order.
- I-BEH-2  BEHAVIORAL CHANGE REQUIRES BEFORE/AFTER: `behavior.changed` exists
           only when a real decision difference (chosen ≠ default) is recorded.
- I-BEH-3  RETRIEVAL ADAPTATION ≠ REASONING ADAPTATION: a retrieval-overlay
           change never claims a reasoning-preference change.
- I-BEH-4  REASONING ≠ NEURAL: a reasoning-policy reorder never claims a
           neural substrate change.
- I-BEH-5  NEURAL REQUIRES REAL EXPERIENCE: no experience → no neural claim.
- I-BEH-6  IDENTITY STABLE: identity block untouched by behavioral adaptation.
- I-BEH-7  HISTORY NEVER DELETED: decision/meta ledgers append-only.
- I-BEH-8  PROVENANCE SURVIVES: behavior.changed entries carry context +
           strategy + evidence provenance.
- I-BEH-9  NO FABRICATED behavior.changed: events come only from recorded
           decision differences, never automatically.
- I-BEH-10 NO LLM / NO KG WRITE: behavioral_adaptation.py imports no model and
           writes no Knowledge Graph.
- I-BEH-11 FUTURE INTERACTIONS OBSERVE THE ADAPTATION: after learning the
           order differs and a decision is recorded for the SAME context.
- I-BEH-12 GENERALIZATION IS MEASURED: an equivalent problem in a NEW context
           (original source removed) can only reorder via the measured
           'general' aggregate — or honestly stays default.

Plus the ULTIMATE RASPBERRY experiment T0..T8: baseline → source → reuse →
outcome → learning → adaptation → second reuse → comparison. Results are
recorded honestly; "NO BEHAVIORAL CHANGE DETECTED" is a valid outcome.
"""
import inspect
import os
import tempfile
from typing import Any, Dict

from core.behavioral_adaptation import (
    DEFAULT_STRATEGY_ORDER,
    MIN_EVIDENCE_USES,
    BehavioralAdaptationEngine,
    ReasoningPolicyStore,
)
from core.cognitive_adaptation import CognitiveAdaptationStore
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
from core.knowledge_reuse import (
    STAGE_USED_IN_RESPONSE,
    KnowledgeReuseStore,
)
from core.source_continuum import SourceContinuum
from tests.test_source_assimilation_ultimate_raspberry import UR_CORPUS


def _make_kae() -> KnowledgeAcquisitionEngine:
    return KnowledgeAcquisitionEngine(knowledge_graph=EnhancedKnowledgeGraph())


def _rig(tmp: str) -> Dict[str, Any]:
    """Real longitudinal rig: continuum + reuse + adaptation + behavioral."""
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
    return {"sc": sc, "reuse": reuse, "adaptation": adaptation,
            "policy": policy, "eng": eng}


def _assimilate_ur(rig: Dict[str, Any], origin: str = "ur_behavioral.pdf"):
    sc = rig["sc"]
    rec = sc.register_source("", origin=origin, source_type="file",
                             units=list(UR_CORPUS))
    sc.process_source(rec.source_id, max_units=len(UR_CORPUS))
    kg = sc.acquisition._kg
    node = next((n for n in getattr(kg, "nodes", {}).values()
                 if getattr(n, "label", "") == "Ultimate Raspberry"), None)
    assert node is not None
    return node, rec


def _reuse_and_adapt(rig: Dict[str, Any], node: Any, rec: Any, query_id: str,
                     before: float, after: float) -> Dict[str, Any]:
    """Mirror the real pipeline: record_usage (emits knowledge.used) → the
    adaptation store absorbs it and the behavioral layer records the outcome."""
    ev = rig["reuse"].record_usage(
        concept_label="Ultimate Raspberry", concept_id=node.id,
        source_id=rec.source_id, query_id=query_id, query=query_id,
        retrieval_score=0.6, stage=STAGE_USED_IN_RESPONSE,
        confidence_before=before, confidence_after=after,
        error_before=None if after is None else 1.0 - after,
        error_after=None if before is None else 1.0 - before,
        doubt_before=None if after is None else 1.0 - after,
        doubt_after=None if before is None else 1.0 - before,
        reasoning_quality_before=before, reasoning_quality_after=after)
    assert ev is not None
    ld = rig["adaptation"].apply_reuse_outcome(dict(ev))
    assert ld is not None
    return ld


def _train_policy(policy: ReasoningPolicyStore, context: str = "Ultimate Raspberry",
                  cycles: int = 3) -> None:
    """Real repeated outcomes: MEMORY_DEDUCTION succeeds, REASONING_ENGINE
    fails — the measurable strategy preference that CAN reorder the router."""
    for i in range(cycles):
        policy.record_outcome(context, "MEMORY_DEDUCTION", sign="success",
                              quality=0.9, event_id=f"e_{i}",
                              source_id="src_raspberry")
        policy.record_outcome(context, "REASONING_ENGINE", sign="failure",
                              quality=0.2, event_id=f"f_{i}",
                              source_id="src_raspberry")


# ── I-BEH-1: learning ≠ behavioral change ───────────────────────────────
def test_i_beh_1_learning_is_not_behavioral_change():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    eng = rig["eng"]

    # reuse + learning happen (real evidence), no behavior.changed emitted
    _reuse_and_adapt(rig, node, rec, "q1", before=0.3, after=0.8)
    _reuse_and_adapt(rig, node, rec, "q2", before=0.4, after=0.9)
    assert len(eng.behavior_changes("Ultimate Raspberry")) == 0
    # no experience → the router would use the DEFAULT order (I-BEH-1)
    assert rig["policy"].preferred_order("Ultimate Raspberry") == list(
        DEFAULT_STRATEGY_ORDER)
    assert rig["policy"].preferred_order("Ultimate Raspberry")[0] == "REASONING_ENGINE"
    # what_changed is honest: no behavioral claim
    wc = eng.what_changed("Ultimate Raspberry")
    assert wc["dimensions"]["reasoning_preference"]["changed"] is False
    assert "No evidence of deeper cognitive adaptation" in wc["statement"]


# ── I-BEH-2/9: behavior.changed requires a real decision difference ─────
def test_i_beh_2_9_behavior_changed_only_on_real_decision_difference():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    _train_policy(rig["policy"], context="Ultimate Raspberry")
    eng = rig["eng"]

    # a real decision happened (chosen != default) → behavior.changed
    dec = rig["policy"].decision_record(
        "Ultimate Raspberry",
        default_order=list(DEFAULT_STRATEGY_ORDER),
        chosen_order=["MEMORY_DEDUCTION", "REASONING_ENGINE",
                      "GRAPH_CONCEPT", "DOMAIN_COMPOSITION",
                      "INTENT_BUILDER", "ONTOLOGY_TRAVERSAL"],
        why="learned strategy preference reordered execution",
        evidence=[{"context": "Ultimate Raspberry", "strategy": "MEMORY_DEDUCTION",
                   "preference": 0.87}], behavior_changed=True)
    assert dec["behavior_changed"] is True
    # the SAME decision with no difference never produces a behavioral claim
    dec2 = rig["policy"].decision_record(
        "Ultimate Raspberry",
        default_order=list(DEFAULT_STRATEGY_ORDER),
        chosen_order=list(DEFAULT_STRATEGY_ORDER),
        why="no experience — default strategy order",
        evidence=[], behavior_changed=False)
    assert dec2["behavior_changed"] is False
    assert len(eng.behavior_changes("Ultimate Raspberry")) == 0
    # what_changed reflects the REAL last decision, not the earlier training
    wc = eng.what_changed("Ultimate Raspberry")
    assert wc["dimensions"]["reasoning_preference"]["changed"] is False
    assert "No behavioral change detected" in wc["statement"]


# ── I-BEH-3/4: retrieval ≠ reasoning ≠ neural ───────────────────────────
def test_i_beh_3_4_retrieval_reasoning_neural_are_distinct_dimensions():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    eng = rig["eng"]

    # retrieval-only change (adaptation overlay), NO reasoning policy input
    _reuse_and_adapt(rig, node, rec, "q1", before=0.3, after=0.8)
    wc = eng.what_changed("Ultimate Raspberry")
    # retrieval dimension may be real, but reasoning dimension stays unchanged
    assert wc["dimensions"]["reasoning_preference"]["changed"] is False
    assert wc["dimensions"]["neural"]["changed"] is False
    assert wc["dimensions"]["relations"]["changed"] is False
    # concept_utility is overlay state, NOT a reasoning/behavioral claim
    assert "concept_utility" in wc["dimensions"]


# ── I-BEH-5: neural requires real experience ────────────────────────────
def test_i_beh_5_neural_requires_real_experience():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    eng = rig["eng"]
    # neutral/no-evidence reuse touches nothing neural
    rig["reuse"].record_usage(
        concept_label="Ultimate Raspberry", concept_id=node.id,
        source_id=rec.source_id, query_id="q_neutral", query="q_neutral",
        retrieval_score=0.6, stage=STAGE_USED_IN_RESPONSE,
        confidence_before=None, confidence_after=None,
        error_before=None, error_after=None,
        doubt_before=None, doubt_after=None,
        reasoning_quality_before=None, reasoning_quality_after=None)
    wc = eng.what_changed("Ultimate Raspberry")
    assert wc["dimensions"]["neural"]["changed"] is False


# ── I-BEH-6: identity stable ────────────────────────────────────────────
def test_i_beh_6_identity_stable():
    from models.cognitive_state import CognitiveState

    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    cs = CognitiveState()
    rig["adaptation"].set_cognitive_state(cs)
    rig["eng"].set_cognitive_state(cs)
    identity_before = (cs.to_dict() or {}).get("identity") or {}

    _reuse_and_adapt(rig, node, rec, "q1", before=0.3, after=0.8)
    rig["eng"].decide("Ultimate Raspberry", error=0.7, doubt=0.6,
                      trigger="knowledge_reuse")
    state_after = cs.to_dict() or {}
    assert (state_after.get("identity") or {}) == identity_before
    wc = rig["eng"].what_changed("Ultimate Raspberry")
    assert wc["dimensions"]["identity"] in ("stable", "unavailable")
    assert wc["dimensions"]["identity"] == "stable" or not (cs.to_dict() or {}).get("identity")


# ── I-BEH-7/8: history append-only + provenance survives ────────────────
def test_i_beh_7_8_history_append_only_provenance_preserved():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    eng = rig["eng"]

    eng.decide("Ultimate Raspberry", error=0.7, doubt=0.6,
               trigger="knowledge_reuse")
    n_meta = len(eng.meta_decisions("Ultimate Raspberry"))
    eng.decide("Ultimate Raspberry", error=0.3, doubt=0.4,
               trigger="knowledge_reuse")
    assert len(eng.meta_decisions("Ultimate Raspberry")) == n_meta + 1

    # provenance-carrying behavior change record
    ev = eng.record_behavior_change(
        "Ultimate Raspberry", strategy="MEMORY_DEDUCTION",
        default_order=list(DEFAULT_STRATEGY_ORDER),
        chosen_order=["MEMORY_DEDUCTION"] + [s for s in DEFAULT_STRATEGY_ORDER
                                             if s != "MEMORY_DEDUCTION"],
        evidence=[{"context": "Ultimate Raspberry", "strategy": "MEMORY_DEDUCTION",
                   "preference": 0.87}], why="learned preference")
    assert ev is not None
    changes = eng.behavior_changes("Ultimate Raspberry")
    assert len(changes) == 1
    assert changes[0]["concept"] == "Ultimate Raspberry"
    assert changes[0]["strategy"] == "MEMORY_DEDUCTION"
    assert changes[0]["evidence"]


# ── I-BEH-10: no LLM, no KG write in the behavioral module ──────────────
def test_i_beh_10_no_llm_no_kg_write_in_behavioral_module():
    src = inspect.getsource(__import__(
        "core.behavioral_adaptation", fromlist=["x"]))
    for token in ("openai", "langchain", "transformers", "sentence_transformers"):
        assert token not in src
    # KAE is never imported; no KG write gateway is ever touched
    assert "KnowledgeAcquisitionEngine" not in src
    assert "authorized_write" not in src
    assert "kg.add_node" not in src and "add_relation" not in src


# ── I-BEH-11: future interactions observe the adaptation ────────────────
def test_i_beh_11_future_interaction_observes_adaptation():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    policy = rig["policy"]
    _train_policy(policy, context="Ultimate Raspberry")

    order = policy.preferred_order("Ultimate Raspberry")
    assert order[0] == "MEMORY_DEDUCTION"  # real reorder in the same context
    assert order != list(DEFAULT_STRATEGY_ORDER)
    # the policy carries measurable evidence per strategy
    ev = policy.context_evidence("Ultimate Raspberry")
    assert "MEMORY_DEDUCTION" in ev
    assert int(ev["MEMORY_DEDUCTION"]["successes"]) >= MIN_EVIDENCE_USES
    assert policy.strategy_preference("Ultimate Raspberry",
                                      "MEMORY_DEDUCTION") > policy.strategy_preference(
        "Ultimate Raspberry", "REASONING_ENGINE")


# ── I-BEH-12: generalization is measured (equivalent problem, new context) ─
def test_i_beh_12_generalization_measured_or_honestly_default():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    policy = rig["policy"]

    # NO training anywhere → a new context stays at the default order
    assert policy.preferred_order("nuovo_contesto") == list(DEFAULT_STRATEGY_ORDER)

    # train only on the ORIGINAL context (the source will then be removed)
    _train_policy(policy, context="Ultimate Raspberry")
    gen_order = policy.preferred_order("nuovo_contesto_equivalente")
    # cross-context transfer is real and measured via the 'general' aggregate
    assert policy.context_evidence("general")  # real aggregate exists
    if gen_order != list(DEFAULT_STRATEGY_ORDER):
        assert gen_order[0] == "MEMORY_DEDUCTION"
    else:
        # honest outcome: no transfer strong enough — a valid result
        assert gen_order == list(DEFAULT_STRATEGY_ORDER)


# ── THE ULTIMATE RASPBERRY EXPERIMENT: T0..T8 ───────────────────────────
def test_ultimate_raspberry_behavioral_experiment_t0_t8():
    """Control → learning → control, recorded honestly.

    T0 baseline: no experience → default order.
    T1 source assimilated (KG node exists, LEVEL 0).
    T2 reuse #1 → outcome → learning (LEVEL 2).
    T3 the source is REMOVED from the graph (original source gone).
    T4 equivalent problem in a NEW context → the router must decide.
    T5 the decision is recorded; behavior.changed ONLY if chosen != default.
    T6 comparison: a second interaction on the new context.
    T8 honest verdict — never fabricated.
    """
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    eng = rig["eng"]
    policy = rig["policy"]

    # T0 — baseline, no experience
    assert policy.preferred_order("raspberry") == list(DEFAULT_STRATEGY_ORDER)

    # T1 — knowledge stored (LEVEL 0)
    lv0 = eng.behavior_level("Ultimate Raspberry")
    assert lv0["level"] >= 0
    assert lv0["evidence"]["knowledge_stored"] is True

    # T2 — reuse → outcome → learning (measured positive pair)
    _reuse_and_adapt(rig, node, rec, "t2_q1", before=0.3, after=0.85)
    _reuse_and_adapt(rig, node, rec, "t2_q2", before=0.4, after=0.9)
    lv2 = eng.behavior_level("Ultimate Raspberry")
    assert lv2["level"] >= 2  # reused + utility measured

    # train the reasoning policy on the original context (real outcomes)
    _train_policy(policy, context="Ultimate Raspberry")
    assert policy.preferred_order("Ultimate Raspberry")[0] == "MEMORY_DEDUCTION"

    # T3 — the ORIGINAL SOURCE is removed from the graph
    kg = rig["sc"].acquisition._kg
    for nid, n in list(getattr(kg, "nodes", {}).items()):
        if getattr(n, "label", "") == "Ultimate Raspberry":
            del kg.nodes[nid]
    assert eng.behavior_level("Ultimate Raspberry")["evidence"]["knowledge_stored"] is False

    # T4 — equivalent problem in a NEW context (no direct evidence there)
    new_context = "raspberry_training_contest"
    order = policy.preferred_order(new_context)
    changed = order != list(DEFAULT_STRATEGY_ORDER)

    # T5 — the router records the real decision for the new context
    dec = policy.decision_record(
        new_context,
        default_order=list(DEFAULT_STRATEGY_ORDER),
        chosen_order=list(order),
        why="generalized strategy preference" if changed
            else "no experience — default strategy order",
        evidence=[{"context": new_context, "strategy": order[0],
                   "source": "generalized" if changed else "none"}],
        behavior_changed=changed)
    assert dec["behavior_changed"] == changed
    # mirror the router: behavior.changed is emitted ONLY on a real difference
    if changed:
        eng.record_behavior_change(
            new_context, strategy=order[0],
            default_order=list(DEFAULT_STRATEGY_ORDER),
            chosen_order=list(order),
            evidence=[{"context": new_context, "strategy": order[0],
                       "source": "generalized"}],
            why="generalized strategy preference")
    changes = eng.behavior_changes(new_context)
    if changed:
        # REAL behavioral change: the equivalent problem is handled differently
        assert len(changes) == 1
        assert changes[0]["chosen_order"][0] == "MEMORY_DEDUCTION"
        lv4 = eng.behavior_level(new_context)
        assert lv4["level"] == 4  # observable behavioral change
        # the generalization is attributable to the measured 'general' aggregate
        assert policy.context_evidence("general")
    else:
        # honest, valid outcome: NO BEHAVIORAL CHANGE DETECTED
        assert len(changes) == 0
        wc = eng.what_changed(new_context)
        assert "No behavioral change detected" in wc["statement"]

    # T6 — second interaction on the new context is stable / consistent
    order2 = policy.preferred_order(new_context)
    assert order2 == order  # deterministic given the same evidence


# ── persistence round-trip preserves both ledgers ───────────────────────
def test_behavioral_persists_ledgers_across_reload():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    _train_policy(rig["policy"], context="Ultimate Raspberry")
    rig["eng"].decide("Ultimate Raspberry", error=0.7, doubt=0.6,
                      trigger="knowledge_reuse")
    n_meta = len(rig["eng"].meta_decisions("Ultimate Raspberry"))

    policy2 = ReasoningPolicyStore(data_dir=tmp)
    eng2 = BehavioralAdaptationEngine(event_bus=None, data_dir=tmp)
    assert eng2.overview()["meta_decisions"] >= 1
    assert len(eng2.meta_decisions("Ultimate Raspberry")) == n_meta
    assert policy2.preferred_order("Ultimate Raspberry")[0] == "MEMORY_DEDUCTION"


# ── E2E: protected files baseline intact ────────────────────────────────
def test_protected_files_baseline_intact_behavioral():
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


# ── E2E: behavioral endpoints over the live stack ───────────────────────
def test_e2e_behavioral_endpoints_live():
    from fastapi.testclient import TestClient

    import main

    client = TestClient(main.app)
    resp = client.get("/api/v1/behavioral-adaptation/overview")
    assert resp.status_code == 200
    body = resp.json()
    assert "engine" in body and "policy" in body
    assert "meta_decisions" in body["engine"]
    resp2 = client.get("/api/v1/behavioral-adaptation/levels")
    assert resp2.status_code == 200
    assert "scale" in resp2.json() and "levels" in resp2.json()
    assert resp2.json()["scale"]["4"] == "observable behavioral change"
    resp3 = client.get("/api/v1/behavioral-adaptation/meta-decisions")
    assert resp3.status_code == 200
    assert "decisions" in resp3.json()
