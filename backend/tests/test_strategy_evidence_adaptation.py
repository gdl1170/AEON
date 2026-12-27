"""FASE 41 evolution tests.

Verifies the evidence-backed comparison path and the restart-safe
comparison_seen deduplication fix:

- EV-01 .. EV-04: shared adapter emits M1 (real confidence), M2 (RE now emits
  evidence/gaps), M3 (same-scale entity/relation certainty) from real outputs;
- EV-05 .. EV-08: deterministic outcome evidence assessment produces an
  evidence-backed verdict that explains WHY (not length-based);
- EV-09 .. EV-10: comparison record carries the evidence assessment;
- EV-11 .. EV-13: comparison_seen survives restart (no duplicate policy
  evidence after reload) — fixes the previously-lost dedup state;
- EV-15 .. EV-17: the bridge learns policy evidence under the PLAN DOMAIN
  context (not the per-query id), and repeated evidence-backed wins for the
  alternative actually REORDER plan["chosen"] — real strategic adaptation.
"""
from __future__ import annotations

import pytest

from core.behavioral_adaptation import (
    MEMORY_DEDUCTION,
    REASONING_ENGINE,
    ReasoningPolicyStore,
)
from core.outcome_evidence_evaluator import assess, compare
from core.reasoning_engine import Inference, ReasoningTrace
from core.reasoning_module import ReasoningModule
from core.reasoning_module import _meaningful_tokens as _mt
from core.strategy_comparison import (
    StrategyComparison,
    StrategyComparisonStore,
    StrategyOutcome,
)
from core.strategy_evidence_adapter import adapt as _adapt


def _md_outcome(tmp_path):
    """Real ReasoningModule deduce() producing evidence_units on memory items."""
    mod = ReasoningModule(memory=None)
    mod.memory = _MemStoreForTest()
    return mod.deduce(["norvegia"], "Qual è la capitale della Norvegia?")


class _MemItem:
    def __init__(self, content, confidence=0.8):
        self.content = content
        self.confidence = confidence


class _MemStoreForTest:
    def retrieve(self, emb, top_k=3):
        return [
            _MemItem("La capitale della Norvegia è Oslo e Oslo è una capitale europea.", 0.85),
            _MemItem("Oslo è una città europea.", 0.7),
        ]


def _re_trace():
    """Real-ish ReasoningTrace with an inference referencing the concept."""
    inf = Inference(
        id="inf1", conclusion="norvegia -> capitale -> oslo",
        reasoning_type="deductive",
        premises=["norvegia (luogo)", "relation: capitale", "oslo (luogo)"],
        confidence=0.82, justification_level="likely", source_ids=["n1", "n2"],
    )
    return ReasoningTrace(
        id="t1", query="Qual è la capitale della Norvegia?", inferences=[inf],
        final_conclusion=inf.conclusion, overall_confidence=0.82,
        inference_available=True, status="completed",
    )


def _weak_re_trace():
    """Weak ReasoningTrace: no concept-grounded conclusion, low confidence."""
    inf = Inference(
        id="inf_weak", conclusion="non ho dati sufficienti per rispondere",
        reasoning_type="deductive",
        premises=["norvegia (luogo)"],
        confidence=0.25, justification_level="unknown", source_ids=[],
    )
    return ReasoningTrace(
        id="t_weak", query="Qual è stata la capitale della Norvegia?", inferences=[inf],
        final_conclusion=inf.conclusion, overall_confidence=0.25,
        inference_available=False, status="completed",
    )


# ── EV-01..03 M1 / M2 / M3 adapter on real producer outputs ──────────────

def test_ev01_re_trace_confidence_is_real_not_constant():
    ad = _adapt(_re_trace(), "Qual è la capitale della Norvegia?", concepts=["norvegia"])
    assert ad["strategy_confidence"] == pytest.approx(0.82)
    assert ad["strategy_confidence"] != 0.7  # was the old hardcoded constant


def test_ev02_re_emits_supporting_evidence_and_units():
    ad = _adapt(_re_trace(), "Qual è la capitale della Norvegia?", concepts=["norvegia"])
    assert ad["supporting_evidence"]  # RE now has evidence (was MD-only)
    assert ad["evidence_units"]
    assert ad["evidence_units"][0]["confidence"] == pytest.approx(0.82)


