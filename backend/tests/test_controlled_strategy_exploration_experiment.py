"""Real runtime experiment for controlled strategy exploration (FASE 13).

Tests the full pipeline: budget -> policy -> execution -> comparison -> store.
No HTTP route changes. No existing behavior modified.
"""
from core.strategy_comparison import StrategyComparison, StrategyComparisonStore, StrategyOutcome
from core.strategy_exploration_budget import StrategyExplorationBudget
from core.strategy_exploration_policy import StrategyExplorationPolicy


class TestExplorationExperiment:

    def _make_full_stack(self):
        budget = StrategyExplorationBudget(per_strategy_limit=10)
        policy = StrategyExplorationPolicy(budget=budget)
        store = StrategyComparisonStore()
        return policy, budget, store

    def test_exp_01_full_pipeline_low_confidence(self):
        """Low confidence triggers exploration."""
        policy, budget, store = self._make_full_stack()
        decision = policy.authorize(
            context="physics",
            strategy_s0="REASONING_ENGINE",
            alternatives=["MEMORY_DEDUCTION"],
            confidence=0.3,
            doubt=0.0,
            error=0.0,
            reasoning_quality=0.5,
        )
        assert decision.authorized is True
        allowed, _ = budget.authorize(
            decision.candidate_strategy, "physics")
        assert allowed is True
        budget.consume(decision.candidate_strategy, "physics")
        s0 = StrategyOutcome(
            event_id="e0", strategy="REASONING_ENGINE",
            reasoning_path=["step1"], outcome="test",
            confidence_before=0.5, confidence_after=0.7,
            error_before=0.3, error_after=0.2,
            doubt_before=0.4, doubt_after=0.3, quality=0.6,
        )
        s1 = StrategyOutcome(
            event_id="e1", strategy="MEMORY_DEDUCTION",
            reasoning_path=["step2"], outcome="test2",
            confidence_before=0.5, confidence_after=0.8,
            error_before=0.3, error_after=0.1,
            doubt_before=0.4, doubt_after=0.2, quality=0.7,
        )
        comp = StrategyComparison(
            query_id="q1", primary=s0, alternative=s1)
        record = store.record(comp)
        assert record is not None
        assert record["primary"]["strategy"] == "REASONING_ENGINE"
        assert record["alternative"]["strategy"] == "MEMORY_DEDUCTION"

    def test_exp_02_budget_halts_pipeline(self):
        """Budget exhaustion halts exploration pipeline."""
        policy, budget, store = self._make_full_stack()
        budget.consume("MEMORY_DEDUCTION", "physics")
        allowed, _ = budget.authorize("MEMORY_DEDUCTION", "physics")
        assert allowed is False

    def test_exp_03_high_confidence_no_exploration(self):
        """High confidence does not trigger exploration."""
        policy, budget, store = self._make_full_stack()
        decision = policy.authorize(
            context="physics",
            strategy_s0="REASONING_ENGINE",
            alternatives=["MEMORY_DEDUCTION"],
            confidence=0.9,
            doubt=0.1,
            error=0.05,
            reasoning_quality=0.8,
            policy_evidence={
                "MEMORY_DEDUCTION": {"uses": 10, "last_outcome_at": 0.0},
                "REASONING_ENGINE": {"quality_sum": 8.0, "uses": 10},
            },
        )
        assert decision.authorized is False

    def test_exp_04_dedup_across_runs(self):
        """Store deduplicates comparisons across runs."""
        policy, budget, store = self._make_full_stack()
        s0 = StrategyOutcome(
            event_id="e0", strategy="REASONING_ENGINE",
            reasoning_path=["step1"], outcome="test",
            confidence_before=0.5, confidence_after=0.7,
            error_before=0.3, error_after=0.2,
            doubt_before=0.4, doubt_after=0.3, quality=0.6,
        )
        s1 = StrategyOutcome(
            event_id="e1", strategy="MEMORY_DEDUCTION",
            reasoning_path=["step2"], outcome="test2",
            confidence_before=0.5, confidence_after=0.8,
            error_before=0.3, error_after=0.1,
            doubt_before=0.4, doubt_after=0.2, quality=0.7,
        )
        comp = StrategyComparison(
            query_id="q1", primary=s0, alternative=s1)
        store.record(comp)
        store.record(comp)
        assert len(store.get_for_query("q1")) == 1

    def test_exp_05_state_survives_restart(self):
        """State persists across simulated restart."""
        policy, budget, store = self._make_full_stack()
        budget.consume("MEMORY_DEDUCTION", "physics")
        policy_d = policy.to_dict()
        budget_d = budget.to_dict()
        store_d = store.to_dict()
        policy2 = StrategyExplorationPolicy(budget=StrategyExplorationBudget())
        policy2.restore(policy_d)
        budget2 = StrategyExplorationBudget()
        budget2.restore(budget_d)
        store2 = StrategyComparisonStore()
        store2.restore(store_d)
        assert budget2._global_used == 1

    def test_exp_06_no_answer_pollution(self):
        """Exploration data never pollutes the S0 answer."""
        policy, budget, store = self._make_full_stack()
        decision = policy.authorize(
            context="physics",
            strategy_s0="REASONING_ENGINE",
            alternatives=["MEMORY_DEDUCTION"],
            confidence=0.3,
            doubt=0.0,
            error=0.0,
            reasoning_quality=0.5,
        )
        assert decision.candidate_strategy == "MEMORY_DEDUCTION"
        assert decision.context.get("strategy_s0") == "REASONING_ENGINE"
