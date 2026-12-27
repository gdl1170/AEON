from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

import numpy as np


@dataclass
class NeuralPopulation:
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    label: str = ""
    neuron_ids: List[str] = field(default_factory=list)
    centroid: Optional[np.ndarray] = None
    specialization: str = "general"
    activation: float = 0.0
    coherence: float = 0.5
    formation_time: float = field(default_factory=time.time)
    last_active: float = field(default_factory=time.time)
    total_activations: int = 0
    fitness: float = 0.5

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "label": self.label,
            "neuron_count": len(self.neuron_ids),
            "specialization": self.specialization,
            "activation": round(self.activation, 4),
            "coherence": round(self.coherence, 4),
            "fitness": round(self.fitness, 4),
            "total_activations": self.total_activations,
        }


class NeuralPopulationEngine:
    def __init__(self, embed_fn: Optional[Callable] = None) -> None:
        self.embed_fn = embed_fn or (lambda x: np.zeros(64))
        self.populations: Dict[str, NeuralPopulation] = {}
        self.specializations: Dict[str, int] = {}
        self.total_formations = 0
        self.total_merges = 0
        self.total_prunes = 0

    def create_population(self, neuron_ids: List[str], label: str = "",
                           specialization: str = "general") -> Optional[str]:
        if len(neuron_ids) < 2:
            return None
        pop = NeuralPopulation(
            label=label or f"pop_{len(self.populations)}",
            neuron_ids=neuron_ids,
            specialization=specialization,
        )
        self.populations[pop.id] = pop
        self.specializations[specialization] = self.specializations.get(specialization, 0) + 1
        self.total_formations += 1
        return pop.id

    def activate(self, pop_id: str, input_vector: np.ndarray) -> float:
        pop = self.populations.get(pop_id)
        if pop is None:
            return 0.0
        if pop.centroid is not None:
            sim = float(np.dot(input_vector, pop.centroid) /
                       (np.linalg.norm(input_vector) * np.linalg.norm(pop.centroid) + 1e-8))
            pop.activation = max(0.0, sim * pop.coherence)
        else:
            pop.activation = 0.0
        pop.last_active = time.time()
        pop.total_activations += 1
        return pop.activation

    def activate_parallel(self, input_vector: np.ndarray,
                           threshold: float = 0.3) -> List[Dict[str, Any]]:
        results = []
        for pid, pop in self.populations.items():
            act = self.activate(pid, input_vector)
            if act >= threshold:
                results.append({
                    "population_id": pid,
                    "label": pop.label,
                    "activation": round(act, 4),
                    "specialization": pop.specialization,
                })
        results.sort(key=lambda x: x["activation"], reverse=True)
        return results

    def compete(self, input_vector: np.ndarray, top_k: int = 3) -> List[str]:
        results = self.activate_parallel(input_vector, threshold=0.0)
        return [r["population_id"] for r in results[:top_k]]

    def reinforce(self, pop_id: str, delta: float = 0.05) -> None:
        pop = self.populations.get(pop_id)
        if pop is None:
            return
        pop.fitness = min(1.0, pop.fitness + delta)
        pop.coherence = min(1.0, pop.coherence + delta * 0.5)

    def weaken(self, pop_id: str, delta: float = 0.05) -> None:
        """Negative experience-driven plasticity: lower population fitness and
        coherence incrementally (bounded, never destructive)."""
        pop = self.populations.get(pop_id)
        if pop is None:
            return
        pop.fitness = max(0.0, pop.fitness - delta)
        pop.coherence = max(0.0, pop.coherence - delta * 0.5)

    def prune(self, min_fitness: float = 0.1, max_age: float = 3600) -> int:
        now = time.time()
        to_prune = [
            pid for pid, p in self.populations.items()
            if p.fitness < min_fitness and (now - p.last_active) > max_age
        ]
        for pid in to_prune:
            spec = self.populations[pid].specialization
            self.specializations[spec] = max(0, self.specializations.get(spec, 0) - 1)
            del self.populations[pid]
        self.total_prunes += len(to_prune)
        return len(to_prune)

    def merge_similar(self, threshold: float = 0.85) -> int:
        pids = list(self.populations.keys())
        merged = 0
        for i in range(len(pids)):
            if pids[i] not in self.populations:
                continue
            for j in range(i + 1, len(pids)):
                if pids[j] not in self.populations:
                    continue
                a = self.populations[pids[i]]
                b = self.populations[pids[j]]
                if a.centroid is None or b.centroid is None:
                    continue
                sim = float(np.dot(a.centroid, b.centroid) /
                          (np.linalg.norm(a.centroid) * np.linalg.norm(b.centroid) + 1e-8))
                if sim >= threshold:
                    a.neuron_ids.extend(b.neuron_ids)
                    a.coherence = (a.coherence + b.coherence) / 2
                    a.fitness = max(a.fitness, b.fitness)
                    a.total_activations += b.total_activations
                    del self.populations[pids[j]]
                    merged += 1
        if merged > 0:
            self.total_merges += merged
        return merged

    def get_state(self) -> Dict[str, Any]:
        return {
            "total_populations": len(self.populations),
            "total_neurons_in_populations": sum(len(p.neuron_ids) for p in self.populations.values()),
            "specializations": dict(self.specializations),
            "total_formations": self.total_formations,
            "total_merges": self.total_merges,
            "total_prunes": self.total_prunes,
            "populations": [p.to_dict() for p in self.populations.values()],
        }

    def reset(self) -> None:
        self.populations.clear()
        self.specializations.clear()
        self.total_formations = 0
        self.total_merges = 0
        self.total_prunes = 0
