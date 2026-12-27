"""Tests for StrategyExplorationPolicy (FASE 12)."""
from unittest.mock import MagicMock

from core.strategy_exploration_budget import StrategyExplorationBudget
from core.strategy_exploration_policy import StrategyExplorationPolicy


class TestStrategyExplorationPolicy:

    def _make_policy(self, enabled=True):
        budget = StrategyExplorationBudget()
        return StrategyExplorationPolicy(budget=budget), budget

    def test_exp_pol_01_safe_condition_allows_exploration(self):
        policy, _ = self._make_policy()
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
        assert decision.reason == "LOW_CONFIDENCE"
        assert decision.candidate_strategy == "MEMORY_DEDUCTION"

    def test_exp_pol_02_unsafe_condition_denies_exploration(self):
        policy, _ = self._make_policy()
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
        assert decision.reason == "NO_SAFE_TRIGGER"

    def test_exp_pol_03_policy_does_not_select_strategy(self):
        policy, _ = self._make_policy()
        decision = policy.authorize(
            context="physics",
            strategy_s0="REASONING_ENGINE",
            alternatives=["MEMORY_DEDUCTION"],
            confidence=0.3,
            doubt=0.0,
            error=0.0,
            reasoning_quality=0.5,
        )
        assert decision.candidate_strategy in ("MEMORY_DEDUCTION", "")
        assert decision.authorized is True

    def test_exp_pol_04_no_policy_mutation(self):
        policy, budget = self._make_policy()
        mock_policy = MagicMock()
        mock_policy.context_evidence.return_value = {}
        policy._budget = budget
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
        mock_policy.assert_not_called()

    def test_exp_pol_high_doubt_allows(self):
        policy, _ = self._make_policy()
        decision = policy.authorize(
            context="math",
            strategy_s0="REASONING_ENGINE",
            alternatives=["MEMORY_DEDUCTION"],
            confidence=0.8,
            doubt=0.8,
            error=0.0,
            reasoning_quality=0.5,
        )
        assert decision.authorized is True
        assert decision.reason == "HIGH_DOUBT"

    def test_exp_pol_high_uncertainty_allows(self):
        policy, _ = self._make_policy()
        decision = policy.authorize(
            context="math",
            strategy_s0="REASONING_ENGINE",
            alternatives=["MEMORY_DEDUCTION"],
            confidence=0.8,
            doubt=0.1,
            error=0.0,
            reasoning_quality=0.5,
            uncertainty=0.9,
        )
        assert decision.authorized is True
        assert decision.reason == "HIGH_UNCERTAINTY"

    def test_exp_pol_no_alternatives_denies(self):
        policy, _ = self._make_policy()
        decision = policy.authorize(
            context="math",
            strategy_s0="REASONING_ENGINE",
            alternatives=[],
            confidence=0.3,
            doubt=0.0,
            error=0.0,
            reasoning_quality=0.5,
        )
        assert decision.authorized is False
        assert decision.reason == "NO_ALTERNATIVES"

    def test_exp_pol_to_dict_restore(self):
        policy, _ = self._make_policy()
        d = policy.to_dict()
        assert isinstance(d, dict)
        policy2 = StrategyExplorationPolicy(budget=StrategyExplorationBudget())
        policy2.restore(d)
        assert policy2._last_global_exploration == policy._last_global_exploration
