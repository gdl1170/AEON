"""FASE 30.5 — S1 real confidence provenance tests (SC-01..SC-10).

Validates the WRONG_MAPPING/MISSING_PROPAGATION fix in cognitive_router.py:
S1's confidence_after is now taken from the S1 output's own real runtime
confidence (ReasoningTrace.overall_confidence / ReasoningOutput.confidence)
instead of being overwritten with S0's confidence.

Real-time provenance of those fields (producers emitting non-synthetic values)
was demonstrated in FASE 30.2 against the real runtime
(experiment_s1_confidence_provenance_producers.py/.json).
"""
import sys

import pytest

sys.path.insert(0, "backend")

from core.behavioral_adaptation import ReasoningPolicyStore
from core.reasoning_engine import Inference, ReasoningTrace
from core.strategy_comparison import (
    StrategyComparison,
    StrategyComparisonStore,
    StrategyOutcome,
)
from core.strategy_exploration_budget import StrategyExplorationBudget
from core.strategy_exploration_policy import StrategyExplorationPolicy
from models.state import ReasoningOutput


def _make_inference(confidence=0.7, conclusion="L'inferenza collega correttamente i fatti noti."):
    return Inference(
        id="inf1",
        conclusion=conclusion,
        reasoning_type="deductive",
        premises=["premise"],
        confidence=confidence,
        justification_level="strong",
        source_ids=["src"],
    )


def _real_s1_trace(overall_confidence=0.65):
    """A real ReasoningTrace carrying a real per-inference confidence mean."""
    infs = [_make_inference(0.6), _make_inference(0.7)]
    return ReasoningTrace(
        id="tr1",
        query="Perché la Norvegia è una nazione nordica?",
        inferences=infs,
        final_conclusion="La Norvegia è una nazione nordica perché si trova in Scandinavia.",
        overall_confidence=overall_confidence,
        inference_available=True,
        status="completed",
    )


def _real_s1_output(confidence=0.8):
    """A real ReasoningOutput carrying the deduction confidence
    (in production: min(0.9, 0.5 + 0.1 * matched_premises))."""
    return ReasoningOutput(
        reasoning_type="deduction",
        premises=["premise"],
        conclusion="La Norvegia è una nazione nordica: memoria geografica condivisa.",
        confidence=confidence,
        supporting_evidence=["From memory: ..."],
        knowledge_gaps=[],
    )


def _make_router(tmp_path, s1_output):
    """A real router wired with real exploration components and a stubbed
    S1 runner returning the given real S1 output (producer-side was proven
    real in FASE 30.2; here we validate the MAPPING inside
    _maybe_explore_alternative)."""
    from core.cognitive_router import CognitiveRouter
    router = CognitiveRouter()
    router._strategy_exploration_policy = StrategyExplorationPolicy()
    router._strategy_exploration_budget = StrategyExplorationBudget()
    pol_store = ReasoningPolicyStore(str(tmp_path))
    comp_store = StrategyComparisonStore(str(tmp_path))
    comp_store.set_policy_store(pol_store)
    router._strategy_comparison_store = comp_store
    router._reasoning_policy = pol_store
    router._run_alternative_strategy = lambda *a, **k: s1_output
    return router, comp_store, pol_store


class TestConfidenceExtractor:

    def test_sc01_trace_uses_overall_confidence(self):
        """SC-01: ReasoningTrace → _strategy_output_confidence returns overall_confidence."""
        from core.cognitive_router import CognitiveRouter
        router = CognitiveRouter()
        assert router._strategy_output_confidence(_real_s1_trace(0.65)) == 0.65
        assert router._strategy_output_confidence(_real_s1_trace(0.94)) == 0.94

    def test_sc02_deduction_uses_own_confidence(self):
        """SC-02: ReasoningOutput → _strategy_output_confidence returns .confidence."""
        from core.cognitive_router import CognitiveRouter
        router = CognitiveRouter()
        assert router._strategy_output_confidence(_real_s1_output(0.8)) == 0.8

    def test_sc06_missing_confidence_is_explicit_no_fabrication(self):
        """SC-06: no confidence signal → 0.0 (documented), never 0.5, never crash."""
        from core.cognitive_router import CognitiveRouter
        router = CognitiveRouter()
        assert router._strategy_output_confidence(None) == 0.0
        assert router._strategy_output_confidence("plain string") == 0.0
        assert router._strategy_output_confidence(object()) == 0.0


