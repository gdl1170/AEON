"""EVOLUTIONARY CONTINUITY — I-EVO invariant suite.

Separates REAL longitudinal evolution from single-event change. Built on the
same "Ultimate Raspberry" lineage used by the reuse/adaptation/behavioral
suites, entirely grounded in real stores (no mocks, no LLM).

Invariants covered:
- I-EVO-1  EXPERIENCE ≠ EVOLUTION: a single reuse outcome never yields LEVEL 5.
- I-EVO-2  LEVELS ARE EVIDENCE-GATED: LEVEL 4 requires uses ≥ 3, success_rate
           ≥ 0.60, and (contexts ≥ 2 OR sessions ≥ 2).
- I-EVO-3  EVOLUTION REQUIRES CONSOLIDATION: LEVEL 5 only from LEVEL 4.
- I-EVO-4  EVOLUTION REQUIRES REAL STRUCTURAL CHANGE: a persisted reasoning
           order reorder — retrieval overlay alone never evolves.
- I-EVO-5  EVOLUTION REQUIRES IDENTITY CONTINUITY: identity_delta ≤ threshold.
- I-EVO-6  SESSION SURVIVAL: reloading persisted history counts a NEW session;
           in-process re-observation is the SAME session.
- I-EVO-7  APPEND-ONLY LEDGER: events are never deleted or rewritten.
- I-EVO-8  PROVENANCE SURVIVES: every event carries source/experience/
           knowledge/reasoning-strategy provenance.
- I-EVO-9  NO FABRICATED EVOLUTION: "EVOLUTION NOT VERIFIED" is returned
           honestly when any gate is unmet.
- I-EVO-10 WHY NOT CONSOLIDATED: gate-by-gate numeric evidence, never a
           narrative.
- I-EVO-11 NEGATIVE LEARNING IS RECORDED: failures/contradictions lower the
           success rate and are visible in the evidence.
- I-EVO-12 COUNTERFACTUAL: the same concept with weak evidence stays at a low
           level — evolution is not achievable by declaration.
- I-EVO-13 METRICS ARE HONEST: unmeasurable metrics are None (NOT
           MEASURABLE), never a fabricated zero.
- LEVEL 0..5 scale correctness for a single concept.
- ULTIMATE RASPBERRY T0..T8: baseline → source → reuse → learning →
  consolidation → structural change → evolution, recorded honestly.
"""
import inspect
import os
import tempfile
from typing import Any, Dict

from core.behavioral_adaptation import (
    DEFAULT_STRATEGY_ORDER,
    BehavioralAdaptationEngine,
    ReasoningPolicyStore,
)
from core.cognitive_adaptation import CognitiveAdaptationStore
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.evolutionary_continuity import (
    EVOLUTION_LEVELS,
    MIN_CONSOLIDATION_USES,
    MIN_CONTEXTS_OR_SESSIONS,
    MIN_SUCCESS_RATE,
    EvolutionContinuityStore,
)
from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
from core.knowledge_reuse import (
    STAGE_USED_IN_RESPONSE,
    KnowledgeReuseStore,
)
from core.source_continuum import SourceContinuum
from tests.test_source_assimilation_ultimate_raspberry import UR_CORPUS

CONCEPT = "Ultimate Raspberry"


def _make_kae() -> KnowledgeAcquisitionEngine:
    return KnowledgeAcquisitionEngine(knowledge_graph=EnhancedKnowledgeGraph())


def _rig(tmp: str) -> Dict[str, Any]:
    """Real longitudinal rig: continuum + reuse + adaptation + behavioral +
    reasoning policy + evolutionary continuity."""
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


def _assimilate_ur(rig: Dict[str, Any], origin: str = "ur_continuity.pdf"):
    sc = rig["sc"]
    rec = sc.register_source("", origin=origin, source_type="file",
                             units=list(UR_CORPUS))
    sc.process_source(rec.source_id, max_units=len(UR_CORPUS))
    kg = sc.acquisition._kg
    node = next((n for n in getattr(kg, "nodes", {}).values()
                 if getattr(n, "label", "") == CONCEPT), None)
    assert node is not None
    return node, rec


