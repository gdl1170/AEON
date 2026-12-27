"""S5 — contraction barrier extended from preferred_order to exploration.

After the anti-oscillation barrier refuses a reorder for a context,
BehavioralAdaptation holds a wall-clock contraction (contraction_hold) and the
exploration budget freezes that context (CONTEXT_CONTRACTION_HOLD) — preferred
order and exploration contract together toward the fixed point.
"""
import tempfile

from core.behavioral_adaptation import (
    MEMORY_DEDUCTION,
    REASONING_ENGINE,
    ReasoningPolicyStore,
)
from core.strategy_exploration_budget import StrategyExplorationBudget

FLIPPED = [MEMORY_DEDUCTION, REASONING_ENGINE,
           "GRAPH_CONCEPT", "DOMAIN_COMPOSITION", "INTENT_BUILDER", "ONTOLOGY_TRAVERSAL"]
THIRD = ["GRAPH_CONCEPT", MEMORY_DEDUCTION, REASONING_ENGINE,
         "DOMAIN_COMPOSITION", "INTENT_BUILDER", "ONTOLOGY_TRAVERSAL"]


def _seed_oscillation(policy: ReasoningPolicyStore, context: str) -> list:
    """Evidence says MEMORY_DEDUCTION wins (→ FLIPPED), but the history
    [FLIPPED, THIRD, X, Y] already visited FLIPPED: a genuine revisit the
    barrier must refuse (same shape as CV-16/17). Returns the held order Y."""
    x = ["INTENT_BUILDER", REASONING_ENGINE, MEMORY_DEDUCTION,
         "GRAPH_CONCEPT", "DOMAIN_COMPOSITION", "ONTOLOGY_TRAVERSAL"]
    y = ["ONTOLOGY_TRAVERSAL", REASONING_ENGINE, MEMORY_DEDUCTION,
         "GRAPH_CONCEPT", "DOMAIN_COMPOSITION", "INTENT_BUILDER"]
    policy._order_history[context] = [FLIPPED, THIRD, x, y]
    for _ in range(3):
        policy.record_outcome(context, MEMORY_DEDUCTION, sign="success",
                              quality=0.9, event_id=f"w_{_}", source_id="s")
        policy.record_outcome(context, REASONING_ENGINE, sign="failure",
                              quality=0.1, event_id=f"l_{_}", source_id="s")
    return y


class TestBehavioralContractionHold:
    def test_no_hold_before_any_refusal(self):
        ctx = "ctx-s5-1"
        policy = ReasoningPolicyStore(data_dir=tempfile.mkdtemp())
        for _ in range(2):
            policy.record_outcome(ctx, MEMORY_DEDUCTION, sign="success", quality=0.9)
            policy.record_outcome(ctx, REASONING_ENGINE, sign="failure", quality=0.1)
        assert policy.preferred_order(ctx)[0] == MEMORY_DEDUCTION
        assert policy.contraction_hold(ctx) == 0.0

    def test_oscillation_refused_and_hold_set(self):
        ctx = "ctx-s5-2"
        policy = ReasoningPolicyStore(data_dir=tempfile.mkdtemp())
        y = _seed_oscillation(policy, ctx)
        held = policy.preferred_order(ctx)
        assert policy.contraction_hold(ctx) > 0.0
        assert policy._cooldown_hits.get(ctx, 0) >= 1
        assert held == y  # last order held, revisit refused

    def test_hold_expires(self):
        policy = ReasoningPolicyStore(data_dir=tempfile.mkdtemp())
        policy._contraction_until["ctx-old"] = 1_000  # long past
        assert policy.contraction_hold("ctx-old") == 0.0

    def test_hold_persisted_across_reload(self):
        ctx = "ctx-s5-3"
        d = tempfile.mkdtemp()
        policy = ReasoningPolicyStore(data_dir=d)
        _seed_oscillation(policy, ctx)
        policy.preferred_order(ctx)
        fresh = ReasoningPolicyStore(data_dir=d)
        assert fresh.contraction_hold(ctx) > 0.0
        assert fresh.to_dict()["contraction_until"].get(ctx) is not None


class TestExplorationBudgetHold:
    def test_hold_freezes_context_exploration(self):
        b = StrategyExplorationBudget()
        b.hold_contraction("dom-x", seconds=30)
        allowed, reason = b.authorize("REASONING_ENGINE", "dom-x")
        assert allowed is False
        assert reason == "CONTEXT_CONTRACTION_HOLD"

    def test_unrelated_context_unaffected(self):
        b = StrategyExplorationBudget()
        b.hold_contraction("dom-x", seconds=30)
        allowed, reason = b.authorize("REASONING_ENGINE", "dom-other")
        assert allowed is True
        assert reason == "AUTHORIZED"

    def test_release_restores(self):
        b = StrategyExplorationBudget()
        b.hold_contraction("dom-x", seconds=30)
        b.release_contraction("dom-x")
        allowed, _ = b.authorize("REASONING_ENGINE", "dom-x")
        assert allowed is True

    def test_hold_roundtrip_restore(self):
        b = StrategyExplorationBudget()
        b.hold_contraction("dom-x", seconds=30)
        fresh = StrategyExplorationBudget()
        fresh.restore(b.to_dict())
        allowed, reason = fresh.authorize("REASONING_ENGINE", "dom-x")
        assert allowed is False and reason == "CONTEXT_CONTRACTION_HOLD"

    def test_reset_clears_holds(self):
        b = StrategyExplorationBudget()
        b.hold_contraction("dom-x", seconds=30)
        b.reset()
        allowed, _ = b.authorize("REASONING_ENGINE", "dom-x")
        assert allowed is True


class TestCouplingLogic:
    def test_active_contraction_denies_via_budget(self):
        """The router coupling: rp.contraction_hold>0 -> budget frozen."""
        context = "dom-couple"
        policy = ReasoningPolicyStore(data_dir=tempfile.mkdtemp())
        _seed_oscillation(policy, context)
        policy.preferred_order(context)  # barrier refusal arms the hold
        budget = StrategyExplorationBudget()
        assert policy.contraction_hold(context) > 0
        budget.hold_contraction(context)
        allowed, reason = budget.authorize("REASONING_ENGINE", context)
        assert allowed is False
        assert reason == "CONTEXT_CONTRACTION_HOLD"
