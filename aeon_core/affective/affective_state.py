from __future__ import annotations
from dataclasses import dataclass, field


@dataclass
class AffectiveState:
    uncertainty_level: float = 0.0
    cognitive_load: float = 0.0
    risk_state: float = 0.0
    exploration_mode: bool = False
    caution_mode: bool = False

    def to_dict(self) -> dict:
        return {
            "uncertainty_level": self.uncertainty_level,
            "cognitive_load": self.cognitive_load,
            "risk_state": self.risk_state,
            "exploration_mode": self.exploration_mode,
            "caution_mode": self.caution_mode,
        }
