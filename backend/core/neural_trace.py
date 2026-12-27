"""Read-only observability of AEON's live neural substrate.

This module never trains, mutates or persists anything.  It *reads* the live
neural components — the ``CognitiveEngine`` neurons, the functional-network
registry (``NeuralSpecializationEngine``), the ``NeuralPopulationEngine`` and the
``NeuralMessageBus`` — and renders a single structured trace so an operator can
see, for one question, which neurons activate, which functional networks have
emerged and which messages are travelling on the neural bus.

The trace is additive and safe to call on a running process: no learning step is
triggered (neuron selection is read-only) and no state is written back.
"""

from __future__ import annotations

from typing import Any, Dict, List

DEFAULT_TOP_K = 6


def _neuron_snapshot(neuron: Any) -> Dict[str, Any]:
    return {
        "id": getattr(neuron, "id", ""),
        "specialization": getattr(neuron, "specialization", "general") or "general",
        "activation_count": int(getattr(neuron, "activation_count", 0)),
        "confidence": round(float(getattr(neuron, "confidence", 0.0)), 3),
        "weight": round(float(getattr(neuron, "weight", 0.0)), 3),
        "connections": len(getattr(neuron, "connections", []) or []),
    }


def specialization_census(engine: Any) -> Dict[str, int]:
    """Number of neurons per specialization, from the current substrate."""
    census: Dict[str, int] = {}
    for neuron in getattr(engine, "neurons", {}).values():
        spec = getattr(neuron, "specialization", "general") or "general"
        census[spec] = census.get(spec, 0) + 1
    return census


def activated_neurons(engine: Any, question: str,
                      top_k: int = DEFAULT_TOP_K) -> List[Dict[str, Any]]:
    """Neurons the engine selects for ``question`` — read-only, no learning.

    Uses the engine's own read-only neuron selection (``_select_neurons``); it
    never calls ``process_question`` and therefore never mutates the substrate.
    """
    if engine is None or not question:
        return []
    if not engine.dimension_status()["coherent"]:
        return []
    embedding = engine.embed_text(question)
    selected = engine._select_neurons(embedding, top_k=top_k)
    return [
        _neuron_snapshot(engine.neurons[nid])
        for nid in selected
        if nid in getattr(engine, "neurons", {})
    ]


def functional_networks_report(specialization: Any) -> Dict[str, Any]:
    """Emergent functional networks and their specialization census."""
    if specialization is None:
        return {"total": 0, "networks": [], "specializations": {}}
    networks = [fn.to_dict() for fn in specialization.functional_networks.values()]
    metrics = specialization.get_emergence_metrics()
    return {
        "total": len(networks),
        "networks": networks,
        "specializations": metrics.get("specializations", {}),
    }


def population_report(population: Any) -> Dict[str, Any]:
    if population is None:
        return {"total_populations": 0, "populations": []}
    return population.get_state()


def message_bus_report(message_bus: Any, limit: int = 20) -> Dict[str, Any]:
    if message_bus is None:
        return {"stats": {}, "recent_messages": []}
    history = message_bus.recent(limit)
    return {
        "stats": message_bus.get_stats(),
        "recent_messages": [
            {
                "sender": m.sender_id,
                "receiver": m.receiver_id,
                "type": m.message_type,
                "strength": round(float(m.strength), 4),
                "concept": m.concept,
            }
            for m in history
        ],
    }


def build_neural_trace(engine: Any = None,
                       specialization: Any = None,
                       plasticity: Any = None,
                       population: Any = None,
                       message_bus: Any = None,
                       question: str = "") -> Dict[str, Any]:
    """Assemble a read-only neural trace for one question (or a snapshot)."""
    neurons = getattr(engine, "neurons", {}) if engine is not None else {}
    trace: Dict[str, Any] = {
        "question": question,
        "neurons": {
            "total": len(neurons),
            "specializations": specialization_census(engine) if engine else {},
        },
        "activated_neurons": activated_neurons(engine, question) if engine else [],
        "functional_networks": functional_networks_report(specialization),
        "populations": population_report(population),
        "message_bus": message_bus_report(message_bus),
    }
    if plasticity is not None:
        trace["plasticity"] = plasticity.get_state()
    return trace
