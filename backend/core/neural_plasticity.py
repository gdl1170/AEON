from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import numpy as np


@dataclass
class PlasticityMetrics:
    global_plasticity: float = 0.5
    global_coherence: float = 0.7
    emergence_rate: float = 0.0
    specialization_index: float = 0.0
    connection_density: float = 0.0
    avg_synaptic_weight: float = 0.5
    pruning_rate: float = 0.0
    creation_rate: float = 0.0
    last_plasticity_update: float = 0.0

    def to_dict(self) -> Dict:
        return {
            "global_plasticity": round(self.global_plasticity, 3),
            "global_coherence": round(self.global_coherence, 3),
            "emergence_rate": round(self.emergence_rate, 3),
            "specialization_index": round(self.specialization_index, 3),
            "connection_density": round(self.connection_density, 3),
            "avg_synaptic_weight": round(self.avg_synaptic_weight, 3),
            "pruning_rate": round(self.pruning_rate, 3),
            "creation_rate": round(self.creation_rate, 3),
        }


class NeuralPlasticityEngine:
    def __init__(self, learning_rate: float = 0.05,
                 decay_rate: float = 0.01,
                 pruning_threshold: float = 0.15) -> None:
        self.learning_rate = learning_rate
        self.decay_rate = decay_rate
        self.pruning_threshold = pruning_threshold
        self.metrics = PlasticityMetrics()
        self._plasticity_events: List[Dict] = []
        self._total_strengthened: int = 0
        self._total_weakened: int = 0
        self._total_connections_created: int = 0
        self._total_connections_pruned: int = 0

    def adapt_synapses(self, neurons: Dict) -> int:
        changes = 0
        total_weight = 0.0
        total_conns = 0

        for nid, neuron in neurons.items():
            if not hasattr(neuron, 'connections') or not neuron.connections:
                continue

            for conn in neuron.connections:
                total_weight += conn.weight
                total_conns += 1
                if hasattr(neuron, 'last_activation') and hasattr(neuron, 'activation_count'):
                    if neuron.activation_count > 0:
                        recency = np.exp(-(time.time() - neuron.last_activation) / 3600.0)
                        if recency > 0.5 and conn.reliability > 0.3:
                            self._strengthen(conn, neuron)
                            changes += 1
                        elif recency < 0.1 and conn.utilization < 2:
                            self._weaken(conn)
                            changes += 1

        if total_conns > 0:
            self.metrics.avg_synaptic_weight = total_weight / total_conns
        self.metrics.last_plasticity_update = time.time()
        return changes

    def _strengthen(self, conn, neuron) -> None:
        delta = self.learning_rate * (1.0 + conn.reliability * 0.5)
        conn.strengthen(delta)
        self._total_strengthened += 1

    def _weaken(self, conn) -> None:
        conn.weaken(self.decay_rate)
        self._total_weakened += 1

    def create_connections(self, neurons: Dict, utility_fn=None) -> int:
        created = 0
        nids = list(neurons.keys())
        if len(nids) < 2:
            return 0

        for nid in nids:
            neuron = neurons.get(nid)
            if not neuron or not hasattr(neuron, 'connections'):
                continue

            existing_targets = {c.target_id for c in neuron.connections}
            candidates = [t for t in nids if t != nid and t not in existing_targets]
            if not candidates:
                continue

            for target in candidates[:2]:
                target_neuron = neurons.get(target)
                if not target_neuron or not hasattr(target_neuron, 'internal_state'):
                    continue
                sim = float(np.dot(neuron.internal_state, target_neuron.internal_state) / (
                    np.linalg.norm(neuron.internal_state) * np.linalg.norm(target_neuron.internal_state) + 1e-8
                ))
                if sim > 0.5:
                    weight = max(0.3, sim * 0.8)
                    neuron.add_connection(target, weight)
                    created += 1
                    self._total_connections_created += 1

        self.metrics.creation_rate = created / max(len(nids), 1)
        return created

    def prune_connections(self, neurons: Dict) -> int:
        pruned = 0
        for nid, neuron in neurons.items():
            if not hasattr(neuron, 'connections'):
                continue
            before = len(neuron.connections)
            neuron.connections = [
                c for c in neuron.connections
                if c.utility() > self.pruning_threshold
                   and c.reliability > 0.1
            ]
            pruned += before - len(neuron.connections)

        self._total_connections_pruned += pruned
        self.metrics.pruning_rate = pruned / max(len(neurons), 1)
        return pruned

    def compute_metrics(self, neurons: Dict,
                         specializations: Dict[str, str]) -> PlasticityMetrics:
        total = len(neurons)
        if total == 0:
            return self.metrics

        specs = set(specializations.values()) if specializations else set()
        self.metrics.specialization_index = len(specs) / max(len(FUNCTIONAL_TYPES), 1)

        total_conns = sum(len(n.connections) for n in neurons.values()
                          if hasattr(n, 'connections'))
        max_possible = total * (total - 1)
        self.metrics.connection_density = total_conns / max(max_possible, 1)

        states = [n.internal_state for n in neurons.values()
                  if hasattr(n, 'internal_state')]
        if len(states) > 1:
            mean_s = np.mean(states, axis=0)
            norm = np.linalg.norm(mean_s)
            if norm > 0:
                sims = [
                    float(np.dot(s, mean_s) / (np.linalg.norm(s) * norm + 1e-8))
                    for s in states
                ]
                self.metrics.global_coherence = float(np.mean(sims))

        total_events = self._total_strengthened + self._total_weakened
        self.metrics.global_plasticity = min(1.0, total_events / (total * 10 + 1))
        self.metrics.emergence_rate = self.metrics.specialization_index * self.metrics.global_coherence

        return self.metrics

    def get_state(self) -> Dict:
        return {
            "metrics": self.metrics.to_dict(),
            "total_strengthened": self._total_strengthened,
            "total_weakened": self._total_weakened,
            "total_created": self._total_connections_created,
            "total_pruned": self._total_connections_pruned,
            "learning_rate": self.learning_rate,
            "decay_rate": self.decay_rate,
            "pruning_threshold": self.pruning_threshold,
            "recent_events": self._plasticity_events[-10:],
        }


FUNCTIONAL_TYPES = [
    "memory", "concept", "language", "reasoning",
    "simulation", "self", "attention", "motor",
]
