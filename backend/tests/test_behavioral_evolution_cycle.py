"""BEHAVIORAL EVOLUTION CYCLE — end-to-end runtime verification (T1..T8).

Walks the FULL behavioral loop on the real runtime, in the required order:

    context → _reasoning_plan → strategy S0 → evidence assessment →
    StrategyComparison → verdict → comparison→policy bridge (recorded as
    REAL measured evidence) → ReasoningPolicyStore.preferred_order →
    NEXT execution order → observable behavior.changed.

The final criterion is NOT "the preference field differs": the RUNTIME
DECISION must change — the next ``_reasoning_plan`` must choose a different
first strategy AND ``_run_reasoning`` must really execute it.

Harness: the real singleton CognitiveRouter, ReasoningEngine and
ReasoningModule (no stubs), real KnowledgeItems over the UR corpus as the
memory premises, the real StrategyComparison→ReasoningPolicyStore bridge,
isolated persisted stores (tmp dir) restored in teardown so no later module
observes this experiment. No LLM, fully deterministic.

Requirements verified:
- T1  no experience → behavior byte-identical to the default (requirement 1);
- T2  single experience / non-decisive gap → no premature reorder
       (requirement 2);
- T3  sufficient consistent evidence (via the real bridge) changes
       preferred_order, and the evidence is score-based, NOT answer length —
       the shorter but evidence-backed strategy wins (requirement 3);
- T4  the NEXT ask really executes the new order — plan["chosen"] changes AND
       the executed first strategy changes; behavior.changed is emitted
       only from this real decision (requirements 5, 6 + FINAL CRITERION);
- T5  anti-oscillation: real evidence can only walk monotonically to a fixed
       point (never re-visits a past order), and if a revisit is ever
       suggested the barrier holds the last chosen state (requirement 7);
- T6  policy + comparison state survive a cold disk reload, bridge stays
       idempotent (requirement 8);
- T7  two similar strategies (identical evidence, different verbosity) →
       verdict inconclusive → NO incorrect learning, order stays default
       (requirement 3, negative control);
- T8  generalization vs context-specific: measured evidence lives under the
       context AND the 'general' aggregate; an untouched context observes the
       aggregate (real, measured), a truly blank store stays default
       (requirement 4).
"""
from __future__ import annotations

import os
import tempfile
import time
from typing import Any, Dict, List

import pytest
from fastapi.testclient import TestClient

import main
from api.routes._shared import _sm
from core.behavioral_adaptation import (
    DEFAULT_STRATEGY_ORDER,
    DOMAIN_COMPOSITION,
    MAX_REORDER_COOLDOWN,
    MEMORY_DEDUCTION,
    MIN_EVIDENCE_USES,
    REASONING_ENGINE,
    ReasoningPolicyStore,
    orders_convergent,
)
from core.evolutionary_memory import KnowledgeItem
from core.strategy_comparison import (
    StrategyComparison,
    StrategyComparisonStore,
    StrategyOutcome,
)
from tests.test_source_assimilation_ultimate_raspberry import UR_CORPUS

CONCEPT = "Ultimate Raspberry"
QUERY = "Perché Ultimate Raspberry usa Linux?"
# The key _plan_context_key() produces for the UR query (label lowercased) —
# the SAME key the policy bridge must learn under, otherwise the reorder never
# reaches the planner.
CONCEPT_KEY = "ultimate raspberry"

DEFAULT = list(DEFAULT_STRATEGY_ORDER)

_RELOCATED = [
    ("reasoning_policy", "reasoning_policy.json"),
    ("behavioral_adaptation", "behavioral_adaptation.json"),
    ("strategy_comparison_store", "strategy_comparisons.json"),
]


