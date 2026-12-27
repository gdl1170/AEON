"""Tests for StrategyExplorationBudget (FASE 12)."""
import threading

from core.strategy_exploration_budget import StrategyExplorationBudget


class TestStrategyExplorationBudget:

    def test_exp_bud_01_request_budget_enforced(self):
        budget = StrategyExplorationBudget()
        ok1, _ = budget.authorize("MEMORY_DEDUCTION", "physics")
        assert ok1 is True
        budget.consume("MEMORY_DEDUCTION", "physics")
        ok2, reason = budget.authorize("MEMORY_DEDUCTION", "physics")
        assert ok2 is False

    def test_exp_bud_02_global_budget_enforced(self):
        budget = StrategyExplorationBudget(global_limit=2)
        budget.consume("MEMORY_DEDUCTION", "a")
        budget.consume("MEMORY_DEDUCTION", "b")
        ok, reason = budget.authorize("MEMORY_DEDUCTION", "c")
        assert ok is False
        assert "GLOBAL" in reason

    def test_exp_bud_03_context_budget_enforced(self):
        budget = StrategyExplorationBudget(per_context_limit=2)
        budget.consume("MEMORY_DEDUCTION", "physics")
        budget.consume("MEMORY_DEDUCTION", "physics")
        ok, reason = budget.authorize("MEMORY_DEDUCTION", "physics")
        assert ok is False
        assert "CONTEXT" in reason

    def test_exp_bud_04_strategy_budget_enforced(self):
        budget = StrategyExplorationBudget(per_strategy_limit=2)
        budget.consume("MEMORY_DEDUCTION", "a")
        budget.consume("MEMORY_DEDUCTION", "b")
        ok, reason = budget.authorize("MEMORY_DEDUCTION", "c")
        assert ok is False
        assert "STRATEGY" in reason

    def test_exp_bud_05_cooldown_enforced(self):
        budget = StrategyExplorationBudget(cooldown_per_strategy=300.0)
        budget.consume("MEMORY_DEDUCTION", "physics")
        ok, reason = budget.authorize("MEMORY_DEDUCTION", "physics")
        assert ok is False
        assert "COOLDOWN" in reason

    def test_exp_bud_06_concurrent_requests_isolated(self):
        budget = StrategyExplorationBudget(per_strategy_limit=2)
        results = []

        def worker(ctx):
            ok, _ = budget.authorize("MEMORY_DEDUCTION", ctx)
            if ok:
                budget.consume("MEMORY_DEDUCTION", ctx)
            results.append((ctx, ok))

        threads = [threading.Thread(target=worker, args=(f"ctx{i}",)) for i in range(3)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert len(results) == 3
        authorized = sum(1 for _, ok in results if ok)
        assert authorized >= 1

    def test_exp_bud_state_restore(self):
        budget = StrategyExplorationBudget()
        budget.consume("MEMORY_DEDUCTION", "physics")
        state = budget.state()
        budget2 = StrategyExplorationBudget()
        budget2.restore(state)
        assert budget2._global_used == 1
        assert budget2._per_strategy.get("MEMORY_DEDUCTION") == 1

    def test_exp_bud_reset(self):
        budget = StrategyExplorationBudget()
        budget.consume("MEMORY_DEDUCTION", "physics")
        budget.reset()
        ok, _ = budget.authorize("MEMORY_DEDUCTION", "physics")
        assert ok is True