def test_ev03_shared_certainty_same_scale_both_strategies(tmp_path):
    md = _adapt(_md_outcome(tmp_path), "Qual è la capitale della Norvegia?", concepts=["norvegia", "oslo"])
    re = _adapt(_re_trace(), "Qual è la capitale della Norvegia?", concepts=["norvegia", "oslo"])
    # both expose the same semantic quantity keys on the same [0,1] scale
    for k in ("entity_match_certainty", "relation_match_certainty"):
        assert k in md and k in re
        assert 0.0 <= md[k] <= 1.0
        assert 0.0 <= re[k] <= 1.0


# ── EV-04 deterministic shared tokenizer drives the certainty ────────────

def test_ev04_relation_marker_detected():
    assert _mt("norvegia -> capitale -> oslo")  # not necessary, sanity only
    re = _adapt(_re_trace(), "Qual è la capitale della Norvegia?", concepts=["norvegia"])
    assert re["relation_match_certainty"] == pytest.approx(0.82)


# ── EV-05..08 evidence assessment ────────────────────────────────────────

def _outcome(strategy, confidence, support_n=0, gaps_n=0, relation_cert=0.0,
             entity_cert=0.0, quality=0.5, supporting_evidence=None, knowledge_gaps=None):
    return StrategyOutcome(
        event_id=f"evt_{strategy}",
        strategy=strategy,
        reasoning_path=[],
        outcome="x",
        confidence_before=confidence, confidence_after=confidence,
        error_before=0.0, error_after=0.0, doubt_before=0.0, doubt_after=0.0,
        quality=quality,
        supporting_evidence=supporting_evidence
        if supporting_evidence is not None else (["e1"] * support_n or None),
        knowledge_gaps=knowledge_gaps if knowledge_gaps is not None
        else (["g1"] * gaps_n or None),
        strategy_confidence=confidence,
        entity_match_certainty=entity_cert,
        relation_match_certainty=relation_cert,
        evidence_units=[{"text": "x", "confidence": confidence}] if confidence else None,
    )


def test_ev05_relational_evidence_assessed_relational():
    o = _outcome("REASONING_ENGINE", confidence=0.8, relation_cert=0.8, entity_cert=0.8,
                 supporting_evidence=["From KG: x -> y"])
    a = assess(o)
    assert a["assessment"] == "relationally_supported"
    assert a["score"] > 0.5


def test_ev06_unsupported_when_no_evidence_and_gaps():
    o = _outcome("MEMORY_DEDUCTION", confidence=0.0, gaps_n=2, support_n=0)
    a = assess(o)
    assert a["assessment"] == "unsupported"
    assert a["score"] <= 0.5


def test_ev07_evidence_backed_winner_explained():
    strong = _outcome("REASONING_ENGINE", confidence=0.85, support_n=2, relation_cert=0.85)
    weak = _outcome("MEMORY_DEDUCTION", confidence=0.3, gaps_n=2, support_n=0)
    res = compare(strong, weak)
    assert res["winner"] == "primary"
    assert res["evidence_backed_winner"] == "primary"
    assert res["primary_assessment"]["score"] > res["alternative_assessment"]["score"]


def test_ev08_no_outcome_inconclusive():
    none1 = None
    none2 = None
    res = compare(none1, none2)
    assert res["winner"] == "inconclusive"


# ── EV-09..10 comparison record carries evidence assessment ─────────────

def test_ev09_comparison_embeds_evidence_assessment():
    p = _outcome(REASONING_ENGINE, confidence=0.85, support_n=2, relation_cert=0.85)
    a = _outcome(MEMORY_DEDUCTION, confidence=0.3, gaps_n=2, support_n=0)
    comp = StrategyComparison(query_id="q_x", primary=p, alternative=a)
    d = comp.to_dict()
    assert "evidence_assessment" in d
    assert d["evidence_assessment"]["winner"] in ("primary", "alternative", "inconclusive")
    # authoritative verdict is still present and unchanged in shape
    assert d["verdict"] in ("S0_better", "S1_better", "inconclusive")


# ── EV-11..13 comparison_seen survives reload (restart-safe dedup) ───────

def test_ev11_comparison_seen_restored_from_file(tmp_path):
    store = ReasoningPolicyStore(data_dir=str(tmp_path))
    store.record_comparison_outcome(
        comparison_id="cmp_1", context="q_x",
        primary_strategy=REASONING_ENGINE, primary_quality=0.9,
        alternative_strategy=MEMORY_DEDUCTION, alternative_quality=0.1,
        verdict="S0_better")
    store.save()
    # simulate restart: fresh instance loading the same file
    store2 = ReasoningPolicyStore(data_dir=str(tmp_path))
    assert "cmp_1" in store2._comparison_seen


