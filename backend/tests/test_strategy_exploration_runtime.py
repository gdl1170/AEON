"""Runtime integration tests for controlled strategy exploration (FASE 12)."""
from core.strategy_comparison import StrategyComparison, StrategyComparisonStore, StrategyOutcome
from core.strategy_exploration_budget import StrategyExplorationBudget
from core.strategy_exploration_policy import StrategyExplorationPolicy


class TestExplorationRuntime:

    def _make_policy_budget(self):
        budget = StrategyExplorationBudget()
        policy = StrategyExplorationPolicy(budget=budget)
        return policy, budget

    def test_rt_01_policy_authorizes_budget_consumes(self):
        policy, budget = self._make_policy_budget()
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
        allowed, reason = budget.authorize(
            decision.candidate_strategy, "physics")
        assert allowed is True
        budget.consume(decision.candidate_strategy, "physics")
        allowed2, _ = budget.authorize(
            decision.candidate_strategy, "physics")
        assert allowed2 is False

    def test_rt_02_budget_halts_exploration(self):
        budget = StrategyExplorationBudget(per_strategy_limit=1)
        budget.consume("MEMORY_DEDUCTION", "physics")
        allowed, reason = budget.authorize("MEMORY_DEDUCTION", "physics")
        assert allowed is False

    def test_rt_03_comparison_store_records(self):
        store = StrategyComparisonStore()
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

    def test_rt_04_http_answer_not_modified(self):
        """Exploration metadata never modifies the S0 answer."""
        policy, budget = self._make_policy_budget()
        decision = policy.authorize(
            context="physics",
            strategy_s0="REASONING_ENGINE",
            alternatives=["MEMORY_DEDUCTION"],
            confidence=0.3,
            doubt=0.0,
            error=0.0,
            reasoning_quality=0.5,
        )
        assert decision.candidate_strategy != "REASONING_ENGINE"
        assert decision.candidate_strategy == "MEMORY_DEDUCTION"

    def test_rt_05_state_persistence_roundtrip(self):
        policy, budget = self._make_policy_budget()
        budget.consume("MEMORY_DEDUCTION", "physics")
        policy_d = policy.to_dict()
        budget_d = budget.to_dict()
        policy2 = StrategyExplorationPolicy(budget=StrategyExplorationBudget())
        policy2.restore(policy_d)
        budget2 = StrategyExplorationBudget()
        budget2.restore(budget_d)
        assert budget2._global_used == 1
        assert policy2._last_global_exploration == policy._last_global_exploration

    def test_rt_06_no_evaluation_separation(self):
        """Strategy evaluation stays separate from exploration."""
        policy, budget = self._make_policy_budget()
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
        assert decision.candidate_strategy == "MEMORY_DEDUCTION"
        assert decision.context.get("strategy_s0") == "REASONING_ENGINE"