def _explore(router, query_id="q_sc03", confidence=0.3):
    # low confidence authorizes exploration (LOW_CONFIDENCE)
    reasoning_output = ReasoningOutput(
        reasoning_type="deduction",
        premises=["p"], conclusion="Perché richiede spiegazione causale.",
        confidence=confidence, supporting_evidence=["m"], knowledge_gaps=[],
    )
    plan = {
        "chosen": ["REASONING_ENGINE", "MEMORY_DEDUCTION"],
        "domain": "general",
    }
    return router._maybe_explore_alternative(
        query="Perché la Norvegia è una nazione nordica?",
        query_id=query_id,
        reasoning_output=reasoning_output,
        plan=plan,
        confidence=confidence,
        doubt=0.2,
        concepts=[],
        mem_items=[],
        kg_result={},
    )


class TestPropagationThroughRouter:

    def test_sc03_s1_real_confidence_propagated(self, tmp_path):
        """SC-03: S1 confidence_after == S1's own real confidence (NOT S0's)."""
        router, comp_store, _ = _make_router(tmp_path, _real_s1_output(0.8))
        result = _explore(router)
        assert result.get("executed") is True
        comps = comp_store.get_for_query("q_sc03")
        # NOTE: two queries share the composite store in later tests; here
        # a brand-new tmp_path guarantees a single comparison.
        assert len(comps) == 1
        c = comps[0]
        assert c["alternative"]["strategy"] == "MEMORY_DEDUCTION"
        assert c["alternative"]["confidence_after"] == 0.8
        assert c["alternative"]["confidence_before"] == 0.8

    def test_sc04_s0_confidence_unchanged(self, tmp_path):
        """SC-04: S0 confidence_after still equals S0's confidence (primary)."""
        router, comp_store, _ = _make_router(tmp_path, _real_s1_output(0.8))
        _explore(router)
        comps = comp_store.get_for_query("q_sc03")
        assert len(comps) == 1
        c = comps[0]
        assert c["primary"]["strategy"] == "REASONING_ENGINE"
        assert c["primary"]["confidence_after"] == 0.3
        assert c["primary"]["confidence_before"] == 0.3

    def test_sc05_only_confidence_propagated(self, tmp_path):
        """SC-05: error/doubt/quality behavior unchanged by the fix."""
        router, comp_store, _ = _make_router(tmp_path, _real_s1_output(0.8))
        _explore(router)
        comps = comp_store.get_for_query("q_sc03")
        c = comps[0]
        # quality is now the REAL evidence-backed assessment (FASE 41 G-3,
        # core/outcome_evidence_evaluator), not the legacy verbosity
        # length-proxy. The SC-05 invariant is: quality stays finite,
        # evidence-positive, and the alternative keeps a higher quality.
        q_primary = c["primary"]["quality"]
        assert 0.0 < q_primary <= 1.0
        assert c["primary"]["error_after"] == pytest.approx(0.7)
        assert c["alternative"]["error_after"] == pytest.approx(0.7)
        assert c["primary"]["doubt_after"] == pytest.approx(0.2)
        assert c["alternative"]["doubt_after"] == pytest.approx(0.2)
        assert c["alternative"]["quality"] > c["primary"]["quality"]