def _make_mem_items() -> List[KnowledgeItem]:
    """Real KnowledgeItems over the UR corpus with real embeddings — the
    memory premises that make MEMORY_DEDUCTION executable in _run_reasoning."""
    items = []
    for i, unit in enumerate(UR_CORPUS):
        items.append(
            KnowledgeItem(
                id=f"bec_item_{i}",
                content=unit,
                embedding=_sm.engine.embed_text(unit),
                confidence=0.9,
                creation_time=time.time(),
                last_access=time.time(),
                access_count=1,
                source="bec_cycle",
            )
        )
    return items


def _outcome(event_id: str, strategy: str, *, sc: float = 0.0,
             rel: float = 0.0, ent: float = 0.0, sup: List[str] | None = None,
             gaps: List[str] | None = None, conf: float = 0.5,
             text: str = "outcome") -> StrategyOutcome:
    """Deterministic StrategyOutcome from EXPLICIT evidence fields. The
    verdict/score machinery reads exactly these, never the text length."""
    return StrategyOutcome(
        event_id=event_id, strategy=strategy, reasoning_path=["step"],
        outcome=text,
        confidence_before=conf, confidence_after=conf,
        error_before=1.0 - conf, error_after=1.0 - conf,
        doubt_before=0.2, doubt_after=0.2, quality=0.5,
        supporting_evidence=list(sup) if sup else None,
        knowledge_gaps=list(gaps) if gaps else None,
        source_ids=["src_x"] if (sup or rel or ent) else None,
        structured_output={"text": text[:100],
                            "units": [f"u{i}" for i in range(len(sup or []))]},
        strategy_confidence=sc,
        entity_match_certainty=ent,
        relation_match_certainty=rel,
    )


def _execute(env: Dict[str, Any]):
    """The exact _run_reasoning seam the router uses for a real ask."""
    router = env["router"]
    mem_items = env["mem_items"]
    kg_result = {"nodes": [n.label for n in _sm.acquisition._kg.nodes.values()],
                 "edges": [], "relations": []}
    embedding = _sm.engine.embed_text(QUERY)
    out, path, exec_plan = router._run_reasoning(
        QUERY, embedding, [CONCEPT], mem_items, kg_result)
    return exec_plan, out, path


def _fresh(env: Dict[str, Any]) -> Dict[str, Any]:
    """Wipe the isolated stores to a pristine runtime state."""
    _sm.reasoning_policy.reset()
    _sm.behavioral_adaptation.reset()
    cs = _sm.strategy_comparison_store
    cs._comparisons = []
    cs._keys = set()
    cs.save()          # write an empty persisted file (cold-reload clean)
    cs._load()
    return env


def _seed_two_wins_md(env: Dict[str, Any], prefix: str = "cyc") -> None:
    """Two decisive, evidence-backed comparisons where MEMORY_DEDUCTION (the
    short, evidence-rich outcome) beats REASONING_ENGINE (the long, unsupported
    one). Exactly MIN_EVIDENCE_USES comparisons — the gate to reorder."""
    for i in range(MIN_EVIDENCE_USES):
        cid = f"{prefix}_learn_{i}"
        p = _outcome(f"{prefix}_p{i}", REASONING_ENGINE,
                     sc=0.5, sup=[], gaps=["no premises", "no relations"],
                     conf=0.5, text="LONG TEXT THAT SAYS NOTHING, " * 20)
        a = _outcome(f"{prefix}_a{i}", MEMORY_DEDUCTION,
                     sc=0.85, rel=0.6, ent=0.8, sup=["prem1", "prem2"],
                     conf=0.85, text="ok")
        comp = StrategyComparison(query_id=f"{prefix}_q{i}",
                                  primary=p, alternative=a,
                                  context=CONCEPT_KEY, query=QUERY)
        assert comp.verdict == "S1_better", comp.evidence_assessment
        assert comp.evidence_assessment["evidence_backed_winner"] == "alternative"
        added = _sm.strategy_comparison_store.add(comp)
        assert added is True, f"comparison {cid} must be accepted by the store"


