"""The running cycle does what is claimed of it, and leaves answers alone.

Covers: the 2-second tick and its isolation from anything an answer reads, the
typed neuron population, per-cycle connection decay, the confidence bounds,
coherence from real inputs, the seven bias detectors, transitive inference, the
what-if path and the formal state report.
"""
import inspect
import re
from types import SimpleNamespace

import numpy as np
import pytest

from core.cognitive_engine import (
    MINIMUM_NEURONS,
    NEURON_TYPES,
    TYPED_NEURONS_PER_TYPE,
    CognitiveEngine,
)
from core.cognitive_runtime import _COGNITIVE_TICK_INTERVAL, CognitiveRuntime
from core.coherence_engine import CoherenceEngine
from core.confidence_model import CONFIDENCE_CAP, CONFIDENCE_FLOOR, dynamic_confidence
from core.interaction_orchestrator import InteractionOrchestrator, is_what_if
from core.internal_thought_engine import InternalThoughtEngine
from core.meta_cognitive_monitor import BIAS_DETECTORS, MetaCognitiveMonitor
from core.neural_message_bus import NeuralMessageBus
from core.neural_scheduler import NeuralScheduler
from core.reasoning_engine import ReasoningEngine, ReasoningType
from models.neuron import Neuron


def _engine(n: int = 12, dims: int = 32) -> CognitiveEngine:
    engine = CognitiveEngine(n_neurons=n, n_dims=dims, embedding_mode="legacy")
    return engine


def _neuron_fingerprint(engine):
    return {
        nid: (
            n.internal_state.tobytes(), n.weight, n.confidence, n.activation_count,
            n.activity_level, n.energy_state, n.specialization, n.reliability,
            tuple(n.memory_trace),
            tuple((c.target_id, c.weight, c.strength, c.usage_count, c.last_activated)
                  for c in n.connections),
        )
        for nid, n in engine.neurons.items()
    }


# ── the tick ────────────────────────────────────────────────────────────────

def test_tick_period_is_two_seconds():
    assert _COGNITIVE_TICK_INTERVAL == 2.0


def _runtime(engine):
    bus = NeuralMessageBus()
    runtime = CognitiveRuntime()
    runtime._engine_ref = engine
    runtime._message_bus = bus
    runtime._scheduler = NeuralScheduler(message_bus=bus)
    return runtime, bus


def test_tick_moves_messages_and_thoughts_in_active_mode():
    engine = _engine()
    runtime, bus = _runtime(engine)
    for _ in range(5):
        runtime.run_cognitive_tick()
    assert runtime.state.sleep_mode.value == "ACTIVE"
    assert bus.get_stats()["total_sent"] > 0
    assert bus.get_stats()["total_received"] == bus.get_stats()["total_sent"]
    assert bus.get_stats()["pending_inboxes"] == 0
    assert runtime.state.total_internal_thoughts >= 5
    assert runtime.state.total_broadcasts == bus.get_stats()["total_sent"]
    assert runtime.awake_thoughts


def test_tick_never_writes_to_a_neuron():
    engine = _engine()
    runtime, _ = _runtime(engine)
    before = _neuron_fingerprint(engine)
    for _ in range(25):
        runtime.run_cognitive_tick()
    assert _neuron_fingerprint(engine) == before


def test_tick_thoughts_stay_out_of_the_engine_the_report_reads():
    """'cosa hai appreso' renders InternalThoughtEngine.thoughts."""
    engine = _engine()
    runtime, _ = _runtime(engine)
    memory = SimpleNamespace(retrieve=lambda *a, **k: [])
    reported = InternalThoughtEngine(memory)
    runtime._thought_engine = reported
    runtime._memory_ref = memory
    runtime._curiosity_ref = SimpleNamespace(
        knowledge_gaps=[{"gap": "something"}], curiosity_score=0.9,
    )
    for _ in range(5):
        runtime.run_cognitive_tick()
    assert reported.thoughts == []
    assert any("Knowledge gap" in t.content for t in runtime.awake_thoughts)


def test_tick_publishes_on_the_event_bus():
    engine = _engine()
    runtime, _ = _runtime(engine)
    seen = []
    runtime._event_bus_ref = SimpleNamespace(
        publish=lambda event_type, data, source=None, priority=None: seen.append((event_type, data)),
    )
    runtime.run_cognitive_tick()
    assert seen and seen[0][0] == "cognitive.tick"
    assert seen[0][1]["activated"] > 0


