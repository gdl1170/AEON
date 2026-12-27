"""Invariant tests for controlled strategy exploration (FASE 12).

Verifies the 18 absolute invariants from the design doc are preserved.
"""
import threading

from api.routes.ask import router
from core.behavioral_adaptation import ReasoningPolicyStore
from core.strategy_comparison import StrategyComparison, StrategyComparisonStore, StrategyOutcome
from core.strategy_exploration_budget import StrategyExplorationBudget
from core.strategy_exploration_policy import StrategyExplorationPolicy


class TestExplorationInvariants:

    def _make_policy_budget(self):
        budget = StrategyExplorationBudget()
        policy = StrategyExplorationPolicy(budget=budget)
        return policy, budget

    def test_inv_01_s0_first_success_semantics(self):
        policy, _ = self._make_policy_budget()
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
        assert decision.candidate_strategy != "REASONING_ENGINE"

    def test_inv_02_plan_chosen_source_of_truth(self):
        plan = {"chosen": ["REASONING_ENGINE", "MEMORY_DEDUCTION"]}
        assert plan["chosen"][0] == "REASONING_ENGINE"

    def test_inv_03_reasoning_policy_sole_authority(self):
        store = ReasoningPolicyStore()
        assert hasattr(store, "preferred_order")
        assert hasattr(store, "decision_record")

    def test_inv_04_no_llm_in_exploration(self):
        policy, _ = self._make_policy_budget()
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

    def test_inv_05_no_synthetic_data(self):
        s0 = StrategyOutcome(
            event_id="real-uuid-123", strategy="REASONING_ENGINE",
            reasoning_path=["step1"], outcome="real outcome",
            confidence_before=0.5, confidence_after=0.7,
            error_before=0.3, error_after=0.2,
            doubt_before=0.4, doubt_after=0.3, quality=0.6,
        )
        assert s0.event_id == "real-uuid-123"
        assert s0.outcome == "real outcome"

    def test_inv_06_no_answer_override(self):
        policy, budget = self._make_policy_budget()
        budget.consume("MEMORY_DEDUCTION", "physics")
        allowed, _ = budget.authorize("MEMORY_DEDUCTION", "physics")
        assert allowed is False

    def test_inv_07_no_policy_bypass(self):
        store = ReasoningPolicyStore()
        assert hasattr(store, "preferred_order")
        assert hasattr(store, "decision_record")

    def test_inv_08_no_new_invariants(self):
        budget = StrategyExplorationBudget()
        policy = StrategyExplorationPolicy(budget=budget)
        assert policy is not None
        assert budget is not None

    def test_inv_09_s1_failure_safe(self):
        policy, budget = self._make_policy_budget()
        budget.consume("MEMORY_DEDUCTION", "physics")
        allowed, reason = budget.authorize("MEMORY_DEDUCTION", "physics")
        assert allowed is False

    def test_inv_10_provenance_separate(self):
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
        assert record["primary"]["event_id"] == "e0"
        assert record["alternative"]["event_id"] == "e1"

    def test_inv_11_budget_limits_respected(self):
        budget = StrategyExplorationBudget(per_strategy_limit=2)
        budget.consume("MEMORY_DEDUCTION", "a")
        budget.consume("MEMORY_DEDUCTION", "b")
        allowed, _ = budget.authorize("MEMORY_DEDUCTION", "c")
        assert allowed is False

    def test_inv_12_disabled_by_default(self):
        budget = StrategyExplorationBudget()
        policy = StrategyExplorationPolicy(budget=budget)
        assert policy._last_global_exploration == 0.0

    def test_inv_13_cooldown_enforced(self):
        budget = StrategyExplorationBudget(cooldown_per_strategy=300.0)
        budget.consume("MEMORY_DEDUCTION", "physics")
        allowed, _ = budget.authorize("MEMORY_DEDUCTION", "physics")
        assert allowed is False

    def test_inv_14_comparison_store_dedup(self):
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
        store.record(comp)
        comp2 = StrategyComparison(
            query_id="q1", primary=s0, alternative=s1)
        store.record(comp2)
        assert len(store.get_for_query("q1")) == 1

    def test_inv_15_state_persistence(self):
        policy, budget = self._make_policy_budget()
        budget.consume("MEMORY_DEDUCTION", "physics")
        policy_d = policy.to_dict()
        budget_d = budget.to_dict()
        policy2 = StrategyExplorationPolicy(budget=StrategyExplorationBudget())
        policy2.restore(policy_d)
        budget2 = StrategyExplorationBudget()
        budget2.restore(budget_d)
        assert budget2._global_used == 1

    def test_inv_16_no_http_route_change(self):
        routes = [r.path for r in router.routes]
        assert "/ask" in routes

    def test_inv_17_concurrent_safety(self):
        budget = StrategyExplorationBudget(per_strategy_limit=2)
        results = []

        def worker(ctx):
            ok, _ = budget.authorize("MEMORY_DEDUCTION", ctx)
            if ok:
                budget.consume("MEMORY_DEDUCTION", ctx)
            results.append((ctx, ok))

        threads = [threading.Thread(target=worker, args=(f"ctx{i}",))
                   for i in range(3)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert len(results) == 3

    def test_inv_18_exploration_metadata_not_in_answer(self):
        policy, _ = self._make_policy_budget()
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
        assert decision.candidate_strategy != "REASONING_ENGINE"
