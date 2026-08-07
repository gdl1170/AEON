from __future__ import annotations
import time
from dataclasses import dataclass, field
from typing import Any


@dataclass
class SelfModel:
    capabilities: list[str] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)
    biases: list[dict] = field(default_factory=list)
    learning_rate: float = 0.5
    failure_patterns: list[dict] = field(default_factory=list)
    strategies: list[str] = field(default_factory=list)
    knowledge_profile: dict = field(default_factory=dict)
    confidence_profile: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "capabilities": list(self.capabilities),
            "limitations": list(self.limitations),
            "biases": list(self.biases),
            "learning_rate": self.learning_rate,
            "failure_patterns": list(self.failure_patterns),
            "strategies": list(self.strategies),
            "knowledge_profile": dict(self.knowledge_profile),
            "confidence_profile": dict(self.confidence_profile),
        }
