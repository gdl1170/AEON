"""The phase registry and the per-request scope, as pure contracts.

These two modules are the substrate the rest of the refactor stands on, so
their invariants are asserted directly instead of being inferred from an
end-to-end request:

* the registry knows exactly the phases the router actually traces,
* the caps are the ones the epistemic contract promises,
* an unexecuted conditional phase is not a failed one,
* the request cache reuses work only when the semantics are identical,
* nothing leaks between two requests.
"""

import numpy as np

from core.pipeline.phases import (
    ADVISORY,
    ADVISORY_PHASES,
    CAP_ADVISORY_FAILED,
    CAP_EVIDENCE_FAILED,
    CAP_HEALTHY,
    EVIDENCE,
    EVIDENCE_PHASES,
    EXECUTED,
    FAILED,
    PHASES,
    SKIPPED_CONDITION,
    SKIPPED_DEPENDENCY,
    confidence_cap,
    failure_policy_for,
    outcome_for,
    phase,
    unclassified,
)
from core.pipeline.request_context import (
    OperationStats,
    RequestContext,
    current_request_context,
    request_scope,
)

# The names the router actually writes into its trace. Kept here as a literal
# on purpose: if the router grows a phase the registry does not know, this
# list and the registry disagree and the test below says so.
TRACED_BY_ROUTER = [
    "ethics",
    "conversational_turn",
    "language_engine",
    "domain_knowledge",
    "self_reflection",
    "intent_classifier",
    "query_normalizer",
    "entity_resolution",
    "concept_extraction",
    "semantic_query_understanding",
    "knowledge_sufficiency",
    "memory_retrieval",
    "knowledge_graph",
    "causal_reasoning",
    "knowledge_relevance_filter",
    "semantic_relevance_validation",
    "knowledge_grounding",
    "reasoning",
    "simulation",
    "reflection",
    "what_if",
]


# ── Registry ──────────────────────────────────────────────────────────────

def test_the_registry_is_the_full_pipeline():
    assert len(PHASES) == 21


def test_every_traced_phase_is_classified():
    assert unclassified(TRACED_BY_ROUTER) == ()


def test_the_registry_declares_no_phase_the_router_never_traces():
    assert set(phase.name for phase in PHASES) == set(TRACED_BY_ROUTER)


def test_the_split_is_fifteen_evidence_and_six_advisory():
    assert len(EVIDENCE_PHASES) == 15
    assert len(ADVISORY_PHASES) == 6


def test_the_six_advisory_phases_are_the_named_ones():
    assert ADVISORY_PHASES == frozenset({
        "conversational_turn", "ethics", "intent_classifier",
        "query_normalizer", "reflection", "what_if",
    })


def test_every_phase_declares_its_whole_contract():
    for definition in PHASES:
        assert definition.category in (EVIDENCE, ADVISORY)
        assert definition.condition
        assert definition.failure_policy
        assert definition.confidence_policy
        assert definition.stage
        assert isinstance(definition.dependencies, tuple)


def test_a_phase_can_be_looked_up_by_name():
    assert phase("knowledge_grounding").is_evidence
    assert phase("what_if").category == ADVISORY
    assert phase("does_not_exist") is None


# ── Caps ──────────────────────────────────────────────────────────────────

def test_caps_are_the_contract():
    assert CAP_HEALTHY == 1.0
    assert CAP_ADVISORY_FAILED == 0.60
    assert CAP_EVIDENCE_FAILED == 0.35


def test_no_failure_means_no_cap():
    assert confidence_cap([]) == 1.0


def test_an_evidence_failure_caps_below_the_medium_threshold():
    assert confidence_cap(["knowledge_grounding"]) == 0.35
    assert confidence_cap(["knowledge_grounding"]) < 0.40


def test_an_advisory_failure_caps_softer():
    assert confidence_cap(["what_if"]) == 0.60


def test_an_unknown_phase_is_treated_as_evidence():
    # An unclassified failure must never be the reason confidence stays high.
    assert confidence_cap(["mystery_phase"]) == 0.35


def test_evidence_dominates_when_both_kinds_failed():
    assert confidence_cap(["reflection", "reasoning"]) == 0.35


def test_failure_policy_defaults_to_the_strictest_reading():
    assert failure_policy_for("mystery_phase") == failure_policy_for("reasoning")


# ── Outcomes ──────────────────────────────────────────────────────────────

def test_an_unactivated_phase_is_not_a_failed_phase():
    assert outcome_for(failed=False, skipped_condition=True) == SKIPPED_CONDITION
    assert outcome_for(failed=False, skipped_dependency=True) == SKIPPED_DEPENDENCY
    assert outcome_for(failed=True) == FAILED
    assert outcome_for(failed=False) == EXECUTED


# ── Request scope: retrieval ──────────────────────────────────────────────

class _Store:
    """Minimal store with a membership signature, like EvolutionaryMemory."""

    def __init__(self, signature="v1"):
        self.signature = signature
        self.calls = 0

    def _retrieve_membership_signature(self):
        return self.signature

    def produce(self, items):
        def _fn():
            self.calls += 1
            return items
        return _fn


