"""Cognitive Genome.

Every AEON cognitive state is represented as a genome: active capabilities,
priorities, thresholds, strategies and resource consumption. The genome is
the unit of evolution, evaluation and rollback for ACOS.
"""

from __future__ import annotations

import hashlib
import json
import random
import time
from dataclasses import dataclass, field
from typing import Dict, Optional

DEFAULT_CAPABILITIES = {
    "reasoning": 0.8,
    "memory": 1.0,
    "attention": 0.7,
    "concept_formation": 0.7,
    "multilingual": 0.5,
    "reflection": 0.6,
    "simulation": 0.5,
    "web_scan": 0.4,
    "observatory": 0.5,
    "fabric": 0.4,
    "creativity": 0.5,
}

DEFAULT_THRESHOLDS = {
    "query_alignment": 0.40,
    "source_relevance": 0.35,
    "consolidation": 0.6,
    "curiosity": 0.5,
    "confidence": 0.5,
    "attention": 0.3,
    "noise_inhibition": 0.25,
}

DEFAULT_LEARNING = {
    "learning_rate": 0.05,
    "mutation_rate": 0.1,
    "plasticity": 0.5,
    "consolidation_frequency": 1.0,
    "reality_loop_interval": 30.0,
}

DEFAULT_RESOURCE_BUDGET = {
    "max_load": 6.0,
    "max_parallel": 2,
    "memory_mode_weight": 0.5,
    "embed_dim": 384,
    "cache_max_items": 100,
}

DEFAULT_STRATEGIES = {
    "retrieval": "cosine",
    "embedding": "auto",
    "reasoning": "adaptive",
    "memory_tiering": "full",
}


@dataclass
class CognitiveGenome:
    schema_version: int = 1
    capabilities: Dict[str, float] = field(default_factory=lambda: dict(DEFAULT_CAPABILITIES))
    thresholds: Dict[str, float] = field(default_factory=lambda: dict(DEFAULT_THRESHOLDS))
    learning: Dict[str, float] = field(default_factory=lambda: dict(DEFAULT_LEARNING))
    resource_budget: Dict[str, float] = field(default_factory=lambda: dict(DEFAULT_RESOURCE_BUDGET))
    strategies: Dict[str, str] = field(default_factory=lambda: dict(DEFAULT_STRATEGIES))
    fitness: float = 0.0
    generation: int = 0
    created_at: float = field(default_factory=time.time)
    lineage: str = "primal"

    def to_dict(self) -> dict:
        return {
            "schema_version": self.schema_version,
            "capabilities": dict(self.capabilities),
            "thresholds": dict(self.thresholds),
            "learning": dict(self.learning),
            "resource_budget": dict(self.resource_budget),
            "strategies": dict(self.strategies),
            "fitness": round(self.fitness, 4),
            "generation": self.generation,
            "created_at": self.created_at,
            "lineage": self.lineage,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "CognitiveGenome":
        genome = cls(
            schema_version=data.get("schema_version", 1),
            capabilities=dict(DEFAULT_CAPABILITIES, **data.get("capabilities", {})),
            thresholds=dict(DEFAULT_THRESHOLDS, **data.get("thresholds", {})),
            learning=dict(DEFAULT_LEARNING, **data.get("learning", {})),
            resource_budget=dict(DEFAULT_RESOURCE_BUDGET, **data.get("resource_budget", {})),
            strategies=dict(DEFAULT_STRATEGIES, **data.get("strategies", {})),
            fitness=data.get("fitness", 0.0),
            generation=data.get("generation", 0),
            created_at=data.get("created_at", time.time()),
            lineage=data.get("lineage", "primal"),
        )
        return genome

    def fingerprint(self) -> str:
        payload = json.dumps(self.to_dict(), sort_keys=True)
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]

    def mutate(self, rate: Optional[float] = None) -> "CognitiveGenome":
        rate = rate if rate is not None else self.learning.get("mutation_rate", 0.1)
        child = CognitiveGenome.from_dict(self.to_dict())
        child.generation = self.generation + 1
        child.lineage = f"{self.lineage}->{self.fingerprint()[:6]}"
        for section in ("capabilities", "thresholds", "learning", "resource_budget"):
            values = getattr(child, section)
            for key in list(values.keys()):
                if random.random() < rate:
                    current = float(values[key])
                    delta = random.uniform(-0.1, 0.1)
                    values[key] = max(0.0, min(1.0, current + delta))
                    if section == "resource_budget" and key == "embed_dim":
                        values[key] = max(64.0, current + delta * 100)
        child.resource_budget["max_parallel"] = max(
            1, int(child.resource_budget.get("max_parallel", 2))
        )
        return child

    def crossover(self, other: "CognitiveGenome") -> "CognitiveGenome":
        child = CognitiveGenome.from_dict(self.to_dict())
        child.generation = max(self.generation, other.generation) + 1
        child.lineage = f"{self.lineage[:6]}x{other.lineage[:6]}"
        for section in ("capabilities", "thresholds", "learning", "resource_budget"):
            left = getattr(self, section)
            right = getattr(other, section)
            target = getattr(child, section)
            for key in left.keys():
                if key in right and random.random() < 0.5:
                    target[key] = right[key]
        return child

    def evaluate(self, metrics: Dict[str, float]) -> float:
        quality = metrics.get("answer_quality", 0.5)
        resource = metrics.get("resource_efficiency", 0.5)
        reliability = metrics.get("reliability", 0.5)
        fitness = 0.5 * quality + 0.3 * resource + 0.2 * reliability
        self.fitness = max(0.0, min(1.0, fitness))
        return self.fitness

    def apply_to(self, target: dict, section: str) -> None:
        data = getattr(self, section, None)
        if isinstance(data, dict):
            target.update(dict(data))

    def get_state(self) -> dict:
        state = self.to_dict()
        state["fingerprint"] = self.fingerprint()
        return state