def _reuse_and_adapt(rig: Dict[str, Any], node: Any, rec: Any, query_id: str,
                     before: float, after: float) -> Dict[str, Any]:
    """Mirror the real pipeline: record_usage → adaptation absorbs the outcome
    → behavioral decides → continuity observes."""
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
    ld = rig["adaptation"].apply_reuse_outcome(dict(ev))
    assert ld is not None
    return ld


def _train_policy(policy: ReasoningPolicyStore, context: str = CONCEPT,
                  cycles: int = 3) -> None:
    """Real repeated outcomes: MEMORY_DEDUCTION succeeds, REASONING_ENGINE
    fails — the measurable preference that CAN reorder the router."""
    for i in range(cycles):
        policy.record_outcome(context, "MEMORY_DEDUCTION", sign="success",
                              quality=0.9, event_id=f"e_{i}",
                              source_id="src_raspberry")
        policy.record_outcome(context, "REASONING_ENGINE", sign="failure",
                              quality=0.2, event_id=f"f_{i}",
                              source_id="src_raspberry")


# ── I-EVO-1: experience ≠ evolution ────────────────────────────────────
def test_i_evo_1_experience_is_not_evolution():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    c = rig["continuity"]

    c.observe(CONCEPT, meta={"trigger": "knowledge_reuse"})
    lv = c.evolution_level(CONCEPT)
    assert lv["level"] < 5, "a single observation must never evolve"
    assert lv["level"] == 0, "no reuse yet → LEVEL 0 (NO_CHANGE)"

    # one real reuse outcome → LEVEL 1 (EXPERIENCE) at minimum; a measured
    # outcome may also create a retrieval overlay → LEVEL 2 (ADAPTATION). The
    # hard invariant: a single event NEVER reaches LEARNING/EVOLUTION.
    _reuse_and_adapt(rig, node, rec, "q1", before=0.3, after=0.8)
    c.observe(CONCEPT, meta={"trigger": "knowledge_reuse"})
    lv = c.evolution_level(CONCEPT)
    assert 1 <= lv["level"] <= 2, f"expected EXPERIENCE/ADAPTATION, got {lv['label']}"
    assert lv["level"] < 5, "a single event must never evolve"
    # honest refusal on the evolution claim
    r = c.record_evolution(CONCEPT)
    assert r["recorded"] is False
    assert r["verdict"] == "EVOLUTION NOT VERIFIED"


# ── I-EVO-2: LEVEL 4 gates (uses, success rate, spread) ────────────────
def test_i_evo_2_level4_gates_require_longitudinal_evidence():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    c = rig["continuity"]

    # 2 measured uses → LEVEL 3 (LEARNING) but NOT consolidated (uses < 3)
    _reuse_and_adapt(rig, node, rec, "q1", before=0.3, after=0.8)
    _reuse_and_adapt(rig, node, rec, "q2", before=0.4, after=0.9)
    c.observe(CONCEPT, meta={"trigger": "knowledge_reuse"})
    lv = c.evolution_level(CONCEPT)
    assert lv["level"] == 3, f"expected LEARNING, got {lv['label']}"
    wn = c.why_not_consolidated(CONCEPT)
    assert wn["consolidated"] is False
    assert wn["gate_evidence"]["uses"]["have"] == 2
    assert wn["gate_evidence"]["uses"]["need"] == MIN_CONSOLIDATION_USES

    # 3 measured uses in 3 distinct contexts → LEVEL 4 (CONSOLIDATED_LEARNING)
    _reuse_and_adapt(rig, node, rec, "q3", before=0.5, after=0.95)
    c.observe(CONCEPT, meta={"trigger": "knowledge_reuse"})
    lv = c.evolution_level(CONCEPT)
    assert lv["level"] == 4, f"expected CONSOLIDATED_LEARNING, got {lv['label']}"
    gates = lv["gates"]["consolidated"]
    assert gates["ok"] is True
    assert lv["gates"]["consolidated"]["success_rate"]["have"] >= MIN_SUCCESS_RATE
    assert lv["gates"]["consolidated"]["contexts_seen"]["have"] >= MIN_CONTEXTS_OR_SESSIONS
    # but no structural change → EVOLUTION NOT VERIFIED (I-EVO-3/4)
    r = c.record_evolution(CONCEPT)
    assert r["recorded"] is False
    assert r["verdict"] == "EVOLUTION NOT VERIFIED"


