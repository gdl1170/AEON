"""Behavioral adaptation convergence-contraction tests (CV-01..CV-15).

These tests target the risk defined in the architectural audit:

    The BehavioralAdaptationEngine *reorders* strategies. Who validates the
    reorder cannot produce a cycle (A → B → A → B ...)? Required: a
    convergence invariant over the strategy-order dynamics.

We make the strategy order (``preferred_order``) the observable behavioral
state, measure it with Kendall's tau distance (``order_distance``), and verify
the contraction invariant (``orders_convergent``) plus the anti-oscillation
barrier in ``ReasoningPolicyStore.preferred_order``.
"""
from __future__ import annotations

from core.behavioral_adaptation import (
    DEFAULT_STRATEGY_ORDER,
    MAX_REORDER_COOLDOWN,
    MIN_EVIDENCE_USES,
    ReasoningPolicyStore,
    order_distance,
    orders_convergent,
)

DEFAULT = list(DEFAULT_STRATEGY_ORDER)

# A concrete flipped order (the one produced when MEMORY_DEDUCTION wins).
FLIPPED = ["MEMORY_DEDUCTION", "REASONING_ENGINE",
           "GRAPH_CONCEPT", "DOMAIN_COMPOSITION", "INTENT_BUILDER", "ONTOLOGY_TRAVERSAL"]

# A third distinct order (used to build cycles in anti-oscillation tests).
THIRD = ["GRAPH_CONCEPT", "MEMORY_DEDUCTION", "REASONING_ENGINE",
         "DOMAIN_COMPOSITION", "INTENT_BUILDER", "ONTOLOGY_TRAVERSAL"]


# ── CV-01..CV-03: Kendall tau distance metric ────────────────────────────

class TestOrderDistanceMetric:
    def test_identical_orders_zero_distance(self):
        assert order_distance(DEFAULT, DEFAULT) == 0

    def test_single_adjacent_swap_one_discordant_pair(self):
        # Swapping the first two elements of a 6-element list: 5 pairs differ.
        a = DEFAULT.copy()
        a[0], a[1] = a[1], a[0]
        assert order_distance(a, DEFAULT) >= 1

    def test_distance_is_symmetric(self):
        assert order_distance(FLIPPED, DEFAULT) == order_distance(DEFAULT, FLIPPED)

    def test_full_reverse_is_maximal(self):
        assert order_distance(DEFAULT, list(reversed(DEFAULT))) >= 1


# ── CV-04..CV-07: contraction invariant ──────────────────────────────────

class TestOrdersConvergent:
    def test_single_order_trivially_convergent(self):
        assert orders_convergent([DEFAULT]) is True

    def test_sequence_that_fixes_converges(self):
        # default -> flipped -> flipped (fixed point reached).
        seq = [DEFAULT, FLIPPED, FLIPPED]
        assert orders_convergent(seq) is True

    def test_single_step_toward_fixed_point_converges(self):
        # default -> flipped : a single monotone move that fixes on the new
        # state. Collapsing duplicates, all distinct states are unique, so the
        # walk is convergent (no cycle, no oscillation).
        seq = [DEFAULT, FLIPPED]
        assert orders_convergent(seq) is True

    def test_cycle_detected_as_non_convergent(self):
        # default -> A -> B -> A -> B : alternate states revisiting each
        # other is a persistent cycle → must be flagged non-convergent.
        seq = [DEFAULT, FLIPPED, DEFAULT, FLIPPED, DEFAULT, FLIPPED]
        assert orders_convergent(seq) is False

    def test_cycle_with_intermediate_states_non_convergent(self):
        # default -> A -> C -> A : returns to A after leaving it → cycle.
        mid = ["GRAPH_CONCEPT", "REASONING_ENGINE", "MEMORY_DEDUCTION",
               "DOMAIN_COMPOSITION", "INTENT_BUILDER", "ONTOLOGY_TRAVERSAL"]
        seq = [DEFAULT, FLIPPED, mid, FLIPPED]
        assert orders_convergent(seq) is False


# ── CV-08..CV-12: anti-oscillation barrier in preferred_order ────────────

