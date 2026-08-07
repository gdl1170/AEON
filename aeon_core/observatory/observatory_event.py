from __future__ import annotations
import uuid
import time
from enum import Enum
from dataclasses import dataclass, field
from typing import Any


class EventSeverity(Enum):
    DEBUG = "debug"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


@dataclass
class ObservatoryEvent:
    event_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    timestamp: float = field(default_factory=time.time)
    event_type: str = ""
    source_module: str = ""
    payload: dict = field(default_factory=dict)
    confidence: float = 0.5
    impact: float = 0.0
    severity: EventSeverity = EventSeverity.INFO

    def to_dict(self) -> dict:
        return {
            "event_id": self.event_id,
            "timestamp": self.timestamp,
            "event_type": self.event_type,
            "source_module": self.source_module,
            "payload": dict(self.payload),
            "confidence": self.confidence,
            "impact": self.impact,
            "severity": self.severity.value,
        }
