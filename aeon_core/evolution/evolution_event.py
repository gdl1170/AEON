from __future__ import annotations
import uuid
import time
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class EvolutionEvent:
    event_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    timestamp: float = field(default_factory=time.time)
    previous_state: dict = field(default_factory=dict)
    new_state: dict = field(default_factory=dict)
    trigger: str = ""
    cause: str = ""
    impact: float = 0.0
    learning: str = ""
    confidence_change: float = 0.0
    cycle: int = 0

    def to_dict(self) -> dict:
        return {
            "event_id": self.event_id,
            "timestamp": self.timestamp,
            "previous_state_keys": list(self.previous_state.keys()),
            "new_state_keys": list(self.new_state.keys()),
            "trigger": self.trigger,
            "cause": self.cause,
            "impact": self.impact,
            "learning": self.learning,
            "confidence_change": self.confidence_change,
            "cycle": self.cycle,
        }

    def delta(self) -> dict:
        deltas = {}
        all_keys = set(self.previous_state.keys()) | set(self.new_state.keys())
        for k in all_keys:
            old = self.previous_state.get(k)
            new = self.new_state.get(k)
            if old != new:
                deltas[k] = {"from": old, "to": new}
        return deltas
