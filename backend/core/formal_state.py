"""S(t) = (O, G, M, D, F, A, C, I, GW), read from the live objects.

Read-only: this builds a report and changes nothing. The mapping from each
symbol of the formal model to a runtime object is declared in the report, and so
is every place where the runtime holds less than the formula says. Each
component carries a digest of its value, so comparing two calls shows which
components an interaction actually changed.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, List

import numpy as np

_FORMAL_NOTE = (
    "S(t+1) = P30 o ... o P1 is the protocol of the aeon_core package. That package "
    "is not on the live answer path: the live path is backend/core. Only its ethics "
    "and import_engine modules are imported at runtime."
)


def _digest(value: Any) -> str:
    text = json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _component(symbol: str, source: str, status: str, value: Dict[str, Any],
               fingerprint: Any = None) -> Dict[str, Any]:
    return {
        "symbol": symbol,
        "source": source,
        "status": status,
        "value": value,
        "digest": _digest(value if fingerprint is None else fingerprint),
    }


def build_formal_state(sm: Any) -> Dict[str, Any]:
    engine = sm.engine
    neurons = list(engine.neurons.values())
    states = [np.asarray(n.internal_state) for n in neurons]
    dims = int(states[0].shape[0]) if states else 0
    activations = [round(float(n.activity_level), 6) for n in neurons]
    counts = [int(n.activation_count) for n in neurons]

    kg = sm.knowledge_graph
    cmc = sm.cmc
    episodic = sm.episodic_memory
    memory = sm.memory
    procedures = sm.procedural_memory

    memory_value = {
        "working": len(cmc.working_list()),
        "semantic_graph_nodes": len(kg.nodes),
        "episodic": int(episodic.count()),
        "procedural": len(getattr(procedures, "procedures", {}) or {}),
        "semantic_memory_concepts": len(getattr(getattr(sm, "semantic_graph", None), "concepts", {}) or {}),
        "semantic_memory_relations": len(getattr(getattr(sm, "semantic_graph", None), "relations", []) or []),
        "evolutionary_ephemeral": len(memory.ephemeral.get_all()),
        "evolutionary_consolidated": len(memory.consolidated.get_all()),
    }
    drives = dict(sm.motivation.drives)
    errors = list(sm.evaluator.error_history)
    progress = sm.progression.get_state().get("current") or {}
    coherence = sm.coherence_engine.get_state()
    identity = sm.identity.get_identity()
    workspace = sm.global_workspace.get_state()

    components: Dict[str, Dict[str, Any]] = {
        "O": _component(
            "O(t), cognitive objects", "engine.neurons[].internal_state", "live",
            {"shape": [len(neurons), dims]},
            fingerprint=[np.round(s, 6).tolist() for s in states],
        ),
        "G": _component(
            "G(t), knowledge graph", "knowledge_graph", "live",
            {"nodes": len(kg.nodes), "edges": len(kg.edges)},
        ),
        "M": _component(
            "M(t), memory", "cmc working memory, knowledge_graph, episodic_memory, "
            "procedural_memory, evolutionary memory", "live",
            memory_value,
        ),
        "D": _component(
            "D(t), drives", "motivation.drives", "partial: the model has 6 named drives, "
            "the runtime has the ones listed",
            {"drives": {k: round(float(v), 6) for k, v in drives.items()}},
        ),
        "F": _component(
            "F(t), fitness", "progression.current", "partial: the model has 7 weighted dimensions, "
            "the runtime tracks the ones listed",
            {"progression": progress, "errors_recorded": len(errors)},
        ),
        "A": _component(
            "A(t), activations", "engine.neurons[].activity_level, activation_count", "live",
            {"neurons": len(neurons), "mean_activity": round(float(np.mean(activations)), 6) if activations else 0.0,
             "total_activations": int(sum(counts))},
            fingerprint=[activations, counts],
        ),
        "C": _component(
            "C(t), coherence", "coherence_engine, computed in the evolution cycle", "live",
            {k: coherence[k] for k in (
                "coherence", "knowledge_consistency", "identity_stability_factor",
                "contradictions_unresolved", "decision_coherence")},
        ),
        "I": _component(
            "I(t), identity", "identity.get_identity()", "live",
            {"stability": identity.get("stability"), "fields": sorted(identity.keys())},
            # age_seconds moves on its own, so it stays out of the fingerprint.
            fingerprint={k: v for k, v in identity.items() if k != "age_seconds"},
        ),
        "GW": _component(
            "GW(t), global workspace", "global_workspace", "live, not fed by the answer path",
            workspace if isinstance(workspace, dict) else {"state": str(workspace)},
        ),
    }

    runtime = sm.runtime
    types: Dict[str, int] = {}
    for neuron in neurons:
        types[neuron.specialization] = types.get(neuron.specialization, 0) + 1
    locked = sum(1 for n in neurons if n.type_locked)
    thoughts: List[Dict[str, Any]] = [t.to_dict() for t in list(runtime.awake_thoughts)[-5:]]
    return {
        "formula": "S(t) = (O, G, M, D, F, A, C, I, GW)",
        "components": components,
        "transition": (sm.formal_protocol.get_state()
                       if getattr(sm, "formal_protocol", None) is not None else None),
        "digest": _digest({k: v["digest"] for k, v in components.items()}),
        "runtime": {
            "cognitive_ticks": runtime.cognitive_ticks,
            "cycle_count": runtime.state.cycle_count,
            "sleep_mode": runtime.state.sleep_mode.value,
            "internal_thoughts": runtime.state.total_internal_thoughts,
            "recent_thoughts": thoughts,
            "bus": sm.message_bus.get_stats(),
            "last_plasticity": runtime.last_plasticity,
            "change_score": runtime.last_change,
            "neuron_types": types,
            "type_locked_neurons": locked,
        },
        "simulations": {
            "module_total": int(sm.simulation.total_simulations),
            "engine_total": len(sm.simulation_engine.results),
        },
        "evolution_protocol": _FORMAL_NOTE,
    }