@pytest.fixture(scope="module")
def cycle_env():
    """Isolated real-runtime environment for the FULL behavioral cycle. The
    three stores the cycle needs are redirected to a tmp dir and reset; the
    shared memory holds the UR corpus (so MEMORY_DEDUCTION is executable); the
    Knowledge Graph is isolated to the certified baseline. Every write is
    undone in teardown."""
    tmp = tempfile.mkdtemp(prefix="bec_cycle_")
    with TestClient(main.app) as _client:
        main._rate_hits.clear()
        tmp_abs = os.path.abspath(tmp)
        pre_node_ids = set(_sm.acquisition._kg.nodes.keys())
        pre_candidate_ids = set(_sm.candidate_store._candidates.keys())
        orig_store_paths: Dict[str, tuple] = {}
        for attr, file_name in _RELOCATED:
            store = getattr(_sm, attr, None)
            if store is None:
                continue
            if hasattr(store, "_data_dir") and hasattr(store, "_file"):
                orig_store_paths[attr] = (store._data_dir, store._file)
                store._data_dir = tmp_abs
                store._file = os.path.join(tmp_abs, file_name)
        cs = _sm.strategy_comparison_store
        cs._comparisons = []
        cs._keys = set()
        try:
            cs._load()
        except Exception:
            pass
        _sm.reasoning_policy.reset()
        _sm.behavioral_adaptation.reset()
        # re-wire the bridge + router to the (same, isolated) singleton stores
        if hasattr(cs, "set_policy_store"):
            cs.set_policy_store(_sm.reasoning_policy)
        if hasattr(_sm.cognitive_router, "set_strategy_comparison_store"):
            _sm.cognitive_router.set_strategy_comparison_store(cs)

        mem_before = {
            "ephemeral_items": list(_sm.memory.ephemeral.items),
            "ephemeral_hypotheses": list(_sm.memory.ephemeral.hypotheses),
            "consolidated_items": dict(_sm.memory.consolidated.items),
            "stable_knowledge": dict(_sm.memory.consolidated.stable_knowledge),
        }
        mem_items = _make_mem_items()
        for item in mem_items:
            _sm.memory.store_experience_raw(item)
        kg_snapshot = dict(_sm.acquisition._kg.nodes)
        kg_edges_snapshot = list(_sm.acquisition._kg.edges)
        leftover_ids = set(kg_snapshot) - set(pre_node_ids)
        if leftover_ids:
            for nid in sorted(leftover_ids):
                _sm.acquisition.remove_node(nid)

        env = {
            "tmp": tmp_abs,
            "pre_node_ids": pre_node_ids,
            "pre_candidate_ids": pre_candidate_ids,
            "kg_snapshot": kg_snapshot,
            "kg_edges_snapshot": kg_edges_snapshot,
            "orig_store_paths": orig_store_paths,
            "mem_before": mem_before,
            "mem_items": mem_items,
            "router": _sm.cognitive_router,
            "policy": _sm.reasoning_policy,
            "eng": _sm.behavioral_adaptation,
            "comp_store": _sm.strategy_comparison_store,
        }
        yield env

        # teardown: undo exactly what this module wrote to the singleton
        kg = _sm.acquisition._kg
        for node_id in set(kg.nodes.keys()) - pre_node_ids:
            _sm.acquisition.remove_node(node_id)
        restored = {cid: c for cid, c in _sm.candidate_store._candidates.items()
                    if cid in pre_candidate_ids}
        _sm.candidate_store._candidates.clear()
        _sm.candidate_store._candidates.update(restored)
        kg.nodes.clear()
        kg.nodes.update(kg_snapshot)
        kg.edges[:] = kg_edges_snapshot
        kg._node_index = {n.label.lower().strip(): nid
                          for nid, n in kg.nodes.items()}
        kg._type_index = {}
        for nid, n in kg.nodes.items():
            kg._type_index.setdefault(getattr(n, "node_type", "concept"),
                                      []).append(nid)
        kg._rebuild_edge_index()
        for attr, file_name in _RELOCATED:
            store = getattr(_sm, attr, None)
            if store is None:
                continue
            if hasattr(store, "_file"):
                orig_dir, orig_file = orig_store_paths.get(
                    attr, (getattr(store, "_data_dir", None), store._file))
                store._data_dir = orig_dir
                store._file = orig_file
                if hasattr(store, "_load"):
                    try:
                        store._load()
                    except Exception:
                        pass
        mem = _sm.memory
        mem.ephemeral.items[:] = mem_before["ephemeral_items"]
        mem.ephemeral.hypotheses[:] = mem_before["ephemeral_hypotheses"]
        mem.consolidated.items.clear()
        mem.consolidated.items.update(mem_before["consolidated_items"])
        mem.consolidated.stable_knowledge.clear()
        mem.consolidated.stable_knowledge.update(mem_before["stable_knowledge"])
        if hasattr(mem, "_invalidate_retrieve_cache"):
            mem._invalidate_retrieve_cache()