# ── I-EVO-3/4/5: evolution requires consolidation + structural + identity ──
def test_i_evo_3_4_5_evolution_gates():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    c = rig["continuity"]

    # reach LEVEL 4 with real outcomes across contexts
    for i, (b, a) in enumerate([(0.3, 0.8), (0.4, 0.9), (0.5, 0.95)]):
        _reuse_and_adapt(rig, node, rec, f"q{i}", before=b, after=a)
        c.observe(CONCEPT, meta={"trigger": "knowledge_reuse"})
    assert c.evolution_level(CONCEPT)["level"] == 4

    # a real persisted structural change (policy reorder) can push to LEVEL 5
    _train_policy(rig["policy"], context=CONCEPT)
    assert rig["policy"].preferred_order(CONCEPT)[0] == "MEMORY_DEDUCTION"
    c.observe(CONCEPT, meta={"trigger": "knowledge_reuse"})
    lv = c.evolution_level(CONCEPT)
    assert lv["level"] == 5, f"expected EVOLUTION, got {lv['label']} {lv['why_not']}"
    gates = lv["gates"]["evolved"]
    assert gates["consolidated"] is True
    assert gates["structural_change"] is True
    assert gates["identity_ok"] is True
    r = c.record_evolution(CONCEPT)
    assert r["recorded"] is True
    assert r["verdict"] == "EVOLUTION VERIFIED"


# ── I-EVO-6: session survival / restart counting ───────────────────────
def test_i_evo_6_session_survival_across_reload():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    c = rig["continuity"]

    _reuse_and_adapt(rig, node, rec, "q1", before=0.3, after=0.8)
    c.observe(CONCEPT, meta={"trigger": "knowledge_reuse"})
    assert c.sessions_seen.get(CONCEPT, 0) == 1

    # same process lifetime → same session
    c.observe(CONCEPT, meta={"trigger": "knowledge_reuse"})
    assert c.sessions_seen.get(CONCEPT, 0) == 1

    # NEW instance over the SAME persisted data dir → NEW session
    c2 = EvolutionContinuityStore(event_bus=None, data_dir=tmp)
    c2.set_reuse_store(rig["reuse"])
    c2.set_adaptation_store(rig["adaptation"])
    c2.set_behavioral_engine(rig["eng"])
    c2.set_reasoning_policy(rig["policy"])
    assert c2.reloaded_from_disk is True
    c2.observe(CONCEPT, meta={"trigger": "knowledge_reuse"})
    assert c2.sessions_seen.get(CONCEPT, 0) == 2


