from __future__ import annotations
import uuid
import time
from dataclasses import dataclass, field
from typing import Any


@dataclass
class LearningEvent:
    event_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    timestamp: float = field(default_factory=time.time)
    experience_id: str = ""
    prediction_before: float = 0.5
    observation: str = ""
    prediction_error: float = 0.0
    error_type: str = ""
    model_updated: bool = False
    strategy_updated: bool = False
    behavior_changed: bool = False
    learning_rate: float = 0.0

    def to_dict(self) -> dict:
        return {
            "event_id": self.event_id,
            "timestamp": self.timestamp,
            "experience_id": self.experience_id,
            "prediction_before": self.prediction_before,
            "observation": self.observation,
            "prediction_error": self.prediction_error,
            "error_type": self.error_type,
            "model_updated": self.model_updated,
            "strategy_updated": self.strategy_updated,
            "behavior_changed": self.behavior_changed,
            "learning_rate": self.learning_rate,
        }
