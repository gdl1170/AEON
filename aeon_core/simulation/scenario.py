from __future__ import annotations
import uuid
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class RealityStatus(Enum):
    FACT = "fact"
    HYPOTHESIS = "hypothesis"
    SIMULATION = "simulation"
    PREDICTION = "prediction"
    COUNTERFACTUAL = "counterfactual"


@dataclass
class ChangedVariable:
    entity_id: str
    property_name: str
    old_value: any = None
    new_value: any = None
    confidence: float = 0.5

    def to_dict(self) -> dict:
        return {
            "entity_id": self.entity_id,
            "property_name": self.property_name,
            "old_value": self.old_value,
            "new_value": self.new_value,
            "confidence": self.confidence,
        }


@dataclass
class PredictedResult:
    entity_id: str
    description: str = ""
    probability: float = 0.5
    causal_chain: list[str] = field(default_factory=list)
    confidence: float = 0.5

    def to_dict(self) -> dict:
        return {
            "entity_id": self.entity_id,
            "description": self.description,
            "probability": self.probability,
            "causal_chain": self.causal_chain,
            "confidence": self.confidence,
        }


@dataclass
class Scenario:
    scenario_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    initial_state: dict = field(default_factory=dict)
    changed_variables: list[ChangedVariable] = field(default_factory=list)
    actions: list[str] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)
    predicted_results: list[PredictedResult] = field(default_factory=list)
    confidence: float = 0.5
    creation_time: float = field(default_factory=time.time)
    evaluation: Optional[dict] = None
    label: str = ""

    def to_dict(self) -> dict:
        return {
            "scenario_id": self.scenario_id,
            "initial_state_keys": list(self.initial_state.keys()),
            "changed_variables": [v.to_dict() for v in self.changed_variables],
            "actions": self.actions,
            "assumptions": self.assumptions,
            "predicted_results": [r.to_dict() for r in self.predicted_results],
            "confidence": self.confidence,
            "creation_time": self.creation_time,
            "evaluation": self.evaluation,
            "label": self.label,
        }

    def summary(self) -> str:
        lines = [f"Scenario: {self.label or self.scenario_id}", f"Confidenza: {self.confidence:.2f}"]
        if self.actions:
            lines.append(f"Azioni: {', '.join(self.actions[:3])}")
        if self.changed_variables:
            lines.append("Variabili modificate:")
            for v in self.changed_variables[:5]:
                lines.append(f"  {v.entity_id}.{v.property_name}: {v.old_value} → {v.new_value}")
        if self.predicted_results:
            lines.append("Risultati previsti:")
            for r in self.predicted_results[:5]:
                lines.append(f"  {r.description} (prob: {r.probability:.2f})")
        if self.evaluation:
            lines.append(f"Valutazione: {self.evaluation}")
        return "\n".join(lines)
