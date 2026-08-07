from __future__ import annotations
import time
from dataclasses import dataclass, field
from typing import Any


@dataclass
class CognitiveFitness:
    knowledge_quality: float = 0.5
    belief_accuracy: float = 0.5
    understanding_depth: float = 0.5
    prediction_accuracy: float = 0.5
    adaptation_rate: float = 0.5
    identity_stability: float = 1.0
    learning_efficiency: float = 0.5

    def overall(self) -> float:
        weights = {
            "knowledge_quality": 0.20,
            "belief_accuracy": 0.15,
            "understanding_depth": 0.15,
            "prediction_accuracy": 0.15,
            "adaptation_rate": 0.15,
            "identity_stability": 0.10,
            "learning_efficiency": 0.10,
        }
        score = sum(
            getattr(self, k) * w for k, w in weights.items()
        )
        return round(min(1.0, max(0.0, score)), 4)

    def evaluate(self, state: dict) -> CognitiveFitness:
        self.knowledge_quality = state.get("average_confidence", 0.5)
        self.belief_accuracy = state.get("beliefs_supported", 0) / max(state.get("beliefs_total", 1), 1)
        self.understanding_depth = state.get("understanding_avg_level", 0.5)
        self.prediction_accuracy = state.get("simulation_prediction_accuracy", 0.5)
        self.adaptation_rate = 1.0 - state.get("change_rate", 0.0)
        self.identity_stability = state.get("identity_stability", 1.0)
        self.learning_efficiency = state.get("evo_learning_efficiency", 0.5)
        return self

    def delta(self, previous: CognitiveFitness) -> dict:
        return {
            "knowledge_quality": round(self.knowledge_quality - previous.knowledge_quality, 4),
            "belief_accuracy": round(self.belief_accuracy - previous.belief_accuracy, 4),
            "understanding_depth": round(self.understanding_depth - previous.understanding_depth, 4),
            "prediction_accuracy": round(self.prediction_accuracy - previous.prediction_accuracy, 4),
            "adaptation_rate": round(self.adaptation_rate - previous.adaptation_rate, 4),
            "identity_stability": round(self.identity_stability - previous.identity_stability, 4),
            "learning_efficiency": round(self.learning_efficiency - previous.learning_efficiency, 4),
            "overall": round(self.overall() - previous.overall(), 4),
        }

    def to_dict(self) -> dict:
        return {
            "knowledge_quality": self.knowledge_quality,
            "belief_accuracy": self.belief_accuracy,
            "understanding_depth": self.understanding_depth,
            "prediction_accuracy": self.prediction_accuracy,
            "adaptation_rate": self.adaptation_rate,
            "identity_stability": self.identity_stability,
            "learning_efficiency": self.learning_efficiency,
            "overall": self.overall(),
        }
