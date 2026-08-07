from __future__ import annotations
import time
import random
from dataclasses import dataclass, field


@dataclass
class Identity:
    label: str = "AEON"
    principles: list[str] = field(default_factory=lambda: [
        "truth_seeking",
        "self_preservation",
        "knowledge_growth",
        "cognitive_coherence",
    ])
    history: list[dict] = field(default_factory=list)
    max_history: int = 1000

    def update(self, state_snapshot: dict):
        self.history.append({
            "timestamp": time.time(),
            "state": state_snapshot,
        })
        if len(self.history) > self.max_history:
            self.history.pop(0)

    def stability(self) -> float:
        if len(self.history) < 2:
            return 1.0
        recent = self.history[-10:] if len(self.history) >= 10 else self.history
        if len(recent) < 2:
            return 1.0
        values = [h["state"].get("average_confidence", 0.5) for h in recent if "state" in h]
        if len(values) < 2:
            return 1.0
        variance = sum((v - sum(values) / len(values)) ** 2 for v in values) / len(values)
        return max(0.0, 1.0 - variance * 10)

    def to_dict(self) -> dict:
        return {
            "label": self.label,
            "principles": self.principles,
            "history": self.history[-100:],
        }

    @classmethod
    def from_dict(cls, data: dict) -> Identity:
        id_ = cls(
            label=data.get("label", "AEON"),
            principles=data.get("principles", ["truth_seeking", "self_preservation", "knowledge_growth", "cognitive_coherence"]),
            history=data.get("history", []),
        )
        return id_
