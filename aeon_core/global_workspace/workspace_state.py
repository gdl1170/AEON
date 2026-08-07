from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any


@dataclass
class GlobalWorkspaceState:
    current_focus: str = ""
    active_concepts: list[str] = field(default_factory=list)
    current_goal: str = ""
    active_problem: str = ""
    uncertainty: float = 0.0
    conflicts: list[dict] = field(default_factory=list)
    attention_state: str = "idle"

    def to_dict(self) -> dict:
        return {
            "current_focus": self.current_focus,
            "active_concepts": list(self.active_concepts),
            "current_goal": self.current_goal,
            "active_problem": self.active_problem,
            "uncertainty": self.uncertainty,
            "conflicts": list(self.conflicts),
            "attention_state": self.attention_state,
        }
