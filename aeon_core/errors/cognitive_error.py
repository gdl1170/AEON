from __future__ import annotations
import uuid
import time
from enum import Enum
from dataclasses import dataclass, field
from typing import Any


class ErrorType(Enum):
    INFORMATIONAL = "informational"
    EPISTEMIC = "epistemic"
    CAUSAL = "causal"
    PREDICTION = "prediction"
    STRATEGIC = "strategic"
    IDENTITY = "identity"


@dataclass
class CognitiveError:
    error_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    error_type: ErrorType = ErrorType.INFORMATIONAL
    cause: str = ""
    description: str = ""
    impact: float = 0.0
    correction: str = ""
    prevention_strategy: str = ""
    context: dict = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)
    resolved: bool = False

    def to_dict(self) -> dict:
        return {
            "error_id": self.error_id,
            "error_type": self.error_type.value,
            "cause": self.cause,
            "description": self.description,
            "impact": self.impact,
            "correction": self.correction,
            "prevention_strategy": self.prevention_strategy,
            "context": dict(self.context),
            "timestamp": self.timestamp,
            "resolved": self.resolved,
        }