def test_message_outbox_stays_bounded():
    bus = NeuralMessageBus(max_queue=20)
    for i in range(500):
        bus.send("a", "b", "activation", 0.5)
    assert len(bus._outbox) <= 20
    assert bus.get_stats()["total_sent"] == 500


def test_tick_keeps_a_bounded_thought_stream():
    engine = _engine()
    runtime, _ = _runtime(engine)
    for _ in range(runtime.awake_thoughts.maxlen + 10):
        runtime.run_cognitive_tick()
    assert len(runtime.awake_thoughts) == runtime.awake_thoughts.maxlen


# ── typed population ────────────────────────────────────────────────────────

def test_fresh_engine_reaches_one_full_typed_set():
    engine = CognitiveEngine(n_neurons=20, n_dims=32, embedding_mode="legacy")
    report = engine.ensure_typed_population()
    census = {}
    for n in engine.neurons.values():
        census[n.specialization] = census.get(n.specialization, 0) + 1
    assert len(engine.neurons) >= MINIMUM_NEURONS == 36
    assert report["locked"] == 36
    assert set(census) == set(NEURON_TYPES)
    assert all(census[t] == TYPED_NEURONS_PER_TYPE for t in NEURON_TYPES)


def test_population_is_idempotent():
    engine = _engine(20)
    engine.ensure_typed_population()
    count = len(engine.neurons)
    assert engine.ensure_typed_population()["added"] == 0
    assert len(engine.neurons) == count


def test_used_neurons_keep_their_history_and_new_ones_are_added():
    engine = _engine(16)
    for n in engine.neurons.values():
        n.activation_count = 5
        n.specialization = "memory"
    engine.ensure_typed_population()
    assert len(engine.neurons) == 16 + 32
    assert sum(1 for n in engine.neurons.values() if n.specialization == "memory") == 16


def test_seeded_type_does_not_churn():
    engine = _engine(20)
    engine.ensure_typed_population()
    locked = [n for n in engine.neurons.values() if n.type_locked]
    types = {n.id: n.specialization for n in locked}
    for n in locked:
        n.specialization = "language"
        n.local_memory.record_activation(0.9, context="x")
        n.update_specialization()
    assert {n.id: n.specialization for n in locked} == types


def test_unlocked_neuron_can_still_specialise():
    neuron = Neuron.create(16, seed=("free", 1))
    neuron.specialization = "reasoning"
    assert neuron.specialization == "reasoning"


def test_seeded_state_is_deterministic():
    def states():
        engine = _engine(0)
        engine.ensure_typed_population()
        return [(n.specialization, n.internal_state.tobytes(), n.weight,
                 sorted(c.weight for c in n.connections))
                for n in engine.neurons.values()]
    assert states() == states()


def test_pruning_keeps_the_seeded_neurons():
    engine = _engine(20)
    engine.ensure_typed_population()
    for n in engine.neurons.values():
        n.creation_time = 0
    extra = [Neuron.create(engine.n_dims, seed=("extra", i)) for i in range(6)]
    for n in extra:
        n.creation_time = 0
        engine.neurons[n.id] = n
    removed = engine.prune_weak_neurons(threshold=1.0)
    assert removed == 6
    census = [n.specialization for n in engine.neurons.values()]
    assert all(census.count(t) == TYPED_NEURONS_PER_TYPE for t in NEURON_TYPES)


def test_activated_count_follows_the_types():
    engine = _engine(20)
    engine.ensure_typed_population()
    assert len(engine._select_neurons(engine.embed_text("qualcosa"))) == len(NEURON_TYPES)


# ── plasticity ──────────────────────────────────────────────────────────────

def test_decay_applies_the_declared_factor():
    engine = _engine()
    weights = {id(c): c.weight for n in engine.neurons.values() for c in n.connections}
    report = engine.decay_connections()
    for n in engine.neurons.values():
        for c in n.connections:
            assert c.weight == pytest.approx(weights[id(c)] * 0.998)
    assert report["connections"] == len(weights)
    assert report["mean_weight_after"] < report["mean_weight_before"]


