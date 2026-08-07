from __future__ import annotations
import uuid
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class IntentType(Enum):
    INFORMATIONAL = "informational"
    ANALYTICAL = "analytical"
    CREATIVE = "creative"
    DECISIONAL = "decisional"
    SIMULATION = "simulation"
    LEARNING = "learning"
    CORRECTION = "correction"
    FEEDBACK = "feedback"
    METACOGNITIVE = "metacognitive"


@dataclass
class Experience:
    experience_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    raw_input: str = ""
    embedding: Optional[list[float]] = None
    intent: IntentType = IntentType.INFORMATIONAL
    context: dict = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)
    source: str = "user"
    complexity: float = 0.5
    novelty: float = 0.5

    def to_dict(self) -> dict:
        return {
            "experience_id": self.experience_id,
            "raw_input": self.raw_input,
            "embedding": self.embedding,
            "intent": self.intent.value,
            "context": self.context,
            "timestamp": self.timestamp,
            "source": self.source,
            "complexity": self.complexity,
            "novelty": self.novelty,
        }

    @classmethod
    def from_text(cls, text: str, **kwargs) -> Experience:
        return cls(raw_input=text, **kwargs)
