"""FASE 29.2 — Lever A tests: cooldown 300s → 60s.

A1. cooldown = 60s
A2. exploration consumed blocks immediate second exploration
A3. after cooldown, new exploration can be authorized
A4. global budget unchanged
A5. per-request max unchanged (0/1)
A6. no bypass of authorization policy
"""
import sys
import time

sys.path.insert(0, "backend")
from core.strategy_exploration_budget import StrategyExplorationBudget


class TestLeverACooldown:
    """Lever A: cooldown_global 300s → 60s."""

    def test_a1_cooldown_is_60s(self):
        """A1: default cooldown_global == 60.0."""
        budget = StrategyExplorationBudget()
        assert budget._cooldown_global == 60.0

    def test_a2_exploration_consumed_blocks_immediate_second(self):
        """A2: after authorize+consume, immediate second authorize returns False."""
        budget = StrategyExplorationBudget(
            cooldown_global=60.0,
            per_strategy_limit=3,
            per_context_limit=5,
            global_limit=20,
        )
        ok1, reason1 = budget.authorize("REASONING_ENGINE", "ctx_a")
        assert ok1 is True, f"First authorize should succeed: {reason1}"
        budget.consume("REASONING_ENGINE", "ctx_a")

        ok2, reason2 = budget.authorize("REASONING_ENGINE", "ctx_a")
        assert ok2 is False, f"Second immediate authorize should fail: {reason2}"
        assert "COOLDOWN" in reason2 or "cooldown" in reason2.lower()

    def test_a3_after_cooldown_new_exploration_authorized(self):
        """A3: after cooldown elapses, authorize succeeds again."""
        budget = StrategyExplorationBudget(
            cooldown_global=0.05,  # 50ms for fast test
            cooldown_per_strategy=0.01,
            per_strategy_limit=3,
            per_context_limit=5,
            global_limit=20,
        )
        ok1, _ = budget.authorize("REASONING_ENGINE", "ctx_b")
        assert ok1 is True
        budget.consume("REASONING_ENGINE", "ctx_b")

        ok2, _ = budget.authorize("REASONING_ENGINE", "ctx_b")
        assert ok2 is False  # still in cooldown

        time.sleep(0.06)  # wait past cooldown

        ok3, reason3 = budget.authorize("REASONING_ENGINE", "ctx_b")
        assert ok3 is True, f"After cooldown should succeed: {reason3}"

    def test_a4_global_budget_unchanged(self):
        """A4: global_limit == 20 (unchanged from baseline)."""
        budget = StrategyExplorationBudget()
        assert budget._global_limit == 20

    def test_a5_per_request_max_unchanged(self):
        """A5: per-request hard limit is still 1 (enforced by caller, not budget)."""
        budget = StrategyExplorationBudget()
        # Budget doesn't track per-request directly; it's enforced at the router level.
        # Verify the budget itself has no per_request field (it's a caller constraint).
        assert not hasattr(budget, "_per_request_limit")
        # The authorize method can be called multiple times per request;
        # the caller (router) limits to 1 per request.

    def test_a6_no_bypass_authorization_policy(self):
        """A6: exhausted budget blocks exploration regardless of strategy."""
        budget = StrategyExplorationBudget(
            global_limit=2,
            per_strategy_limit=3,
            per_context_limit=5,
            cooldown_global=0.0,
            cooldown_per_strategy=0.0,
        )
        budget.authorize("S1", "ctx")
        budget.consume("S1", "ctx")
        budget.authorize("S2", "ctx2")
        budget.consume("S2", "ctx2")

        ok, reason = budget.authorize("S3", "ctx3")
        assert ok is False
        assert reason == "GLOBAL_BUDGET_EXHAUSTED"
