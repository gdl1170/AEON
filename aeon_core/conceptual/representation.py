from __future__ import annotations
import uuid
import time
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Representation:
    representation_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    label: str = ""
    rtype: str = ""  # object, relation, pattern, causal, spatial, temporal
    properties: dict = field(default_factory=dict)
    relations: list[str] = field(default_factory=list)
    confidence: float = 0.5
    created: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return {
            "representation_id": self.representation_id,
            "label": self.label,
            "type": self.rtype,
            "properties": dict(self.properties),
            "relations": list(self.relations),
            "confidence": self.confidence,
            "created": self.created,
        }