def test_evolution_cycle_decays_with_empty_memory():
    engine = _engine()
    runtime = CognitiveRuntime()
    runtime._engine_ref = engine
    runtime._meta_ref = _meta()
    runtime._evaluator_ref = SimpleNamespace(error_history=[], doubt_history=[])
    for attr in ("_concept_formation", "_reality_alignment", "_neural_plasticity", "_neural_specialization"):
        setattr(runtime, attr, None)
    before = sum(c.weight for n in engine.neurons.values() for c in n.connections)
    runtime._run_evolution_sync()
    after = sum(c.weight for n in engine.neurons.values() for c in n.connections)
    assert after == pytest.approx(before * 0.998)
    assert runtime.last_plasticity["connections"] > 0


def _meta():
    from core.meta_network import MetaNetwork
    return MetaNetwork()


def test_change_score_reads_the_real_budget():
    from core.budget_manager import BudgetManager
    engine = _engine()
    runtime = CognitiveRuntime()
    runtime._engine_ref = engine
    runtime._meta_ref = _meta()
    runtime._evaluator_ref = SimpleNamespace(error_history=[], doubt_history=[])
    for attr in ("_concept_formation", "_reality_alignment", "_neural_plasticity", "_neural_specialization"):
        setattr(runtime, attr, None)
    budget = BudgetManager()
    budget.available = 0.25
    runtime.bind_evolution_inputs(lambda: {}, budget=budget)
    runtime._run_evolution_sync()
    assert runtime.last_change["budget"] == 0.25
    assert runtime.last_change["threshold"] == 0.15


# ── confidence ──────────────────────────────────────────────────────────────

def test_confidence_is_never_below_the_floor():
    worst = dynamic_confidence(
        extraction_confidence=0.0, consistency_score=0.0, conflict_count=9,
        source_reliability_value=0.0, age_seconds=10 ** 12,
    )
    assert worst == CONFIDENCE_FLOOR == 0.1


def test_confidence_never_reaches_one():
    best = dynamic_confidence(
        extraction_confidence=1.0, independent_sources=10, source_reliability_value=1.0,
    )
    assert best == CONFIDENCE_CAP == 0.999


def test_confidence_inside_the_bounds_is_unchanged():
    value = dynamic_confidence(
        extraction_confidence=0.8, independent_sources=2, source_reliability_value=0.9,
    )
    assert value == pytest.approx(0.85 * (0.9 * 0.8 * 0.8) + 0.15)


# ── coherence ───────────────────────────────────────────────────────────────

def test_evolution_computes_coherence_from_inputs():
    runtime = CognitiveRuntime()
    runtime._coherence_ref = CoherenceEngine()
    runtime._coherence_inputs = lambda: {
        "knowledge_consistency": 0.9,
        "identity_stability": 0.8,
        "contradictions_unresolved": 2,
        "recent_decisions": [{"score": 0.5}, {"score": 0.5}],
    }
    runtime._update_coherence()
    value = runtime._coherence_ref.coherence.coherence
    assert value == pytest.approx(0.9 * 0.3 + 0.8 * 0.25 + 1.0 * 0.2 - 0.3 * 0.25)
    assert len(runtime._coherence_ref.history) == 1


def test_the_evolution_cycle_reaches_coherence():
    engine = _engine()
    runtime = CognitiveRuntime()
    runtime._engine_ref = engine
    runtime._meta_ref = _meta()
    runtime._evaluator_ref = SimpleNamespace(error_history=[], doubt_history=[])
    for attr in ("_concept_formation", "_reality_alignment", "_neural_plasticity", "_neural_specialization"):
        setattr(runtime, attr, None)
    runtime._coherence_ref = CoherenceEngine()
    runtime.bind_evolution_inputs(lambda: {
        "knowledge_consistency": 0.5, "identity_stability": 0.5,
        "contradictions_unresolved": 0, "recent_decisions": [],
    })
    runtime._run_evolution_sync()
    assert len(runtime._coherence_ref.history) == 1


# ── biases ──────────────────────────────────────────────────────────────────

SEVEN = {"confirmation", "availability", "anchoring", "overconfidence",
         "recency", "frequency", "similarity"}


def test_exactly_seven_detectors_are_declared():
    assert set(BIAS_DETECTORS) == SEVEN