# ── I-EVO-7/8: append-only ledger + provenance ─────────────────────────
def test_i_evo_7_8_append_only_provenance_preserved():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    c = rig["continuity"]

    _reuse_and_adapt(rig, node, rec, "q1", before=0.3, after=0.8)
    c.observe(CONCEPT, meta={
        "trigger": "knowledge_reuse", "mode": "used_in_response",
        "ch": 0.4, "event_id": "evt_x", "source_id": "src_x"})
    entries = c.events(CONCEPT)
    assert len(entries) >= 1
    prov = [e for e in entries if e.get("source_id") == "src_x"]
    assert prov, "a provenance-carrying evolution event must exist"
    first = prov[0]
    assert first["event_type"].startswith("evolution.")
    assert first["event_id"]
    assert first["timestamp"]

    # nothing deleted: a second observation appends, never rewrites
    _reuse_and_adapt(rig, node, rec, "q2", before=0.4, after=0.9)
    c.observe(CONCEPT, meta={"trigger": "knowledge_reuse"})
    entries2 = c.events(CONCEPT)
    assert len(entries2) > len(entries)
    assert all(e["event_id"] for e in entries2)


# ── I-EVO-9: no fabricated evolution ───────────────────────────────────
def test_i_evo_9_evolution_not_verified_is_honest():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    c = rig["continuity"]

    _reuse_and_adapt(rig, node, rec, "q1", before=0.3, after=0.8)
    c.observe(CONCEPT, meta={"trigger": "knowledge_reuse"})
    r = c.record_evolution(CONCEPT)
    assert r["verdict"] == "EVOLUTION NOT VERIFIED"
    assert r["why_not"], "why_not must explain the refusal honestly"
    # why_not_changed is structured, not a narrative
    wn = c.why_not_changed(CONCEPT)
    assert wn["changed"] is False
    assert isinstance(wn["reasons"], list)
    assert wn["reasons"]


# ── I-EVO-10: why not consolidated is numeric, gate by gate ────────────
def test_i_evo_10_why_not_consolidated_gate_evidence():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    c = rig["continuity"]

    _reuse_and_adapt(rig, node, rec, "q1", before=0.3, after=0.8)
    c.observe(CONCEPT, meta={"trigger": "knowledge_reuse"})
    wn = c.why_not_consolidated(CONCEPT)
    assert wn["consolidated"] is False
    g = wn["gate_evidence"]
    assert set(g) == {"uses", "success_rate", "contexts_seen", "sessions_seen", "ok"}
    assert g["uses"]["have"] == 1
    assert g["uses"]["need"] == MIN_CONSOLIDATION_USES
    assert wn["required"]["uses"] == MIN_CONSOLIDATION_USES


# ── I-EVO-11: negative learning is recorded ────────────────────────────
def test_i_evo_11_negative_learning_recorded():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    c = rig["continuity"]

    # mixed outcomes: successes and failures → success_rate < 1
    _reuse_and_adapt(rig, node, rec, "q_ok1", before=0.3, after=0.8)
    _reuse_and_adapt(rig, node, rec, "q_ok2", before=0.4, after=0.9)
    _reuse_and_adapt(rig, node, rec, "q_bad", before=0.8, after=0.2)
    c.observe(CONCEPT, meta={"trigger": "knowledge_reuse"})
    ev = c.evidence(CONCEPT)
    # evidence exposes successes and failures honestly
    assert ev["evolution"]["ledger"]
    lv = c.evolution_level(CONCEPT)
    assert lv["evidence"]["failures"] >= 1
    assert lv["evidence"]["success_rate"] < 1.0


# ── I-EVO-12: counterfactual — weak evidence never evolves ─────────────
def test_i_evo_12_counterfactual_weak_evidence_never_evolves():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    c = rig["continuity"]

    # only 1 use across the whole session → cannot reach LEARNING (needs
    # uses ≥ 2 + measured); may legitimately sit at EXPERIENCE/ADAPTATION.
    _reuse_and_adapt(rig, node, rec, "q_solo", before=0.3, after=0.8)
    c.observe(CONCEPT, meta={"trigger": "knowledge_reuse"})
    assert c.evolution_level(CONCEPT)["level"] < 3, "single use must stay below LEARNING"
    r = c.record_evolution(CONCEPT)
    assert r["recorded"] is False
    assert r["verdict"] == "EVOLUTION NOT VERIFIED"
    # a declaration with no evidence is refused
    r2 = c.record_consolidation(CONCEPT)
    assert r2["recorded"] is False


