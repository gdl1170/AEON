from __future__ import annotations
import uuid
import time
from dataclasses import dataclass, field
from typing import Any


@dataclass
class AutobiographicalEvent:
    event_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    timestamp: float = field(default_factory=time.time)
    event_type: str = ""  # important, learning, identity_change, major_error, successful_strategy
    description: str = ""
    context: dict = field(default_factory=dict)
    impact: float = 0.0
    cycle: int = 0

    def to_dict(self) -> dict:
        return {
            "event_id": self.event_id,
            "timestamp": self.timestamp,
            "event_type": self.event_type,
            "description": self.description,
            "context": dict(self.context),
            "impact": self.impact,
            "cycle": self.cycle,
        }