# ── T1: no experience → byte-identical default behavior ─────────────────
def test_t1_no_experience_is_byte_identical_to_default(cycle_env):
    _fresh(cycle_env)
    policy = cycle_env["policy"]
    eng = cycle_env["eng"]

    # policy level: no evidence anywhere → default order, no preference
    assert policy.preferred_order(CONCEPT_KEY) == DEFAULT
    assert policy.context_evidence(CONCEPT_KEY) == {}

    # router level: plan is the default AND execution runs REASONING_ENGINE
    # first (the default first output strategy).
    for _ in range(2):  # repeat ask: deterministic, still default
        plan, out, path = _execute(cycle_env)
        assert plan["changed"] is False
        assert plan["chosen"] == DEFAULT
        assert plan["default"] == DEFAULT
        assert plan["why"].startswith("no experience")
        assert path and any("reasoning_engine" in str(p) for p in path)

    # NO fabricated behavioral claim
    assert eng.behavior_changes(CONCEPT_KEY) == []
    # the decision ledger is honest: decisions happened, none changed behavior
    assert len(policy.decisions(CONCEPT_KEY)) >= 1
    assert policy.decisions(CONCEPT_KEY)[-1]["behavior_changed"] is False


# ── T2: single / non-decisive experience → no premature reorder ─────────
def test_t2_single_and_wash_out_evidence_never_reorder(cycle_env):
    _fresh(cycle_env)
    policy = cycle_env["policy"]

    # ONE comparison (1 use per strategy) — under MIN_EVIDENCE_USES
    _cid = "t2_single"
    p = _outcome("t2_p", REASONING_ENGINE, sc=0.5, sup=[],
                 gaps=["no premises"], conf=0.5, text="weak")
    a = _outcome("t2_a", MEMORY_DEDUCTION, sc=0.85, rel=0.6, ent=0.8,
                 sup=["prem"], conf=0.85, text="ok")
    comp = StrategyComparison(query_id="t2_q", primary=p, alternative=a,
                              context=CONCEPT_KEY)
    assert comp.verdict == "S1_better"
    assert cycle_env["comp_store"].add(comp) is True
    ev = policy.context_evidence(CONCEPT_KEY)
    assert ev[MEMORY_DEDUCTION]["uses"] == 1
    assert ev[REASONING_ENGINE]["uses"] == 1
    # preference EXISTS but is not actionable yet → order unchanged
    assert policy.strategy_preference(CONCEPT_KEY, MEMORY_DEDUCTION) >= 0.9
    assert policy.preferred_order(CONCEPT_KEY) == DEFAULT

    plan, out, path = _execute(cycle_env)
    assert plan["changed"] is False
    assert plan["chosen"] == DEFAULT
    assert path and any("reasoning_engine" in str(p) for p in path)

    # non-decisive gap: even MIN_EVIDENCE_USES uses cannot reorder when the
    # winning preference is not > 0.5 + MIN_EVIDENCE_DELTA
    policy.record_outcome("washout_ctx", MEMORY_DEDUCTION, sign="success",
                          quality=0.55, source_id="t2")
    policy.record_outcome("washout_ctx", MEMORY_DEDUCTION, sign="success",
                          quality=0.55, source_id="t2")
    policy.record_outcome("washout_ctx", REASONING_ENGINE, sign="failure",
                          quality=0.5, source_id="t2")
    policy.record_outcome("washout_ctx", REASONING_ENGINE, sign="failure",
                          quality=0.5, source_id="t2")
    assert policy.context_evidence("washout_ctx")[MEMORY_DEDUCTION]["uses"] == 2
    assert policy.preferred_order("washout_ctx") == DEFAULT


