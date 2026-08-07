from __future__ import annotations
import uuid
import time
from enum import Enum
from dataclasses import dataclass, field
from typing import Any


class EvaluationDimension(Enum):
    KNOWLEDGE = "knowledge"
    BELIEF = "belief"
    UNDERSTANDING = "understanding"
    SIMULATION = "simulation"
    METACOGNITION = "metacognition"
    ADAPTATION = "adaptation"
    IDENTITY = "identity"


@dataclass
class BenchmarkResult:
    result_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    timestamp: float = field(default_factory=time.time)
    scores: dict[str, float] = field(default_factory=dict)
    overall: float = 0.0
    details: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "result_id": self.result_id,
            "timestamp": self.timestamp,
            "scores": dict(self.scores),
            "overall": self.overall,
            "details": dict(self.details),
        }
