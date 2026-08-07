from __future__ import annotations
import uuid
import time
from dataclasses import dataclass, field
from typing import Any


@dataclass
class IdentityHistory:
    history_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    timestamp: float = field(default_factory=time.time)
    event_type: str = ""  # belief_change, goal_change, capability_change, value_change, learning
    description: str = ""
    previous_state: dict = field(default_factory=dict)
    new_state: dict = field(default_factory=dict)
    impact: float = 0.0
    cycle: int = 0

    def to_dict(self) -> dict:
        return {
            "history_id": self.history_id,
            "timestamp": self.timestamp,
            "event_type": self.event_type,
            "description": self.description,
            "previous_state_keys": list(self.previous_state.keys()),
            "new_state_keys": list(self.new_state.keys()),
            "impact": self.impact,
            "cycle": self.cycle,
        }