# ── T3: sufficient consistent evidence reorders (evidence, not verbosity) ─
def test_t3_sufficient_consistent_evidence_reorders_preferred_order(cycle_env):
    _fresh(cycle_env)
    policy = cycle_env["policy"]

    _seed_two_wins_md(cycle_env, prefix="t3b")
    ev = policy.context_evidence(CONCEPT_KEY)
    assert ev[MEMORY_DEDUCTION]["uses"] == MIN_EVIDENCE_USES
    assert ev[REASONING_ENGINE]["uses"] == MIN_EVIDENCE_USES

    order = policy.preferred_order(CONCEPT_KEY)
    # the learned order is the MEMORY_DEDUCTION-first flip
    assert order != DEFAULT
    assert order[0] == MEMORY_DEDUCTION
    assert order.index(MEMORY_DEDUCTION) < order.index(REASONING_ENGINE)

    # the preference records came from the EVIDENCE-BACKED scores (1.0 for the
    # supported winner, 0.0 for the unsupported loser), NOT from verbosity:
    # each comparison's winner had the SHORT answer. Verify the magnitude the
    # bridge actually stored:
    assert abs(ev[MEMORY_DEDUCTION]["quality_sum"] -
               MIN_EVIDENCE_USES * 1.0) < 1e-6
    assert ev[REASONING_ENGINE]["quality_sum"] < 1e-6


# ── T4: NEXT ask — the runtime decision changes (FINAL CRITERION) ───────
def test_t4_next_ask_runtime_decision_changes(cycle_env):
    _fresh(cycle_env)
    policy = cycle_env["policy"]
    eng = cycle_env["eng"]

    # ask before learning → default decision, REASONING_ENGINE executed
    plan_before, out_before, path_before = _execute(cycle_env)
    assert plan_before["chosen"][0] == REASONING_ENGINE
    assert any("reasoning_engine" in str(p) for p in path_before)
    executed_first_before = (
        REASONING_ENGINE if any("reasoning_engine" in str(p) for p in path_before)
        else MEMORY_DEDUCTION)
    assert executed_first_before == REASONING_ENGINE
    assert eng.behavior_changes(CONCEPT_KEY) == []

    # learn: two decisive evidence-backed comparisons
    _seed_two_wins_md(cycle_env, prefix="t4c")

    # NEXT ask → the real execution order changes
    plan_after, out_after, path_after = _execute(cycle_env)
    assert plan_after["changed"] is True
    assert plan_after["chosen"][0] == MEMORY_DEDUCTION
    assert plan_after["chosen"] != plan_before["chosen"]
    # the FIRST executable output strategy is now MEMORY_DEDUCTION → execution
    # actually runs MEMORY_DEDUCTION and NOT REASONING_ENGINE anymore
    assert any("reasoning_module_deduce" in str(p) for p in path_after)
    assert not any("reasoning_engine" in str(p) for p in path_after)
    assert out_after is not None

    # FINAL CRITERION: the RUNTIME DECISION changed (not just the field)
    assert plan_after["chosen"][0] != plan_before["chosen"][0]
    assert any("reasoning_module_deduce" in str(p) for p in path_after)
    assert path_after != path_before

    # the change is OBSERVABLE: next execution order differs between asks,
    # behavior.changed was emitted ONLY from this real decision difference
    assert eng.behavior_changes(CONCEPT_KEY), \
        "a real decision difference must emit behavior.changed"
    be = eng.behavior_changes(CONCEPT_KEY)[-1]
    assert be["strategy"] == MEMORY_DEDUCTION
    assert be["chosen_order"][0] == MEMORY_DEDUCTION
    assert be["concept"] == CONCEPT_KEY
    dec = policy.decisions(CONCEPT_KEY)[-1]
    assert dec["behavior_changed"] is True
    assert dec["chosen_order"][0] == MEMORY_DEDUCTION


