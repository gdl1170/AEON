from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ObservableState:
    knowledge_objects: int = 0
    knowledge_validated: int = 0
    knowledge_domains: list[str] = field(default_factory=list)
    beliefs_total: int = 0
    beliefs_supported: int = 0
    beliefs_uncertain: int = 0
    understanding_avg_level: float = 0.0
    understanding_gaps: int = 0
    simulation_total: int = 0
    simulation_accuracy: float = 0.0
    metacognition_known_unknowns: int = 0
    metacognition_calibration: float = 0.0
    evolution_learning_events: int = 0
    evolution_growth_index: float = 0.0

    @classmethod
    def from_cognitive_state(cls, state: dict) -> ObservableState:
        return cls(
            knowledge_objects=state.get("object_count", 0),
            knowledge_validated=state.get("awareness_validated", 0),
            knowledge_domains=[],
            beliefs_total=state.get("beliefs_total", 0),
            beliefs_supported=state.get("beliefs_supported", 0),
            beliefs_uncertain=max(0, state.get("beliefs_total", 0) - state.get("beliefs_supported", 0)),
            understanding_avg_level=state.get("understanding_avg_level", 0.0),
            understanding_gaps=state.get("understanding_gaps_count", 0),
            simulation_total=state.get("simulation_scenarios_total", 0),
            simulation_accuracy=state.get("simulation_prediction_accuracy", 0.0),
            metacognition_known_unknowns=state.get("knowledge_gaps_count", 0),
            metacognition_calibration=1.0 - state.get("calibration_error", 0.0),
            evolution_learning_events=state.get("evo_total_events", 0),
            evolution_growth_index=state.get("fitness_overall", state.get("evo_growth_rate", 0.0)),
        )

    def to_dict(self) -> dict:
        return {
            "knowledge": {
                "objects": self.knowledge_objects,
                "validated": self.knowledge_validated,
                "domains": list(self.knowledge_domains),
            },
            "belief": {
                "total": self.beliefs_total,
                "supported": self.beliefs_supported,
                "uncertain": self.beliefs_uncertain,
            },
            "understanding": {
                "average_level": self.understanding_avg_level,
                "gaps": self.understanding_gaps,
            },
            "simulation": {
                "total": self.simulation_total,
                "accuracy": self.simulation_accuracy,
            },
            "metacognition": {
                "known_unknowns": self.metacognition_known_unknowns,
                "confidence_calibration": self.metacognition_calibration,
            },
            "evolution": {
                "learning_events": self.evolution_learning_events,
                "growth_index": self.evolution_growth_index,
            },
        }