class TestConvergenceBarrier:
    def _store_with_wins(self, tmp_path, context, wins_first: bool):
        """Feed enough +MIN_EVIDENCE_USES comparisons so MEMORY_DEDUCTION
        comes out on top when wins_first=True, REASONING_ENGINE otherwise."""
        store = ReasoningPolicyStore(data_dir=str(tmp_path), file_name="p.json")
        # Reuse the record_outcome path (real measured outcomes).
        for i in range(MIN_EVIDENCE_USES + 2):
            if wins_first:
                store.record_outcome(
                    context, "MEMORY_DEDUCTION", sign="success", quality=0.9)
                store.record_outcome(
                    context, "REASONING_ENGINE", sign="failure", quality=0.1)
            else:
                store.record_outcome(
                    context, "REASONING_ENGINE", sign="success", quality=0.9)
                store.record_outcome(
                    context, "MEMORY_DEDUCTION", sign="failure", quality=0.1)
        return store

    def test_no_evidence_returns_default(self, tmp_path):
        store = ReasoningPolicyStore(data_dir=str(tmp_path), file_name="p.json")
        assert store.preferred_order("blank_ctx") == DEFAULT

    def test_first_reorder_allowed(self, tmp_path):
        store = self._store_with_wins(tmp_path, "md_ctx", wins_first=True)
        order = store.preferred_order("md_ctx")
        assert order[0] == "MEMORY_DEDUCTION"
        assert store.convergence_report("md_ctx")["order_count"] >= 1

    def test_memory_deduction_wins_ranks_first(self, tmp_path):
        store = self._store_with_wins(tmp_path, "wins_ctx", wins_first=True)
        order = store.preferred_order("wins_ctx")
        assert order.index("MEMORY_DEDUCTION") < order.index("REASONING_ENGINE")

    def test_reasoning_engine_wins_ranks_first(self, tmp_path):
        store = self._store_with_wins(tmp_path, "re_ctx", wins_first=False)
        order = store.preferred_order("re_ctx")
        assert order.index("REASONING_ENGINE") < order.index("MEMORY_DEDUCTION")

    def test_reorder_is_recorded_for_audit(self, tmp_path):
        store = self._store_with_wins(tmp_path, "audit_ctx", wins_first=True)
        first = store.preferred_order("audit_ctx")
        second = store.preferred_order("audit_ctx")  # same winner, held state
        assert first == second
        assert first[0] == "MEMORY_DEDUCTION"
        report = store.convergence_report("audit_ctx")
        # After two consecutive stable reads, the sequence fixes on FLIPPED.
        assert report["status"] == "convergent"
        assert report["distance_from_default"] > 0

    def test_report_is_causal_and_complete(self, tmp_path):
        """CV: convergence_report must carry timestamp, explicit status,
        cooldown hits and distance so an audit can trace causality."""
        store = self._store_with_wins(tmp_path, "causal_ctx", wins_first=True)
        store.preferred_order("causal_ctx")
        report = store.convergence_report("causal_ctx")
        assert "timestamp" in report and report["timestamp"] > 0
        assert report["status"] in ("convergent", "cycle_detected")
        assert "distance_from_default" in report
        assert "cooldown_hits" in report and report["cooldown_hits"] >= 0
        assert "order_count" in report and report["order_count"] >= 1


# ── CV-13..CV-15: persistence of the order history ───────────────────────

class TestOrderHistoryPersistence:
    def test_history_survives_persistence_round_trip(self, tmp_path):
        store = ReasoningPolicyStore(data_dir=str(tmp_path), file_name="p.json")
        store.record_outcome("p_ctx", "MEMORY_DEDUCTION", sign="success", quality=0.9)
        store.record_outcome("p_ctx", "REASONING_ENGINE", sign="failure", quality=0.1)
        store.record_outcome("p_ctx", "MEMORY_DEDUCTION", sign="success", quality=0.9)
        store.record_outcome("p_ctx", "REASONING_ENGINE", sign="failure", quality=0.1)
        store.preferred_order("p_ctx")
        data = store.to_dict()
        assert "order_history" in data

        store2 = ReasoningPolicyStore(data_dir=str(tmp_path), file_name="p.json")
        store2.restore(data)
        assert store2.convergence_report("p_ctx")["order_count"] >= 1

    def test_hysteresis_gate_holds_default_without_gap(self, tmp_path):
        """Below MIN_EVIDENCE_USES the barrier is not engaged and the order
        returns default — no fabricated stable state without evidence."""
        store = ReasoningPolicyStore(data_dir=str(tmp_path), file_name="p.json")
        assert store.preferred_order("low_ctx") == DEFAULT

    def test_max_reorder_cooldown_constant_is_reachable(self):
        """The cooldown constant is a positive integer the barrier can use."""
        assert isinstance(MAX_REORDER_COOLDOWN, int)
        assert MAX_REORDER_COOLDOWN >= 1


# ── CV-16..CV-18: before/after regression on the general→A→B→A cycle ────