def test_no_signal_is_reported_as_not_evaluated():
    monitor = MetaCognitiveMonitor()
    assert monitor.assess_interaction({}) == []
    assert set(monitor.last_assessment) == SEVEN
    assert all(v["evaluated"] is False and v["score"] is None
               for v in monitor.last_assessment.values())


@pytest.mark.parametrize("kind,signals", [
    ("overconfidence", {"reasoning_confidence": 0.95, "similarities": [0.5], "confidences": [0.2]}),
    ("availability", {"sources": ["a", "a", "a", "a", "b"]}),
    ("anchoring", {"similarities": [0.9, 0.4]}),
    ("recency", {"newest_share": 1.0, "memory_size": 20, "similarities": [0.5, 0.5, 0.5]}),
    ("frequency", {"repeat_share": 0.6, "history_size": 10}),
    ("similarity", {"similarities": [0.1, 0.2]}),
    ("confirmation", {"pairwise_mean": 0.95, "similarities": [0.5, 0.5, 0.5],
                      "confidences": [0.8, 0.8, 0.8]}),
])
def test_each_detector_fires_on_its_own_signal(kind, signals):
    monitor = MetaCognitiveMonitor()
    fired = {d.bias_type for d in monitor.assess_interaction(signals)}
    assert kind in fired


@pytest.mark.parametrize("kind,signals", [
    ("overconfidence", {"reasoning_confidence": 0.5, "similarities": [0.5, 0.5, 0.5],
                        "confidences": [0.8, 0.8, 0.8]}),
    ("availability", {"sources": ["a", "b", "c"]}),
    ("anchoring", {"similarities": [0.6, 0.55]}),
    ("recency", {"newest_share": 0.3, "memory_size": 20, "similarities": [0.5, 0.5, 0.5]}),
    ("frequency", {"repeat_share": 0.1, "history_size": 10}),
    ("similarity", {"similarities": [0.7, 0.8]}),
    ("confirmation", {"pairwise_mean": 0.4, "similarities": [0.5, 0.5, 0.5],
                      "confidences": [0.8, 0.8, 0.8]}),
])
def test_each_detector_stays_quiet_otherwise(kind, signals):
    monitor = MetaCognitiveMonitor()
    fired = {d.bias_type for d in monitor.assess_interaction(signals)}
    assert kind not in fired
    assert monitor.last_assessment[kind]["evaluated"] is True


def test_orchestrator_feeds_the_monitor_and_memory():
    from core.evolutionary_memory import EvolutionaryMemory

    def embed(text):
        return np.ones(16) / 4.0
    orchestrator = InteractionOrchestrator(embed_fn=embed)
    slots = []
    orchestrator.bind_stores(lambda: {
        "cmc": SimpleNamespace(working_set=lambda content, **k: slots.append(content)),
    })
    monitor = MetaCognitiveMonitor()
    exp = orchestrator.create_experience("Domanda di prova?")
    orchestrator.process(exp, memory=EvolutionaryMemory(), meta_cognition=monitor)
    assert slots == ["Domanda di prova?"]
    assert monitor.assessments == 1
    assert {o.metric for o in monitor.observations} >= {"memory_relevance", "novelty"}
    assert monitor.biases == []


# ── reasoning ───────────────────────────────────────────────────────────────

def test_transitive_chain_on_extracted_edges_only(monkeypatch):
    import core.evidence_census as census

    edges = {
        "ab": SimpleNamespace(source_id="a", target_id="b", relation_type="part_of", confidence=0.9),
        "bc": SimpleNamespace(source_id="b", target_id="c", relation_type="part_of", confidence=0.8),
        "bd": SimpleNamespace(source_id="b", target_id="d", relation_type="part_of", confidence=0.8, fake=True),
        "be": SimpleNamespace(source_id="b", target_id="e", relation_type="associated_with", confidence=0.8),
    }
    labels = {x: SimpleNamespace(id=x, label=x.upper()) for x in "abcde"}
    kg = SimpleNamespace(
        nodes=labels,
        search=lambda emb, top_k=8: [labels["a"]],
        get_edges=lambda nid: [e for e in edges.values() if e.source_id == nid],
    )
    monkeypatch.setattr(
        census, "edge_evidence_class",
        lambda edge: ("generated", "x") if getattr(edge, "fake", False) else ("extracted", "y"),
    )
    inferences = ReasoningEngine()._transitive_reasoning(kg, np.zeros(4))
    assert [i.conclusion for i in inferences] == ["A part_of C"]
    assert inferences[0].reasoning_type == ReasoningType.TRANSITIVE.value
    assert inferences[0].premises == ["A part_of B", "B part_of C"]
    assert inferences[0].confidence == pytest.approx(0.9 * 0.8 * 0.7)


