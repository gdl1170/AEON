from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, Optional


class ExperienceType(Enum):
    TEXT_INPUT = "text_input"
    USER_QUERY = "user_query"
    SYSTEM_EVENT = "system_event"
    INFERENCE = "inference"
    MERGE = "merge"
    FEEDBACK = "feedback"
    INTERNAL = "internal"


@dataclass
class Experience:
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    raw_input: str = ""
    timestamp: float = field(default_factory=time.time)
    origin: str = "unknown"
    type: ExperienceType = ExperienceType.TEXT_INPUT
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def input(self) -> str:
        return self.raw_input

    @input.setter
    def input(self, value: str) -> None:
        self.raw_input = value

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "raw_input": self.raw_input,
            "timestamp": self.timestamp,
            "origin": self.origin,
            "type": self.type.value,
            "metadata": self.metadata,
        }
