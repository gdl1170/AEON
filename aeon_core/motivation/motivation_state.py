from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any


@dataclass
class MotivationState:
    goal_importance: float = 0.5
    expected_value: float = 0.5
    information_gain: float = 0.0
    risk: float = 0.0
    identity_consistency: float = 1.0
    resource_cost: float = 0.0

    def motivation_score(self) -> float:
        score = (
            self.goal_importance * 0.25 +
            self.expected_value * 0.20 +
            self.information_gain * 0.15 +
            (1.0 - self.risk) * 0.15 +
            self.identity_consistency * 0.15 +
            (1.0 - self.resource_cost) * 0.10
        )
        return round(min(1.0, max(0.0, score)), 4)

    def to_dict(self) -> dict:
        return {
            "goal_importance": self.goal_importance,
            "expected_value": self.expected_value,
            "information_gain": self.information_gain,
            "risk": self.risk,
            "identity_consistency": self.identity_consistency,
            "resource_cost": self.resource_cost,
            "motivation_score": self.motivation_score(),
        }
