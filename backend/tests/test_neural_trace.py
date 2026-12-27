"""Read-only neural trace of the live substrate.

Proves the observability added for a single question:
  * which neurons activate (read-only selection, no learning),
  * which functional networks have emerged,
  * which populations exist,
  * which messages travel on the neural bus.

Everything here is additive and side-effect free: the trace never trains,
mutates or persists.  The HTTP test exercises the same trace through
``GET /api/v1/network/trace``.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

import main
from core.auth import create_token
from core.cognitive_engine import CognitiveEngine
from core.neural_message_bus import NeuralMessageBus
from core.neural_plasticity import NeuralPlasticityEngine
from core.neural_population_engine import NeuralPopulationEngine
from core.neural_specialization import NeuralSpecializationEngine
from core.neural_trace import (
    activated_neurons,
    build_neural_trace,
    message_bus_report,
    population_report,
)


def _legacy_engine() -> CognitiveEngine:
    # legacy embedding mode = deterministic 64-dim hashing, no model load.
    return CognitiveEngine(n_neurons=20, n_dims=64, embedding_mode="legacy")


def test_trace_reports_neurons_and_activations():
    engine = _legacy_engine()
    trace = build_neural_trace(engine=engine, question="cos'e' il Python?")

    assert trace["question"] == "cos'e' il Python?"
    assert trace["neurons"]["total"] == 20
    assert set(trace["neurons"]["specializations"]) == {"general"}

    activated = trace["activated_neurons"]
    assert 1 <= len(activated) <= 6
    for neuron in activated:
        assert neuron["id"]
        assert neuron["specialization"]


def test_activation_selection_does_not_learn():
    engine = _legacy_engine()
    before = {nid: n.activation_count for nid, n in engine.neurons.items()}

    activated_neurons(engine, "cos'e' il Python?")
    activated_neurons(engine, "cos'e' il Python?")

    after = {nid: n.activation_count for nid, n in engine.neurons.items()}
    assert before == after, "read-only trace must not mutate neuron activity"


def test_functional_networks_are_reported():
    engine = _legacy_engine()
    spec = NeuralSpecializationEngine(n_dims=engine.n_dims)
    ids = list(engine.neurons.keys())[:3]
    formed = spec.form_or_update_network("net_attention", "attention", ids, engine.neurons)
    assert formed == "net_attention"

    trace = build_neural_trace(engine=engine, specialization=spec,
                               question="qualcosa")
    networks = trace["functional_networks"]["networks"]
    assert trace["functional_networks"]["total"] == 1
    assert networks[0]["name"] == "net_attention"
    assert networks[0]["specialization"] == "attention"
    assert networks[0]["neuron_count"] == 3


def test_message_bus_reports_stats_and_recent_messages():
    engine = _legacy_engine()
    bus = NeuralMessageBus()
    ids = list(engine.neurons.keys())[:2]
    for nid in ids:
        bus.register_neuron(nid)
    bus.send(ids[0], ids[1], "activation", 0.8, concept="acqua")
    bus.send(ids[1], ids[0], "activation", 0.6, concept="fuoco")

    report = message_bus_report(bus)
    assert report["stats"]["total_sent"] == 2
    assert report["stats"]["registered_neurons"] == 2
    assert len(report["recent_messages"]) == 2
    assert report["recent_messages"][0]["concept"] == "acqua"
    assert report["recent_messages"][0]["type"] == "activation"


def test_population_report():
    engine = _legacy_engine()
    population = NeuralPopulationEngine()
    ids = list(engine.neurons.keys())[:3]
    assert population.create_population(ids, "pop_a", "memory") is not None

    report = population_report(population)
    assert report["total_populations"] == 1
    assert report["populations"][0]["specialization"] == "memory"


def test_trace_is_a_snapshot_when_no_question():
    engine = _legacy_engine()
    trace = build_neural_trace(engine=engine)
    assert trace["activated_neurons"] == []
    assert trace["neurons"]["total"] == 20


def test_plasticity_state_is_included_when_provided():
    engine = _legacy_engine()
    trace = build_neural_trace(engine=engine, plasticity=NeuralPlasticityEngine())
    assert "plasticity" in trace
    assert "metrics" in trace["plasticity"]


def test_network_trace_endpoint():
    token = create_token("admin_trace", "poweruser")
    with TestClient(main.app) as c:
        resp = c.get(
            "/api/v1/network/trace",
            params={"q": "cos'e' il Python?"},
            headers={"Authorization": f"Bearer {token}"},
        )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["question"] == "cos'e' il Python?"
    assert body["neurons"]["total"] >= 1
    assert "functional_networks" in body
    assert "populations" in body
    assert "message_bus" in body