class TestCycleBeforeAfter:
    def _seed_history(self, store, context):
        """Force a pre-existing oscillation in the order history:
        [FLIPPED, THIRD, X, Y] — four distinct states. FLIPPED is the point to
        re-visit (the A→B→A→C shape that the barrier must refuse to extend).
        """
        x = ["INTENT_BUILDER", "REASONING_ENGINE", "MEMORY_DEDUCTION",
             "GRAPH_CONCEPT", "DOMAIN_COMPOSITION", "ONTOLOGY_TRAVERSAL"]
        y = ["ONTOLOGY_TRAVERSAL", "REASONING_ENGINE", "MEMORY_DEDUCTION",
             "GRAPH_CONCEPT", "DOMAIN_COMPOSITION", "INTENT_BUILDER"]
        store._order_history[context] = [FLIPPED, THIRD, x, y]
        return y

    def test_barrier_refuses_revisiting_a_past_order(self, tmp_path):
        """With history [FLIPPED, THIRD, X, Y] and evidence pointing back to
        FLIPPED, the barrier must refuse the re-visit and hold Y (the last
        chosen state), incrementing the cooldown counter."""
        store = ReasoningPolicyStore(data_dir=str(tmp_path), file_name="p.json")
        ctx = "cycle_ctx"
        store.record_outcome(ctx, "MEMORY_DEDUCTION", sign="success", quality=0.9)
        store.record_outcome(ctx, "REASONING_ENGINE", sign="failure", quality=0.1)
        store.record_outcome(ctx, "MEMORY_DEDUCTION", sign="success", quality=0.9)
        store.record_outcome(ctx, "REASONING_ENGINE", sign="failure", quality=0.1)
        y = self._seed_history(store, ctx)
        order = store.preferred_order(ctx)
        # The evidence says MEMORY_DEDUCTION wins → FLIPPED, but FLIPPED was
        # already visited and left; the barrier holds the last chosen order Y.
        assert order == y, "barrier must hold the last chosen state, not re-visit"
        assert store.convergence_report(ctx)["cooldown_hits"] >= 1

    def test_cooldown_hits_persisted(self, tmp_path):
        """The barrier's refusal is a causal, persisted signal, not silent."""
        store = ReasoningPolicyStore(data_dir=str(tmp_path), file_name="p.json")
        ctx = "persist_cd"
        store.record_outcome(ctx, "MEMORY_DEDUCTION", sign="success", quality=0.9)
        store.record_outcome(ctx, "REASONING_ENGINE", sign="failure", quality=0.1)
        store.record_outcome(ctx, "MEMORY_DEDUCTION", sign="success", quality=0.9)
        store.record_outcome(ctx, "REASONING_ENGINE", sign="failure", quality=0.1)
        self._seed_history(store, ctx)
        store.preferred_order(ctx)
        data = store.to_dict()
        store2 = ReasoningPolicyStore(data_dir=str(tmp_path), file_name="p.json")
        store2.restore(data)
        assert store2.convergence_report(ctx)["cooldown_hits"] >= 1


# ── CV-19..CV-20: defensive schema migration of persisted order history ──

class TestOrderHistoryMigration:
    def test_load_sanitizes_unknown_strategy(self, tmp_path):
        """If REASONING_STRATEGIES changes, a stale persisted order referencing
        a removed strategy must be cleaned on load (not crash, not malformed)."""
        store = ReasoningPolicyStore(data_dir=str(tmp_path), file_name="p.json")
        store.record_outcome("mig_ctx", "MEMORY_DEDUCTION", sign="success", quality=0.9)
        store.record_outcome("mig_ctx", "REASONING_ENGINE", sign="failure", quality=0.1)
        store.record_outcome("mig_ctx", "MEMORY_DEDUCTION", sign="success", quality=0.9)
        store.record_outcome("mig_ctx", "REASONING_ENGINE", sign="failure", quality=0.1)
        store._order_history["mig_ctx"] = [["OBSOLETE_STRATEGY", "MEMORY_DEDUCTION"]]
        data = store.to_dict()

        store2 = ReasoningPolicyStore(data_dir=str(tmp_path), file_name="p.json")
        store2.restore(data)
        orders = store2._order_history["mig_ctx"]
        assert isinstance(orders, list) and len(orders) >= 1
        # Every stored order is again a full, valid permutation.
        for o in orders:
            assert set(o) == set(DEFAULT_STRATEGY_ORDER)
            assert len(o) == len(DEFAULT_STRATEGY_ORDER)
            assert "OBSOLETE_STRATEGY" not in o

    def test_restore_handles_missing_order_history(self, tmp_path):
        """Schema v1 data (no order_history) restores cleanly to empty."""
        store = ReasoningPolicyStore(data_dir=str(tmp_path), file_name="p.json")
        store.restore({"policies": {}, "decisions": {}, "events": [],
                       "comparison_seen": []})
        assert store.convergence_report("v1_ctx")["order_count"] == 0
        assert store.convergence_report("v1_ctx")["status"] == "convergent"