# ── I-EVO-13: metrics are honest (None = NOT MEASURABLE) ───────────────
def test_i_evo_13_metrics_honest_none_when_not_measurable():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    c = rig["continuity"]
    m = c.metrics()
    # no evidence → ER/LP/BG/IC are None (NOT MEASURABLE), SC is 0
    assert m["ER"] is None
    assert m["LP"] is None
    assert m["BG"] is None
    assert m["IC"] is None
    assert m["SC"] == 0
    assert m["note"]

    # with real consolidation the ER/LP/BG/IC become measurable
    node, rec = _assimilate_ur(rig)
    for i, (b, a) in enumerate([(0.3, 0.8), (0.4, 0.9), (0.5, 0.95)]):
        _reuse_and_adapt(rig, node, rec, f"q{i}", before=b, after=a)
        c.observe(CONCEPT, meta={"trigger": "knowledge_reuse"})
    assert c.evolution_level(CONCEPT)["level"] >= 3
    m2 = c.metrics()
    assert m2["ER"] is not None
    assert m2["LP"] is not None
    assert m2["SC"] >= 0
    assert m2["IC"] is not None


# ── LEVEL scale correctness for a single concept ───────────────────────
def test_level_scale_correctness():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    c = rig["continuity"]

    assert EVOLUTION_LEVELS[0] == "NO_CHANGE"
    assert EVOLUTION_LEVELS[5] == "EVOLUTION"
    assert c.evolution_level(CONCEPT)["level"] == 0

    _reuse_and_adapt(rig, node, rec, "q1", before=0.3, after=0.8)
    c.observe(CONCEPT, meta={"trigger": "knowledge_reuse"})
    assert 1 <= c.evolution_level(CONCEPT)["level"] <= 2  # EXPERIENCE/ADAPTATION

    _reuse_and_adapt(rig, node, rec, "q2", before=0.4, after=0.9)
    c.observe(CONCEPT, meta={"trigger": "knowledge_reuse"})
    assert c.evolution_level(CONCEPT)["level"] == 3

    _reuse_and_adapt(rig, node, rec, "q3", before=0.5, after=0.95)
    c.observe(CONCEPT, meta={"trigger": "knowledge_reuse"})
    assert c.evolution_level(CONCEPT)["level"] == 4

    # structural change + identity continuity → LEVEL 5
    _train_policy(rig["policy"], context=CONCEPT)
    c.observe(CONCEPT, meta={"trigger": "knowledge_reuse"})
    assert c.evolution_level(CONCEPT)["level"] == 5
    assert c.levels()[5] == [CONCEPT]


# ── cross-context generalization (equivalent problem, new context) ─────
def test_cross_context_generalization_measured_or_honestly_default():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    c = rig["continuity"]

    for i, (b, a) in enumerate([(0.3, 0.8), (0.4, 0.9), (0.5, 0.95)]):
        _reuse_and_adapt(rig, node, rec, f"q{i}", before=b, after=a)
        c.observe(CONCEPT, meta={"trigger": "knowledge_reuse"})

    # train only the original context; an equivalent NEW context must be
    # handled through the measured 'general' aggregate or honestly stay
    # at the default order.
    _train_policy(rig["policy"], context=CONCEPT)
    new_context = "raspberry_continuum_contest"
    order = rig["policy"].preferred_order(new_context)
    if order != list(DEFAULT_STRATEGY_ORDER):
        assert order[0] == "MEMORY_DEDUCTION"
    else:
        assert order == list(DEFAULT_STRATEGY_ORDER)
    # the general aggregate really exists
    assert rig["policy"].context_evidence("general")