# ── T5: anti-oscillation — no A→B→A under real evidence ─────────────────
def test_t5_anti_oscillation_prevents_a_b_a(cycle_env):
    _fresh(cycle_env)
    policy = cycle_env["policy"]
    ctx = "t5_ctx"

    # (a) DYNAMICS: only the EXECUTABLE OUTPUT strategies can reorder
    #     (SELECTED == ENGAGED). In the output universe the walk is monotone
    #     into the single reachable alternate order and holds there:
    #     DEFAULT → MD-first → DC-first. A newly-dominant executable strategy
    #     takes first place; the walk keeps moving forward, never oscillating
    #     back to an earlier order.
    for _ in range(MIN_EVIDENCE_USES):
        policy.record_outcome(ctx, MEMORY_DEDUCTION, sign="success", quality=0.9,
                              source_id="t5")
        policy.record_outcome(ctx, REASONING_ENGINE, sign="failure", quality=0.1,
                              source_id="t5")
    o1 = policy.preferred_order(ctx)
    assert o1 == ["MEMORY_DEDUCTION", "REASONING_ENGINE", "GRAPH_CONCEPT",
                  "DOMAIN_COMPOSITION", "INTENT_BUILDER", "ONTOLOGY_TRAVERSAL"]
    assert o1 != DEFAULT

    # stronger evidence for a NEW executable winner (DOMAIN_COMPOSITION) MUST
    # produce a new order: DC is a genuine EXECUTABLE OUTPUT strategy
    # (SELECTED == ENGAGED), so it takes first place. The walk moves FORWARD to
    # a new fixed point instead of oscillating back to o1.
    for _ in range(MIN_EVIDENCE_USES):
        policy.record_outcome(ctx, DOMAIN_COMPOSITION, sign="success",
                              quality=1.0, source_id="t5")
    o2 = policy.preferred_order(ctx)
    assert o2[0] == DOMAIN_COMPOSITION, o2
    assert o2 != o1, (
        f"stronger executable evidence must produce a new order: {o2} == {o1}")

    # contraction: [DEFAULT, o1, o2] is a strictly monotone, convergent walk
    assert orders_convergent([DEFAULT, o1, o2]) is True
    report = policy.convergence_report(ctx)
    assert report["status"] == "convergent"
    assert report["cooldown_hits"] == 0
    assert report["order_count"] == 2

    # identical evidence again → same fixed point, held, never re-recorded
    assert policy.preferred_order(ctx) == o2
    assert policy.convergence_report(ctx)["order_count"] == 2

    # (b) BARRIER: if a revisited state is ever suggested (restored/adversarial
    #     history), the anti-oscillation barrier refuses to extend the cycle
    #     and holds the last chosen order (A→B→A is cut at the re-visit).
    osc = "osc_ctx"
    for _ in range(MIN_EVIDENCE_USES):
        policy.record_outcome(osc, MEMORY_DEDUCTION, sign="success", quality=0.9,
                              source_id="t5")
        policy.record_outcome(osc, REASONING_ENGINE, sign="failure", quality=0.1,
                              source_id="t5")
    forward = policy.preferred_order(osc)     # records the MD-first order
    third = ["GRAPH_CONCEPT", "MEMORY_DEDUCTION", "REASONING_ENGINE",
             "DOMAIN_COMPOSITION", "INTENT_BUILDER", "ONTOLOGY_TRAVERSAL"]
    x = ["INTENT_BUILDER", "REASONING_ENGINE", "MEMORY_DEDUCTION",
         "GRAPH_CONCEPT", "DOMAIN_COMPOSITION", "ONTOLOGY_TRAVERSAL"]
    y = ["ONTOLOGY_TRAVERSAL", "REASONING_ENGINE", "MEMORY_DEDUCTION",
         "GRAPH_CONCEPT", "DOMAIN_COMPOSITION", "INTENT_BUILDER"]
    # history: forward → third → x → y (four distinct states); evidence points
    # BACK to `forward`, i.e. a re-visit → the barrier must refuse it.
    assert 4 >= MAX_REORDER_COOLDOWN + 1, "barrier precondition: enough fresh states"
    policy._order_history[osc] = [forward, third, x, y]
    held = policy.preferred_order(osc)
    assert held == y, "barrier must hold the last chosen state, not re-visit"
    brep = policy.convergence_report(osc)
    assert brep["cooldown_hits"] >= 1
    assert brep["status"] == "convergent"
    assert policy.contraction_hold(osc) > 0