def test_ev12_reload_does_not_double_count(tmp_path):
    store = ReasoningPolicyStore(data_dir=str(tmp_path))
    store.record_comparison_outcome(
        comparison_id="cmp_2", context="q_x",
        primary_strategy=REASONING_ENGINE, primary_quality=0.9,
        alternative_strategy=MEMORY_DEDUCTION, alternative_quality=0.1,
        verdict="S0_better")
    store.save()
    store2 = ReasoningPolicyStore(data_dir=str(tmp_path))
    again = store2.record_comparison_outcome(
        comparison_id="cmp_2", context="q_x",
        primary_strategy=REASONING_ENGINE, primary_quality=0.9,
        alternative_strategy=MEMORY_DEDUCTION, alternative_quality=0.1,
        verdict="S0_better")
    assert again["recorded"] is False
    assert again["reason"] == "duplicate"
    # REASONING_ENGINE success counted exactly once, not twice
    ev = store2.context_evidence("q_x")
    assert ev[REASONING_ENGINE]["successes"] == 1


def test_ev13_to_dict_restore_roundtrip(tmp_path):
    store = ReasoningPolicyStore(data_dir=str(tmp_path))
    store.record_comparison_outcome(
        comparison_id="cmp_3", context="q_x",
        primary_strategy=REASONING_ENGINE, primary_quality=0.8,
        alternative_strategy=MEMORY_DEDUCTION, alternative_quality=0.2,
        verdict="S1_better")
    data = store.to_dict()
    store2 = ReasoningPolicyStore(data_dir=str(tmp_path))
    store2.restore(data)
    assert "cmp_3" in store2._comparison_seen
    assert store2.context_evidence("q_x").get(MEMORY_DEDUCTION, {}).get("successes") == 1


# ── EV-14..16 real router path: S0/S1 → structured → deterministic → record ──

def _build_router(tmp_path, s1_output, budget=None):
    from core.cognitive_router import CognitiveRouter
    from core.strategy_exploration_budget import StrategyExplorationBudget
    from core.strategy_exploration_policy import StrategyExplorationPolicy

    router = CognitiveRouter()
    router._strategy_exploration_policy = StrategyExplorationPolicy()
    router._strategy_exploration_budget = budget or StrategyExplorationBudget()
    pol_store = ReasoningPolicyStore(data_dir=str(tmp_path / "policy"))
    comp_store = StrategyComparisonStore(data_dir=str(tmp_path / "cmp"))
    comp_store.set_policy_store(pol_store)
    router._strategy_comparison_store = comp_store
    router._reasoning_policy = pol_store
    router._run_alternative_strategy = lambda *a, **k: s1_output
    return router, comp_store, pol_store


def _explore(router, query_id, reasoning_output, confidence=0.3):
    return router._maybe_explore_alternative(
        query="Qual è la capitale della Norvegia?",
        query_id=query_id,
        reasoning_output=reasoning_output,
        plan={"chosen": ["REASONING_ENGINE", "MEMORY_DEDUCTION"], "domain": "general"},
        confidence=confidence, doubt=0.2, concepts=["norvegia", "oslo"],
        mem_items=[], kg_result={},
    )


def test_ev14_real_router_comparison_carries_evidence_assessment(tmp_path):
    """EV-14: real `_maybe_explore_alternative` persists a comparison whose
    record contains the deterministic evidence assessment on real producer data."""
    router, comp_store, _ = _build_router(tmp_path, _md_outcome(tmp_path))
    result = _explore(router, "q_ev14", _re_trace())
    assert result.get("executed") is True
    comps = comp_store.get_for_query("q_ev14")
    assert len(comps) == 1
    c = comps[0]
    # M1: real producer confidence (NOT the old constant 0.7 / S0's 0.3)
    assert c["primary"]["strategy_confidence"] == pytest.approx(0.82)
    # M2: RE now emits supporting evidence (was MD-only)
    assert c["primary"]["supporting_evidence"]
    # M3: shared-scale certainty present on both
    for side in ("primary", "alternative"):
        assert 0.0 <= c[side]["entity_match_certainty"] <= 1.0
        assert 0.0 <= c[side]["relation_match_certainty"] <= 1.0
    # deterministic assessment carried + explains why
    ea = c["evidence_assessment"]
    assert ea["winner"] in ("primary", "alternative", "inconclusive")
    assert "primary_assessment" in ea and "alternative_assessment" in ea
    assert "score" in ea["primary_assessment"] and "score" in ea["alternative_assessment"]