# ── persistence round-trip: ledger + structural survive reload ─────────
def test_persistence_round_trip():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    c = rig["continuity"]

    for i, (b, a) in enumerate([(0.3, 0.8), (0.4, 0.9), (0.5, 0.95)]):
        _reuse_and_adapt(rig, node, rec, f"q{i}", before=b, after=a)
        c.observe(CONCEPT, meta={"trigger": "knowledge_reuse"})
    _train_policy(rig["policy"], context=CONCEPT)
    c.observe(CONCEPT, meta={"trigger": "knowledge_reuse"})
    assert c.evolution_level(CONCEPT)["level"] == 5
    n_events = len(c.events(CONCEPT))

    # fresh instance over the SAME data dir preserves everything
    c2 = EvolutionContinuityStore(event_bus=None, data_dir=tmp)
    c2.set_reuse_store(rig["reuse"])
    c2.set_adaptation_store(rig["adaptation"])
    c2.set_behavioral_engine(rig["eng"])
    c2.set_reasoning_policy(rig["policy"])
    assert c2.reloaded_from_disk is True
    assert len(c2.events(CONCEPT)) == n_events
    lv2 = c2.evolution_level(CONCEPT)
    assert lv2["level"] == 5
    assert lv2["structural_change"] is True
    assert lv2["structural_persisted"] is True
    # restart survival is measurable: a second session is observed
    c2.observe(CONCEPT, meta={"trigger": "knowledge_reuse"})
    assert c2.sessions_seen.get(CONCEPT, 0) >= 2


# ── identity continuity is never overwritten ───────────────────────────
def test_identity_continuity_read_only():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    from models.cognitive_state import CognitiveState

    cs = CognitiveState()
    rig["adaptation"].set_cognitive_state(cs)
    rig["eng"].set_cognitive_state(cs)
    c = rig["continuity"]
    c.set_cognitive_state(cs)

    identity_before = (cs.to_dict() or {}).get("identity") or {}
    _reuse_and_adapt(rig, node, rec, "q1", before=0.3, after=0.8)
    c.observe(CONCEPT, meta={"trigger": "knowledge_reuse"})
    identity_after = (cs.to_dict() or {}).get("identity") or {}
    assert identity_after == identity_before, "continuity must never mutate identity"
    imp = c.identity_impact(CONCEPT)
    assert imp["identity_continuity"] in (True, False)
    assert imp["model"].startswith("I(t+1)")


# ── no LLM / no KG write in the continuity module ──────────────────────
def test_no_llm_no_kg_write_in_continuity_module():
    src = inspect.getsource(__import__(
        "core.evolutionary_continuity", fromlist=["x"]))
    for token in ("openai", "langchain", "transformers", "sentence_transformers"):
        assert token not in src
    assert "KnowledgeAcquisitionEngine" not in src
    assert "authorized_write" not in src


# ── why_changed is structured, not a narrative ─────────────────────────
def test_why_changed_structured():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    c = rig["continuity"]

    _reuse_and_adapt(rig, node, rec, "q1", before=0.3, after=0.8)
    c.observe(CONCEPT, meta={"trigger": "knowledge_reuse"})
    wc = c.why_changed(CONCEPT)
    assert set(["BEFORE", "TRIGGER", "EVIDENCE", "DECISION", "AFTER",
                "PERSISTENCE"]).issubset(wc.keys())
    assert wc["EVIDENCE"]["uses"] >= 1
    assert wc["TRIGGER"]["type"]
    assert wc["DECISION"]["decision"]


