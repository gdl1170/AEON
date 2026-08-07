from __future__ import annotations
import uuid
import time
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class RealityObservation:
    observation_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    timestamp: float = field(default_factory=time.time)
    source: str = ""
    measurement: str = ""
    context: dict = field(default_factory=dict)
    confidence: float = 0.5

    def to_dict(self) -> dict:
        return {
            "observation_id": self.observation_id,
            "timestamp": self.timestamp,
            "source": self.source,
            "measurement": self.measurement,
            "context": self.context,
            "confidence": self.confidence,
        }