# ── T6: policy + comparisons survive a cold disk reload ──────────────────
def test_t6_policy_and_comparisons_survive_persist_restore(cycle_env):
    _fresh(cycle_env)
    policy = cycle_env["policy"]

    _seed_two_wins_md(cycle_env, prefix="t6p")
    order_learned = policy.preferred_order(CONCEPT_KEY)
    assert order_learned[0] == MEMORY_DEDUCTION

    # the persisted policy file on disk holds the learned state
    policy_file = policy._file
    assert os.path.exists(policy_file)

    # COLD RELOAD: a fresh store over the same persisted file (a real restart)
    fresh_policy = ReasoningPolicyStore(data_dir=cycle_env["tmp"])
    assert fresh_policy.preferred_order(CONCEPT_KEY) == order_learned
    f_ev = fresh_policy.context_evidence(CONCEPT_KEY)
    assert f_ev[MEMORY_DEDUCTION]["uses"] == MIN_EVIDENCE_USES
    assert f_ev[REASONING_ENGINE]["uses"] == MIN_EVIDENCE_USES

    # bridge idempotency survives reload: the comparison ids are still seen,
    # so re-learning the same comparisons cannot double-count
    seen = fresh_policy._comparison_seen
    comps = _sm.strategy_comparison_store.get_all()
    assert len(comps) >= MIN_EVIDENCE_USES
    first_cid = comps[0]["comparison_id"]
    assert first_cid in seen

    # fresh comparison store over the same file reloads the comparisons with
    # the evidence-backed verdict intact
    fresh_cs = StrategyComparisonStore(
        data_dir=cycle_env["tmp"], file_name="strategy_comparisons.json")
    reloaded = fresh_cs.get_all()
    assert len(reloaded) >= MIN_EVIDENCE_USES
    assert all(c.get("schema_version") == 2 for c in reloaded)
    assert all(c.get("verdict") == "S1_better" for c in reloaded[:MIN_EVIDENCE_USES])
    # duplicate re-add on the singleton is refused (no double bridge)
    first = comps[0]
    dup = StrategyComparison(
        query_id=first["query_id"],
        primary=_outcome(first["primary"]["event_id"], REASONING_ENGINE,
                         sc=0.5, sup=[], gaps=["g"], conf=0.5, text="weak"),
        alternative=_outcome(first["alternative"]["event_id"], MEMORY_DEDUCTION,
                             sc=0.85, rel=0.6, ent=0.8, sup=["p"], conf=0.85,
                             text="ok"),
        context=CONCEPT_KEY)
    assert _sm.strategy_comparison_store.add(dup) is False
    # and the policy does not double-count
    assert policy.context_evidence(CONCEPT_KEY)[MEMORY_DEDUCTION]["uses"] == \
        MIN_EVIDENCE_USES