def test_identical_retrieval_runs_once():
    ctx = RequestContext()
    store = _Store()
    emb = np.zeros(384)

    first = ctx.retrieve("ask", emb, 5, store.produce(["a"]), store=store)
    second = ctx.retrieve("router", emb, 5, store.produce(["a"]), store=store)

    assert first is second
    assert store.calls == 1
    stats = ctx.metrics()["operations"]["memory.retrieve"]
    assert stats["calls_total"] == 2
    assert stats["executions"] == 1
    assert stats["cache_hits"] == 1
    assert stats["by_caller"] == {"ask": 1, "router": 1}
    assert stats["hits_by_caller"] == {"router": 1}


def test_a_different_top_k_is_a_different_retrieval():
    ctx = RequestContext()
    store = _Store()
    emb = np.zeros(384)
    ctx.retrieve("ask", emb, 5, store.produce(["a"]), store=store)
    ctx.retrieve("router", emb, 10, store.produce(["b"]), store=store)
    assert store.calls == 2


def test_a_different_store_is_a_different_retrieval():
    ctx = RequestContext()
    emb = np.zeros(384)
    a, b = _Store(), _Store()
    ctx.retrieve("ask", emb, 5, a.produce(["a"]), store=a)
    ctx.retrieve("ask", emb, 5, b.produce(["b"]), store=b)
    assert (a.calls, b.calls) == (1, 1)


def test_a_membership_change_is_not_reused():
    # A promotion during the request changes what retrieve would return; the
    # cache must not serve the pre-promotion list.
    ctx = RequestContext()
    store = _Store(signature="v2")
    emb = np.zeros(384)
    ctx.retrieve("ask", emb, 5, store.produce(["before"]), store=store)
    store.signature = "v3"
    assert ctx.retrieve("ask", emb, 5, store.produce(["after"]), store=store) == ["after"]
    assert store.calls == 2


def test_two_requests_never_share_a_retrieval():
    store = _Store()
    emb = np.zeros(384)
    first, second = RequestContext(), RequestContext()
    first.retrieve("ask", emb, 5, store.produce(["a"]), store=store)
    second.retrieve("ask", emb, 5, store.produce(["a"]), store=store)
    assert store.calls == 2


# ── Request scope: simulation ─────────────────────────────────────────────

def test_identical_simulation_runs_once():
    ctx = RequestContext()
    calls = []

    def producer():
        calls.append(1)
        return "outcome"

    ctx.simulate("orchestrator", "what if X", {"a": 1}, producer)
    ctx.simulate("router", "what if X", {"a": 1}, producer)
    assert len(calls) == 1


def test_a_different_scenario_is_a_different_simulation():
    ctx = RequestContext()
    calls = []

    def producer():
        calls.append(1)
        return "outcome"

    ctx.simulate("router", "what if X", {}, producer)
    ctx.simulate("router", "what if Y", {}, producer)
    assert len(calls) == 2


def test_different_simulation_parameters_are_not_reused():
    ctx = RequestContext()
    calls = []

    def producer():
        calls.append(1)
        return "outcome"

    ctx.simulate("router", "what if X", {"budget": 1}, producer)
    ctx.simulate("router", "what if X", {"budget": 2}, producer)
    assert len(calls) == 2


# ── Request scope: ledger and scope ───────────────────────────────────────

def test_a_degradation_event_carries_the_required_fields_and_no_content():
    ctx = RequestContext()
    event = ctx.record_degradation(
        phase="knowledge_graph",
        component="cognitive_router",
        exception_type="RuntimeError",
        failure_policy="fail_open_cap_evidence",
        fallback_used=True,
        confidence_impact=0.65,
    )
    assert event["request_id"] == ctx.request_id
    assert set(event) == {
        "request_id", "phase", "component", "exception_type", "failure_policy",
        "degraded", "fallback_used", "confidence_impact", "recovered",
    }
    assert "query" not in event
    assert ctx.metrics()["degraded_phases"] == ["knowledge_graph"]


def test_metrics_report_the_shape_the_report_promises():
    ctx = RequestContext()
    store = _Store()
    emb = np.zeros(384)
    ctx.retrieve("ask", emb, 5, store.produce(["a"]), store=store)
    ctx.retrieve("ask", emb, 5, store.produce(["a"]), store=store)
    metrics = ctx.metrics()
    assert metrics["request_id"] == ctx.request_id
    assert set(metrics["operations"]) == {"memory.retrieve"}
    for key in ("calls_total", "executions", "cache_hits", "total_latency_ms"):
        assert key in metrics["operations"]["memory.retrieve"]


def test_the_scope_is_visible_inside_and_gone_outside():
    assert current_request_context() is None
    with request_scope() as ctx:
        assert current_request_context() is ctx
    assert current_request_context() is None


def test_a_nested_scope_does_not_split_the_counters():
    with request_scope() as outer:
        with request_scope() as inner:
            assert inner is outer


def test_stats_snapshot_is_a_copy():
    stats = OperationStats(calls=1)
    snapshot = stats.snapshot()
    snapshot["calls_total"] = 99
    assert stats.calls == 1


def test_phase_durations_accumulate_per_phase():
    ctx = RequestContext()
    ctx.record_phase_duration("reasoning", 12.5)
    ctx.record_phase_duration("reasoning", 2.5)
    ctx.record_phase_duration("ethics", 0.4)
    durations = ctx.metrics()["phase_durations_ms"]
    assert durations["reasoning"] == 15.0
    assert durations["ethics"] == 0.4
