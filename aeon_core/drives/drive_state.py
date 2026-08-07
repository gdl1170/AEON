from __future__ import annotations
from dataclasses import dataclass, field


@dataclass
class DriveState:
    curiosity: float = 0.5
    uncertainty: float = 0.0
    novelty: float = 0.0
    utility: float = 0.5
    risk: float = 0.0
    stability: float = 1.0
    goal_relevance: float = 0.0

    def to_dict(self) -> dict:
        return {
            "curiosity": self.curiosity,
            "uncertainty": self.uncertainty,
            "novelty": self.novelty,
            "utility": self.utility,
            "risk": self.risk,
            "stability": self.stability,
            "goal_relevance": self.goal_relevance,
        }
