from __future__ import annotations
import uuid
import time
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class CounterfactualScenario:
    scenario_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    base_world: dict = field(default_factory=dict)
    changed_variable: str = ""
    removed_event: str = ""
    alternative_causal_chain: list[dict] = field(default_factory=list)
    predicted_outcome: str = ""
    confidence: float = 0.5
    created: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return {
            "scenario_id": self.scenario_id,
            "changed_variable": self.changed_variable,
            "removed_event": self.removed_event,
            "alternative_causal_chain": self.alternative_causal_chain,
            "predicted_outcome": self.predicted_outcome,
            "confidence": self.confidence,
            "created": self.created,
        }

    def summary(self) -> str:
        lines = [
            f"Counterfactual: {self.scenario_id[:8]}",
            f"Variabile cambiata: {self.changed_variable}",
            f"Evento rimosso: {self.removed_event}" if self.removed_event else "",
            f"Outcome alternativo: {self.predicted_outcome[:80] if self.predicted_outcome else 'N/A'}",
            f"Confidenza: {self.confidence:.2f}",
            f"Passaggi catena causale: {len(self.alternative_causal_chain)}",
        ]
        return "\n".join(l for l in lines if l)