# ── ULTIMATE RASPBERRY EXPERIMENT: T0..T8 ──────────────────────────────
def test_ultimate_raspberry_evolution_experiment_t0_t8():
    """Control → longitudinal evidence → consolidation → evolution, honest.

    T0 baseline: no experience → LEVEL 0.
    T1 source assimilated (KG node exists).
    T2 reuse + outcome → learning (LEVEL 3 with measured pairs).
    T3 consolidation threshold reached (LEVEL 4).
    T4 structural change recorded (persisted policy reorder).
    T5 identity continuity verified.
    T6 restart/reload: persistence keeps LEVEL 5 + structural persisted.
    T7 second session observed after reload (sessions ≥ 2).
    T8 honest verdict — never fabricated.
    """
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    c = rig["continuity"]

    # T0 — no experience → NO_CHANGE
    assert c.evolution_level(CONCEPT)["level"] == 0

    # T1 — knowledge stored (LEVEL 0)
    assert c._evidence(CONCEPT)["uses"] == 0

    # T2 — reuse → outcome → learning (measured positive pairs)
    _reuse_and_adapt(rig, node, rec, "t2_q1", before=0.3, after=0.85)
    _reuse_and_adapt(rig, node, rec, "t2_q2", before=0.4, after=0.9)
    c.observe(CONCEPT, meta={"trigger": "knowledge_reuse"})
    lv2 = c.evolution_level(CONCEPT)
    assert lv2["level"] == 3, f"expected LEARNING, got {lv2['label']}"

    # T3 — consolidation threshold reached (third context + success rate)
    _reuse_and_adapt(rig, node, rec, "t3_q3", before=0.5, after=0.95)
    c.observe(CONCEPT, meta={"trigger": "knowledge_reuse"})
    assert c.evolution_level(CONCEPT)["level"] == 4

    # T4 — real structural change: the applied reasoning order differs
    _train_policy(rig["policy"], context=CONCEPT)
    assert rig["policy"].preferred_order(CONCEPT)[0] == "MEMORY_DEDUCTION"
    c.observe(CONCEPT, meta={"trigger": "knowledge_reuse"})
    lv4 = c.evolution_level(CONCEPT)
    assert lv4["level"] == 5
    assert lv4["structural_change"] is True
    assert lv4["structural_persisted"] is True

    # T5 — identity continuity verified (identity_ok gate)
    assert lv4["identity_ok"] is True
    assert lv4["gates"]["evolved"]["identity_ok"] is True

    # T6 — restart/reload keeps everything
    c2 = EvolutionContinuityStore(event_bus=None, data_dir=tmp)
    c2.set_reuse_store(rig["reuse"])
    c2.set_adaptation_store(rig["adaptation"])
    c2.set_behavioral_engine(rig["eng"])
    c2.set_reasoning_policy(rig["policy"])
    assert c2.reloaded_from_disk is True
    lv6 = c2.evolution_level(CONCEPT)
    assert lv6["level"] == 5
    assert lv6["structural_persisted"] is True

    # T7 — a second session is observed after the reload
    c2.observe(CONCEPT, meta={"trigger": "knowledge_reuse"})
    assert c2.sessions_seen.get(CONCEPT, 0) >= 2

    # T8 — honest verdict
    r = c2.record_evolution(CONCEPT)
    assert r["verdict"] == "EVOLUTION VERIFIED"


# ── E2E: protected files baseline intact ───────────────────────────────
def test_protected_files_baseline_intact_continuity():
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


# ── E2E: continuity endpoints over the live stack ──────────────────────
def test_e2e_continuity_endpoints_live():
    from fastapi.testclient import TestClient

    import main

    client = TestClient(main.app)
    for path in (
        "/api/v1/evolution/continuity/state",
        "/api/v1/evolution/continuity/levels",
        "/api/v1/evolution/continuity/metrics",
        "/api/v1/evolution/continuity/events",
        f"/api/v1/evolution/continuity/evidence/{CONCEPT}",
    ):
        resp = client.get(path)
        assert resp.status_code == 200, f"{path} → {resp.status_code}"
    resp = client.get(f"/api/v1/evolution/continuity/why-not-consolidated/{CONCEPT}")
    assert resp.status_code == 200
    body = resp.json()
    assert "consolidated" in body
    resp = client.get(f"/api/v1/evolution/continuity/timeline?concept={CONCEPT}")
    assert resp.status_code == 200
    assert "events" in resp.json()