def test_ev15_real_router_decisive_bridges_to_policy_evidence(tmp_path):
    """EV-15: a decisive evidence-backed comparison records real policy evidence
    under the PLAN DOMAIN context (not the per-query id) — the same key the
    router's preferred_order() reads."""
    router, comp_store, pol_store = _build_router(tmp_path, _md_outcome(tmp_path))
    _explore(router, "q_ev15", _re_trace(), confidence=0.3)
    # evidence landed under plan["domain"] == "general", not under "q_ev15"
    ev = pol_store.context_evidence("general")
    assert ev
    for s in (REASONING_ENGINE, MEMORY_DEDUCTION):
        assert s in ev
        assert ev[s]["uses"] == 1
    # one side success, the other failure (decisive, not both neutral)
    assert (ev[REASONING_ENGINE]["successes"] + ev[MEMORY_DEDUCTION]["successes"]) == 1


def test_ev16_comparison_seen_prevents_duplicate_policy_evidence_after_reload(tmp_path):
    """EV-16: restart-safe — the policy _comparison_seen is rebuilt from the
    persisted file, so re-recording the SAME comparison_id is idempotent."""
    s1 = _md_outcome(tmp_path)
    router, comp_store, pol_store = _build_router(tmp_path, s1)
    _explore(router, "q_ev16", _re_trace())
    # decisive comparison → one success recorded, idempotent at policy level
    assert pol_store.context_evidence("general")[REASONING_ENGINE]["uses"] >= 1

    # simulate restart: fresh policy store reading the same persisted file
    pol_store2 = ReasoningPolicyStore(data_dir=str(tmp_path / "policy"))

    # record the SAME comparison_id before AND after reload → never double-counts
    first = pol_store2.record_comparison_outcome(
        comparison_id="cmp_ev16", context="general",
        primary_strategy=REASONING_ENGINE, primary_quality=0.9,
        alternative_strategy=MEMORY_DEDUCTION, alternative_quality=0.1,
        verdict="S0_better")
    pol_store2.save()
    pol_store3 = ReasoningPolicyStore(data_dir=str(tmp_path / "policy"))
    second = pol_store3.record_comparison_outcome(
        comparison_id="cmp_ev16", context="general",
        primary_strategy=REASONING_ENGINE, primary_quality=0.9,
        alternative_strategy=MEMORY_DEDUCTION, alternative_quality=0.1,
        verdict="S0_better")
    assert first["recorded"] is True
    assert second["recorded"] is False
    assert second["reason"] == "duplicate"
    # the router-run comparison now also lives under the plan domain ("general"),
    # but the "cmp_ev16" idempotency holds: exactly ONE primary+alternative pair
    # of policy events carry source_id "cmp_ev16" (not two).
    cmp_events = [e for e in pol_store3._events if e.get("source_id") == "cmp_ev16"]
    assert len(cmp_events) == 2


def test_ev17_evidence_backed_wins_reorder_plan_chosen(tmp_path):
    """EV-17: repeated evidence-backed wins for the alternative (MEMORY_DEDUCTION)
    translate into REAL strategy reordering under the plan domain — the final
    link of the adaptation chain (comparison → policy evidence → preference →
    reorder). The comparison record also carries the semantic context."""
    from core.strategy_exploration_budget import StrategyExplorationBudget

    # simulated session: cooldowns elapsed between two separate queries
    budget = StrategyExplorationBudget(cooldown_per_strategy=0.0, cooldown_global=0.0)
    md = _md_outcome(tmp_path)
    router, comp_store, pol_store = _build_router(tmp_path, md, budget=budget)
    for i in range(2):
        res = _explore(router, f"q_ev17_{i}", _weak_re_trace(), confidence=0.3)
        assert res.get("executed") is True
        assert res.get("verdict") == "S1_better"

    # comparison record preserves semantic context (plan domain)
    c = comp_store.get_for_query("q_ev17_0")
    assert c[0]["context"] == "general"

    # policy evidence accumulated under the plan domain (MD won both)
    ev = pol_store.context_evidence("general")
    assert ev[MEMORY_DEDUCTION]["successes"] == 2
    assert ev[REASONING_ENGINE]["failures"] == 2
    assert ev[MEMORY_DEDUCTION]["preference"] > ev[REASONING_ENGINE]["preference"]

    # and preferred_order (which the router uses to build the plan) reorders
    order = pol_store.preferred_order("general")
    assert order.index(MEMORY_DEDUCTION) < order.index(REASONING_ENGINE), (
        "MEMORY_DEDUCTION must rank above REASONING_ENGINE after 2 MD wins"
    )
