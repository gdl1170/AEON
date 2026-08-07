from __future__ import annotations
import uuid
import time
from dataclasses import dataclass, field
from typing import Any


@dataclass
class AgentModel:
    agent_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    identity: str = ""
    beliefs: dict = field(default_factory=dict)
    goals: list[str] = field(default_factory=list)
    knowledge: dict = field(default_factory=dict)
    intentions: list[str] = field(default_factory=list)
    reliability: float = 0.5
    behavior_history: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "agent_id": self.agent_id,
            "identity": self.identity,
            "beliefs": dict(self.beliefs),
            "goals": list(self.goals),
            "knowledge": dict(self.knowledge),
            "intentions": list(self.intentions),
            "reliability": self.reliability,
            "behavior_history": list(self.behavior_history[-20:]),
        }
