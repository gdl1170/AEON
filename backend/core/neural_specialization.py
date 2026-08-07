from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

import numpy as np


@dataclass
class FunctionalNetwork:
    name: str
    neuron_ids: List[str]
    specialization: str
    coherence: float
    emergence_time: float
    last_active: float
    activation_count: int
    avg_utility: float

    def to_dict(self) -> Dict:
        return {
            "name": self.name,
            "neuron_count": len(self.neuron_ids),
            "specialization": self.specialization,
            "coherence": round(self.coherence, 3),
            "activation_count": self.activation_count,
            "avg_utility": round(self.avg_utility, 3),
            "age": round(time.time() - self.emergence_time, 1),
        }


FUNCTIONAL_TYPES = [
    "memory", "concept", "language", "reasoning",
    "simulation", "self", "attention", "motor",
]


class NeuralSpecializationEngine:
    def __init__(self, n_dims: int = 64) -> None:
        self.functional_networks: Dict[str, FunctionalNetwork] = {}
        self.n_dims = n_dims
        self._specialization_history: List[Dict] = []

    def analyze_neuron(self, nid: str, internal_state: np.ndarray,
                       connections: List, activation_count: int,
                       confidence: float, activity_level: float) -> str:
        current_spec = self._classify_by_pattern(internal_state, connections,
                                                   activation_count, confidence,
                                                   activity_level)
        return current_spec

    def _classify_by_pattern(self, state: np.ndarray, connections: List,
                               activation_count: int, confidence: float,
                               activity_level: float) -> str:
        if activation_count < 1:
            return "general"
        conn_density = len(connections) if connections else 0

        # memory: high recall (many connections + many activations)
        if conn_density > 10 and activation_count > 20:
            return "memory"

        # self: persistent identity (high activation_count)
        if activation_count > 8 and confidence > 0.48:
            return "self"

        # concept: high confidence + activation
        if confidence > 0.58 and activation_count > 3 and activity_level > 0.15:
            return "concept"

        # language: high confidence with moderate activity
        if confidence > 0.54 and activity_level > 0.2 and activation_count > 2:
            return "language"

        # attention: sparse but active
        if conn_density < 3 and activity_level > 0.25 and activation_count > 1:
            return "attention"

        # motor: active with moderate connections
        if activity_level > 0.35 and conn_density > 1 and activation_count > 2:
            return "motor"

        # reasoning: moderate connections + moderate confidence
        if conn_density > 1 and activity_level > 0.2 and confidence > 0.48:
            return "reasoning"

        # simulation: balanced low-to-moderate
        if activity_level > 0.15 and confidence > 0.4:
            return "simulation"

        return "general"

    def form_or_update_network(self, name: str, specialization: str,
                                neuron_ids: List[str],
                                neurons_dict: Dict) -> Optional[str]:
        if not neuron_ids:
            return None

        valid_ids = [nid for nid in neuron_ids if nid in neurons_dict]
        if len(valid_ids) < 2:
            return None

        states = [neurons_dict[nid].internal_state for nid in valid_ids
                  if hasattr(neurons_dict[nid], 'internal_state')]
        if not states:
            return None

        coherence = self._compute_coherence(states)
        avg_utility = float(np.mean([
            neurons_dict[nid].compute_utility() for nid in valid_ids
        ])) if valid_ids else 0.0

        if name in self.functional_networks:
            fn = self.functional_networks[name]
            fn.neuron_ids = valid_ids
            fn.coherence = coherence
            fn.avg_utility = avg_utility
            fn.last_active = time.time()
            fn.activation_count += 1
        else:
            fn = FunctionalNetwork(
                name=name,
                neuron_ids=valid_ids,
                specialization=specialization,
                coherence=coherence,
                emergence_time=time.time(),
                last_active=time.time(),
                activation_count=1,
                avg_utility=avg_utility,
            )
            self.functional_networks[name] = fn
            self._specialization_history.append({
                "event": "network_emerged",
                "name": name,
                "specialization": specialization,
                "neuron_count": len(valid_ids),
                "time": time.time(),
            })

        for nid in valid_ids:
            neuron = neurons_dict.get(nid)
            if neuron and hasattr(neuron, 'specialization'):
                neuron.specialization = specialization

        return name

    def _compute_coherence(self, states: List[np.ndarray]) -> float:
        if len(states) < 2:
            return 1.0
        mean_state = np.mean(states, axis=0)
        norm = np.linalg.norm(mean_state)
        if norm == 0:
            return 0.0
        sims = []
        for s in states:
            dot = float(np.dot(s, mean_state) / (np.linalg.norm(s) * norm + 1e-8))
            sims.append(dot)
        return float(np.mean(sims))

    def get_network_for_specialization(self, specialization: str) -> List[FunctionalNetwork]:
        return [fn for fn in self.functional_networks.values()
                if fn.specialization == specialization]

    def get_emergence_metrics(self) -> Dict:
        return {
            "total_networks": len(self.functional_networks),
            "specializations": {
                spec: len(self.get_network_for_specialization(spec))
                for spec in FUNCTIONAL_TYPES
            },
            "recent_emergence": self._specialization_history[-10:],
        }

    def get_state(self) -> Dict:
        return {
            "functional_networks": [
                fn.to_dict() for fn in self.functional_networks.values()
            ],
            "metrics": self.get_emergence_metrics(),
        }