# ── T7: similar strategies → inconclusive, no incorrect learning ─────────
def test_t7_similar_strategies_inconclusive_loads_nothing(cycle_env):
    _fresh(cycle_env)
    policy = cycle_env["policy"]

    # IDENTICAL real evidence on both sides, WILDLY different verbosity (the
    # long answer must NOT win — comparison is evidence-based, never length).
    common = dict(sc=0.7, rel=0.5, ent=0.5, sup=["unit1", "unit2"],
                  conf=0.7)
    p = _outcome("t7_p", REASONING_ENGINE, text="A" * 400, **common)
    a = _outcome("t7_a", MEMORY_DEDUCTION, text="ok", **common)
    comp = StrategyComparison(query_id="t7_q", primary=p, alternative=a,
                              context=CONCEPT_KEY, query=QUERY)
    ea = comp.evidence_assessment
    assert ea["primary_assessment"]["score"] == ea["alternative_assessment"]["score"]
    assert comp.verdict == "inconclusive"
    assert comp.evidence_assessment["evidence_backed_winner"] == "inconclusive"

    added = cycle_env["comp_store"].add(comp)
    assert added is True
    # the bridge marks it seen but records NOTHING: no strategy gains uses
    assert comp.comparison_id in policy._comparison_seen
    assert policy.context_evidence(CONCEPT_KEY) == {}
    assert policy.preferred_order(CONCEPT_KEY) == DEFAULT

    # even after an identical second comparison the outcome is unchanged
    p2 = _outcome("t7_p2", REASONING_ENGINE, text="B" * 40, **common)
    a2 = _outcome("t7_a2", MEMORY_DEDUCTION, text="n", **common)
    comp2 = StrategyComparison(query_id="t7_q2", primary=p2, alternative=a2,
                               context=CONCEPT_KEY)
    assert comp2.verdict == "inconclusive"
    cycle_env["comp_store"].add(comp2)
    assert policy.context_evidence(CONCEPT_KEY) == {}
    assert policy.preferred_order(CONCEPT_KEY) == DEFAULT


# ── T8: context-specific vs measured generalization ─────────────────────
def test_t8_context_specific_vs_measured_generalization(cycle_env):
    _fresh(cycle_env)
    policy = cycle_env["policy"]

    # completely blank store → every context is default
    assert policy.preferred_order("somewhere_else") == DEFAULT

    # learn in ONE context (real repeated outcomes)
    for _ in range(MIN_EVIDENCE_USES):
        policy.record_outcome("concetto_x", MEMORY_DEDUCTION, sign="success",
                              quality=0.9, source_id="t8")
        policy.record_outcome("concetto_x", REASONING_ENGINE, sign="failure",
                              quality=0.1, source_id="t8")
    # context-specific evidence is measured under concetto_x ONLY
    assert policy.context_evidence("concetto_x")[MEMORY_DEDUCTION]["uses"] == 2
    assert policy.preferred_order("concetto_x")[0] == MEMORY_DEDUCTION

    # an untouched context reads the measured 'general' aggregate — real,
    # auditable generalization (source reported), not a fabricated override
    assert policy.context_evidence("nuovo_problema") == {}
    assert policy.preferred_order("nuovo_problema")[0] == MEMORY_DEDUCTION
    assert policy._last_generalization_source == "generalized"

    # the record never lands under the new context (no fragmentation)
    assert policy.context_evidence("nuovo_problema") == {}
    # the 'general' aggregate is itself provenance-tracked as generalized
    gen = policy.context_evidence("general")
    assert all(bool(st.get("generalized")) for st in gen.values())