def test_transitive_inference_cannot_pick_the_conclusion():
    source = inspect.getsource(ReasoningEngine.reason)
    selection = source.split("top = self._select_diverse")[0]
    assert "_transitive_reasoning" not in selection


def test_capabilities_say_what_is_limited():
    report = ReasoningEngine().capabilities()
    assert report["causal"]["status"] == "limited"
    assert report["temporal"]["status"] == "limited"
    assert report["transitive"]["status"].startswith("live")


# ── what-if ─────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("text", [
    "Cosa succederebbe se il sole sparisse?",
    "che accadrebbe se piovesse?",
    "E se Roma non esistesse?",
    "Supponiamo che Python sia lento.",
    "What if the sun disappeared?",
])
def test_what_if_is_recognised(text):
    assert is_what_if(text)


@pytest.mark.parametrize("text", [
    "cos'è il Python?", "Chi ha dipinto la Gioconda?", "E Roma?", "Non so se sia vero.",
])
def test_ordinary_questions_are_not_what_if(text):
    assert not is_what_if(text)


def test_what_if_reaches_both_simulators():
    from core.evolutionary_memory import EvolutionaryMemory
    from core.simulation_engine import SimulationEngine
    from core.simulation_module import SimulationModule

    def embed(text):
        return np.ones(16) / 4.0
    memory = EvolutionaryMemory()
    module = SimulationModule(memory, embed_fn=embed)
    engine = SimulationEngine(embed_fn=embed)
    orchestrator = InteractionOrchestrator(embed_fn=embed)
    orchestrator.bind_stores(lambda: {"simulation_engine": engine})

    plain = orchestrator.create_experience("cos'è il Python?")
    orchestrator.process(plain, memory=memory, simulation=module)
    assert module.total_simulations == 0 and engine.results == []

    exp = orchestrator.create_experience("Cosa succederebbe se Python sparisse?")
    result, _ = orchestrator.process(exp, memory=memory, simulation=module)
    assert module.total_simulations == 1
    assert len(engine.results) == 1
    assert "simulation" in result


# ── formal state ────────────────────────────────────────────────────────────

def test_formal_state_declares_all_nine_components():
    import core.formal_state as fs
    source = inspect.getsource(fs.build_formal_state)
    for symbol in ("O", "G", "M", "D", "F", "A", "C", "I", "GW"):
        assert re.search(rf'"{symbol}": _component', source), symbol
    assert "aeon_core" in fs._FORMAL_NOTE


# ── new concepts ────────────────────────────────────────────────────────────

def _evolving_runtime(memory, concepts):
    engine = _engine()
    runtime = CognitiveRuntime()
    runtime._engine_ref = engine
    runtime._meta_ref = _meta()
    runtime._evaluator_ref = SimpleNamespace(error_history=[], doubt_history=[])
    runtime._memory_ref = memory
    runtime._concept_formation = concepts
    for attr in ("_reality_alignment", "_neural_plasticity", "_neural_specialization"):
        setattr(runtime, attr, None)
    return runtime


def test_evolution_forms_concepts_only_from_memory_content():
    from core.concept_formation_engine import ConceptFormationEngine
    from core.evolutionary_memory import EvolutionaryMemory, KnowledgeItem

    def embed(text):
        return np.ones(16) / 4.0
    empty = _evolving_runtime(EvolutionaryMemory(), ConceptFormationEngine(embed_fn=embed))
    for _ in range(6):
        empty._run_evolution_sync()
    assert empty._concept_formation.concepts == {}

    memory = EvolutionaryMemory()
    vector = np.ones(16) / 4.0
    memory.consolidated.add(KnowledgeItem(
        id="i1", content="Il Sole e' una stella.", embedding=vector, confidence=0.8,
        creation_time=1.0, last_access=1.0, access_count=0, source="test",
    ))
    full = _evolving_runtime(memory, ConceptFormationEngine(embed_fn=embed))
    for _ in range(6):
        full._run_evolution_sync()
    assert full._concept_formation.concepts
