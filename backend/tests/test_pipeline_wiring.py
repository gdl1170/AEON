"""The substrate actually reaches the code that pays for the work.

The registry and the request scope are inert until the router and the
interaction orchestrator use them. These tests assert the wiring, not the
principle: inside one request scope a semantically identical retrieval is
paid once, and outside a scope the old behaviour is untouched.
"""

import numpy as np

from core.cognitive_router import CognitiveRouter
from core.pipeline import phases
from core.pipeline.request_context import request_scope


class _Tier:
    def __init__(self):
        self.items = []

    def get_all(self):
        return list(self.items)


class _Memory:
    def __init__(self, signature="v1"):
        self.calls = 0
        self.signature = signature
        self.ephemeral = _Tier()
        self.consolidated = _Tier()

    def _retrieve_membership_signature(self):
        return self.signature

    def retrieve(self, embedding, top_k=5):
        self.calls += 1
        return []

    def search_by_label(self, term):
        return []


class _Simulation:
    def __init__(self):
        self.calls = 0

    def simulate(self, query):
        self.calls += 1
        return type("Outcome", (), {"predicted_outcome": "x"})()


class _Reasoning:
    def deduce(self, premises, query):
        return type("Out", (), {"conclusion": "", "inferences": []})()


def _router_with(memory=None, simulation=None):
    router = CognitiveRouter()
    router._memory = memory or _Memory()
    router._simulation = simulation or _Simulation()
    router._ontology = None
    return router


# ── Single authority ─────────────────────────────────────────────────────

def test_the_router_reads_its_phase_classification_from_the_registry():
    assert CognitiveRouter is not None
    from core.cognitive_router import EVIDENCE_CRITICAL_PHASES

    assert EVIDENCE_CRITICAL_PHASES is phases.EVIDENCE_PHASES


def test_the_router_caps_are_the_registry_caps():
    from core.cognitive_router import (
        DEGRADED_ADVISORY_CAP,
        DEGRADED_EVIDENCE_CAP,
        degradation_confidence_cap,
    )

    assert DEGRADED_EVIDENCE_CAP == phases.CAP_EVIDENCE_FAILED
    assert DEGRADED_ADVISORY_CAP == phases.CAP_ADVISORY_FAILED
    assert degradation_confidence_cap([]) == phases.confidence_cap([])
    assert degradation_confidence_cap(["what_if"]) == phases.confidence_cap(["what_if"])


# ── Retrieval deduplication ──────────────────────────────────────────────

def test_one_request_pays_for_the_same_retrieval_once():
    memory = _Memory()
    router = _router_with(memory=memory)
    embedding = np.zeros(384)

    with request_scope() as ctx:
        router._run_memory_retrieval(embedding, [], [])
        router._run_memory_retrieval(embedding, [], [])
        stats = ctx.metrics()["operations"]["memory.retrieve"]

    assert memory.calls == 1
    assert stats["calls_total"] == 2
    assert stats["executions"] == 1
    assert stats["cache_hits"] == 1


def test_without_a_request_scope_nothing_is_cached():
    # Standalone calls (tests, scripts) must keep the old behaviour exactly.
    memory = _Memory()
    router = _router_with(memory=memory)
    embedding = np.zeros(384)
    router._run_memory_retrieval(embedding, [], [])
    router._run_memory_retrieval(embedding, [], [])
    assert memory.calls == 2


def test_two_requests_do_not_share_the_retrieval():
    memory = _Memory()
    router = _router_with(memory=memory)
    embedding = np.zeros(384)
    with request_scope():
        router._run_memory_retrieval(embedding, [], [])
    with request_scope():
        router._run_memory_retrieval(embedding, [], [])
    assert memory.calls == 2


# ── Simulation deduplication ─────────────────────────────────────────────

def test_one_request_pays_for_the_same_simulation_once():
    simulation = _Simulation()
    router = _router_with(simulation=simulation)

    with request_scope() as ctx:
        router._run_simulation("what if X", np.zeros(384))
        router._run_simulation("what if X", np.zeros(384))
        stats = ctx.metrics()["operations"]["simulation.simulate"]

    assert simulation.calls == 1
    assert stats["executions"] == 1
    assert stats["cache_hits"] == 1


def test_a_different_scenario_is_a_second_simulation():
    simulation = _Simulation()
    router = _router_with(simulation=simulation)
    with request_scope():
        router._run_simulation("what if X", np.zeros(384))
        router._run_simulation("what if Y", np.zeros(384))
    assert simulation.calls == 2


# ── Attribution ──────────────────────────────────────────────────────────

def test_the_orchestrator_reuses_the_retrieval_it_already_paid_for():
    from core.interaction_orchestrator import InteractionOrchestrator

    memory = _Memory()
    orchestrator = InteractionOrchestrator(embed_fn=lambda text: np.zeros(384))
    exp = orchestrator.create_experience(raw_input="Parlami della Terra")

    with request_scope() as ctx:
        orchestrator.process(exp=exp, memory=memory, reasoning=_Reasoning())
        stats = ctx.metrics()["operations"]["memory.retrieve"]

    # novelty (top_k=3) and the reasoning premises (top_k=3) are the same ask.
    assert memory.calls == 1
    assert stats["calls_total"] == 2
    assert stats["executions"] == 1


def test_the_orchestrator_does_not_reuse_a_different_top_k():
    from core.interaction_orchestrator import InteractionOrchestrator

    memory = _Memory()
    orchestrator = InteractionOrchestrator(embed_fn=lambda text: np.zeros(384))
    exp = orchestrator.create_experience(raw_input="Parlami della Terra")

    with request_scope():
        orchestrator._compute_novelty(exp.embedding, memory.retrieve)
        orchestrator._observe_question(
            exp, memory,
            monitor=type("M", (), {
                "observe": lambda *a, **k: None,
                "assess_interaction": lambda *a, **k: type(
                    "A", (), {"__dict__": {}}
                )(),
            })(),
            novelty=0.5, result={},
        )

    assert memory.calls == 2


def test_the_metrics_say_who_asked_and_who_reused():
    memory = _Memory()
    router = _router_with(memory=memory)
    embedding = np.zeros(384)
    with request_scope() as ctx:
        ctx.retrieve("interaction_orchestrator.observe", embedding, 5,
                     lambda: memory.retrieve(embedding, 5), store=memory)
        router._run_memory_retrieval(embedding, [], [])
        stats = ctx.metrics()["operations"]["memory.retrieve"]
    assert stats["by_caller"]["interaction_orchestrator.observe"] == 1
    assert stats["by_caller"]["cognitive_router.memory_retrieval"] == 1
    assert stats["executions"] == 2  # top_k 5 vs 10 are different asks


def test_the_orchestrator_what_if_reuses_the_router_simulation():
    from core.interaction_orchestrator import InteractionOrchestrator

    class _Sim:
        def __init__(self):
            self.calls = 0

        def simulate(self, text):
            self.calls += 1
            return type("Out", (), {"predicted_outcome": "x"})()

    sim, orchestrator = _Sim(), InteractionOrchestrator()
    with request_scope():
        orchestrator._simulate_what_if("what if piove", sim, {})
        orchestrator._simulate_what_if("what if piove", sim, {})
    assert sim.calls == 1

    sim2 = _Sim()
    with request_scope():
        orchestrator._simulate_what_if("what if piove", sim2, {})
        orchestrator._simulate_what_if("what if nevica", sim2, {})
    assert sim2.calls == 2