class TestVerdictAndBridge:

    def test_sc07_real_v2_case_flips_to_decisive(self):
        """SC-07: real v2 shape (S0 conf=0.7 q=0.21, S1 real conf=0.8 q=0.46):
        previously inconclusive (score=-0.10, S1 conf wrongly 0.7) becomes
        S1_better with real confidence (score=-0.13 < -0.1)."""
        def make(s, event, conf, q):
            return StrategyOutcome(
                event_id=event, strategy=s,
                reasoning_path=[], outcome="x",
                confidence_before=conf, confidence_after=conf,
                error_before=0.3, error_after=0.3,
                doubt_before=0.1, doubt_after=0.1, quality=q,
            )

        s0 = make("REASONING_ENGINE", "e0", 0.7, 0.21)
        # BEFORE the fix: S1.confidence_after was mapped to S0's 0.7
        s1_before = make("MEMORY_DEDUCTION", "e1", 0.7, 0.46)
        comp_before = StrategyComparison(query_id="q", primary=s0, alternative=s1_before)
        assert abs(comp_before.deltas["confidence_delta"]) < 1e-9
        assert comp_before.verdict == "inconclusive"

        # AFTER the fix: S1.confidence_after is S1's real 0.8
        s1_after = make("MEMORY_DEDUCTION", "e1", 0.8, 0.46)
        comp_after = StrategyComparison(query_id="q", primary=s0, alternative=s1_after)
        assert comp_after.deltas["confidence_delta"] == pytest.approx(-0.10)
        assert comp_after.verdict == "S1_better"

        # real v2 numbers reproduced exactly
        score_after = (
            0.4 * comp_after.deltas["quality_delta"]
            + 0.3 * comp_after.deltas["confidence_delta"]
        )
        assert score_after == pytest.approx(-0.13, abs=1e-6)
        score_before = (
            0.4 * comp_before.deltas["quality_delta"]
            + 0.3 * comp_before.deltas["confidence_delta"]
        )
        assert score_before == pytest.approx(-0.10, abs=1e-6)
        assert (score_before >= -0.1) and (score_after < -0.1)

    def test_sc08_decisive_propagated_conf_generates_policy_evidence(self, tmp_path):
        """SC-08: with real S1 confidence, decisive verdict → policy evidence."""
        router, comp_store, pol_store = _make_router(
            tmp_path, _real_s1_trace(0.9))
        reasoning_output = ReasoningOutput(
            reasoning_type="deduction", premises=["p"],
            conclusion="Risposta breve.", confidence=0.3,
            supporting_evidence=["m"], knowledge_gaps=[],
        )
        router._maybe_explore_alternative(
            query="Perché la Norvegia è una nazione nordica?",
            query_id="q_sc08", reasoning_output=reasoning_output,
            plan={"chosen": ["REASONING_ENGINE", "MEMORY_DEDUCTION"],
                  "domain": "general"},
            confidence=0.3, doubt=0.2, concepts=[], mem_items=[], kg_result={},
        )
        comps = comp_store.get_for_query("q_sc08")
        assert len(comps) == 1
        c = comps[0]
        assert c["verdict"] == "S1_better"
        assert c["alternative"]["confidence_after"] == 0.9
        # decisive comparison bridges to policy evidence under the PLAN DOMAIN
        # context (the key preferred_order() reads), not the per-query id
        assert c["context"] == "general"
        st_s1 = pol_store._policies.get("general|MEMORY_DEDUCTION")
        assert st_s1 is not None and st_s1.get("uses", 0) > 0
        assert pol_store._policies.get("q_sc08|MEMORY_DEDUCTION") is None

    def test_sc09_persistence_roundtrip_keeps_real_confidence(self, tmp_path):
        """SC-09: stored comparison reload keeps S1's real confidence."""
        router, comp_store, _ = _make_router(tmp_path, _real_s1_output(0.8))
        _explore(router)
        reloaded = StrategyComparisonStore(str(tmp_path))
        comps = reloaded.get_for_query("q_sc03")
        assert len(comps) == 1
        assert comps[0]["alternative"]["confidence_after"] == 0.8

    def test_sc10_verdict_formula_untouched(self, tmp_path):
        """SC-10: verdict thresholds and formula unchanged by the fix."""
        # S1_better case from pre-existing suite still holds
        s0 = StrategyOutcome(
            event_id="e0", strategy="REASONING_ENGINE", reasoning_path=["s"],
            outcome="o", confidence_before=0.4, confidence_after=0.4,
            error_before=0.3, error_after=0.3, doubt_before=0.4, doubt_after=0.4,
            quality=0.3)
        s1 = StrategyOutcome(
            event_id="e1", strategy="MEMORY_DEDUCTION", reasoning_path=["s"],
            outcome="o", confidence_before=0.9, confidence_after=0.9,
            error_before=0.0, error_after=0.0, doubt_before=0.1, doubt_after=0.1,
            quality=0.8)
        comp = StrategyComparison(query_id="q", primary=s0, alternative=s1)
        assert comp.verdict == "S1_better"
        assert comp.deltas["confidence_delta"] == pytest.approx(-0.5)
        # S0_better case still holds
        s0a = StrategyOutcome(
            event_id="e0", strategy="REASONING_ENGINE", reasoning_path=["s"],
            outcome="o", confidence_before=0.9, confidence_after=0.9,
            error_before=0.0, error_after=0.0, doubt_before=0.1, doubt_after=0.1,
            quality=0.8)
        s1a = StrategyOutcome(
            event_id="e1", strategy="MEMORY_DEDUCTION", reasoning_path=["s"],
            outcome="o", confidence_before=0.4, confidence_after=0.4,
            error_before=0.3, error_after=0.3, doubt_before=0.4, doubt_after=0.4,
            quality=0.3)
        comp2 = StrategyComparison(query_id="q", primary=s0a, alternative=s1a)
        assert comp2.verdict == "S0_better"
