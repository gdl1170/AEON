from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Dict


@dataclass
class CognitiveState:
    timestamp: float = field(default_factory=time.time)

    network: Dict[str, Any] = field(default_factory=dict)
    memory: Dict[str, Any] = field(default_factory=dict)
    concepts: Dict[str, Any] = field(default_factory=dict)
    language: Dict[str, Any] = field(default_factory=dict)
    world_model: Dict[str, Any] = field(default_factory=dict)
    identity: Dict[str, Any] = field(default_factory=dict)
    goals: Dict[str, Any] = field(default_factory=dict)
    autonomy: Dict[str, Any] = field(default_factory=dict)
    experience: Dict[str, Any] = field(default_factory=dict)

    cei: float = 0.0
    cei_components: Dict[str, float] = field(default_factory=dict)

    def update(self, snapshot: Dict[str, Any]) -> None:
        for key in ("network", "memory", "concepts", "language", "world_model",
                     "identity", "goals", "autonomy", "experience"):
            if key in snapshot:
                setattr(self, key, snapshot[key])
        if "cei" in snapshot:
            self.cei = snapshot["cei"]
        if "cei_components" in snapshot:
            self.cei_components = snapshot["cei_components"]
        self.timestamp = time.time()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "timestamp": self.timestamp,
            "network": self.network,
            "memory": self.memory,
            "concepts": self.concepts,
            "language": self.language,
            "world_model": self.world_model,
            "identity": self.identity,
            "goals": self.goals,
            "autonomy": self.autonomy,
            "experience": self.experience,
            "cei": round(self.cei, 4),
            "cei_components": self.cei_components,
        }

    def composite_health(self) -> float:
        scores = []
        for comp in (self.network, self.memory, self.concepts, self.language,
                     self.identity, self.autonomy):
            stability = comp.get("stability", 0) if isinstance(comp, dict) else 0
            scores.append(stability)
        return sum(scores) / max(len(scores), 1)
