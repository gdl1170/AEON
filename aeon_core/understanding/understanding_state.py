from __future__ import annotations
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class UnderstandingLevel(Enum):
    UNKNOWN = 0
    RECOGNIZED = 1
    DESCRIBED = 2
    STRUCTURED = 3
    EXPLAINED = 4
    PREDICTIVE = 5
    TRANSFERABLE = 6


LEVEL_LABELS = {
    UnderstandingLevel.UNKNOWN: "unknown",
    UnderstandingLevel.RECOGNIZED: "recognized",
    UnderstandingLevel.DESCRIBED: "described",
    UnderstandingLevel.STRUCTURED: "structured",
    UnderstandingLevel.EXPLAINED: "explained",
    UnderstandingLevel.PREDICTIVE: "predictive",
    UnderstandingLevel.TRANSFERABLE: "transferable",
}


@dataclass
class ObjectUnderstanding:
    object_id: str
    understanding_level: UnderstandingLevel = UnderstandingLevel.UNKNOWN
    explanation_level: float = 0.0
    prediction_level: float = 0.0
    causal_level: float = 0.0
    transfer_level: float = 0.0
    relational_richness: float = 0.0
    confidence: float = 0.5
    updated: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return {
            "object_id": self.object_id,
            "understanding_level": self.understanding_level.value,
            "understanding_label": LEVEL_LABELS[self.understanding_level],
            "explanation_level": self.explanation_level,
            "prediction_level": self.prediction_level,
            "causal_level": self.causal_level,
            "transfer_level": self.transfer_level,
            "relational_richness": self.relational_richness,
            "confidence": self.confidence,
            "updated": self.updated,
        }

    @classmethod
    def from_dict(cls, data: dict) -> ObjectUnderstanding:
        return cls(
            object_id=data["object_id"],
            understanding_level=UnderstandingLevel(data.get("understanding_level", 0)),
            explanation_level=data.get("explanation_level", 0.0),
            prediction_level=data.get("prediction_level", 0.0),
            causal_level=data.get("causal_level", 0.0),
            transfer_level=data.get("transfer_level", 0.0),
            relational_richness=data.get("relational_richness", 0.0),
            confidence=data.get("confidence", 0.5),
            updated=data.get("updated", time.time()),
        )


class UnderstandingState:

    def __init__(self):
        self.objects: dict[str, ObjectUnderstanding] = {}

    def get(self, object_id: str) -> Optional[ObjectUnderstanding]:
        return self.objects.get(object_id)

    def set(self, ou: ObjectUnderstanding):
        self.objects[ou.object_id] = ou

    def remove(self, object_id: str):
        self.objects.pop(object_id, None)

    def get_by_level(self, level: UnderstandingLevel) -> list[ObjectUnderstanding]:
        return [o for o in self.objects.values() if o.understanding_level == level]

    def level_distribution(self) -> dict:
        counts = {}
        for lvl in UnderstandingLevel:
            counts[lvl.value] = len(self.get_by_level(lvl))
        return counts

    def average_level(self) -> float:
        if not self.objects:
            return 0.0
        return sum(o.understanding_level.value for o in self.objects.values()) / len(self.objects)

    def stats(self) -> dict:
        return {
            "total": len(self.objects),
            "by_level": self.level_distribution(),
            "average_level": self.average_level(),
            "average_explanation": (
                sum(o.explanation_level for o in self.objects.values()) / max(len(self.objects), 1)
            ),
            "average_prediction": (
                sum(o.prediction_level for o in self.objects.values()) / max(len(self.objects), 1)
            ),
            "average_transfer": (
                sum(o.transfer_level for o in self.objects.values()) / max(len(self.objects), 1)
            ),
        }

    def to_dict(self) -> dict:
        return {
            oid: ou.to_dict()
            for oid, ou in self.objects.items()
        }

    @classmethod
    def from_dict(cls, data: dict) -> UnderstandingState:
        state = cls()
        for oid, oudata in data.items():
            state.objects[oid] = ObjectUnderstanding.from_dict(oudata)
        return state
