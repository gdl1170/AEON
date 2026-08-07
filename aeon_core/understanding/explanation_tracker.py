from __future__ import annotations
import time
import uuid
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class ExplanationRecord:
    explanation_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    object_id: str = ""
    content: str = ""
    causal_premises: list[str] = field(default_factory=list)
    causal_consequences: list[str] = field(default_factory=list)
    depth: int = 0
    confidence: float = 0.5
    created: float = field(default_factory=time.time)
    updated: float = field(default_factory=time.time)
    source: str = ""

    def to_dict(self) -> dict:
        return {
            "explanation_id": self.explanation_id,
            "object_id": self.object_id,
            "content": self.content,
            "causal_premises": self.causal_premises,
            "causal_consequences": self.causal_consequences,
            "depth": self.depth,
            "confidence": self.confidence,
            "created": self.created,
            "updated": self.updated,
            "source": self.source,
        }


class ExplanationTracker:

    def __init__(self):
        self.explanations: dict[str, ExplanationRecord] = {}

    def add(self, record: ExplanationRecord):
        self.explanations[record.explanation_id] = record

    def get(self, explanation_id: str) -> Optional[ExplanationRecord]:
        return self.explanations.get(explanation_id)

    def get_for_object(self, object_id: str) -> list[ExplanationRecord]:
        return [e for e in self.explanations.values() if e.object_id == object_id]

    def remove(self, explanation_id: str):
        self.explanations.pop(explanation_id, None)

    def record_explanation(
        self,
        object_id: str,
        content: str,
        causal_premises: Optional[list[str]] = None,
        causal_consequences: Optional[list[str]] = None,
        depth: int = 1,
        confidence: float = 0.5,
        source: str = "",
    ) -> ExplanationRecord:
        record = ExplanationRecord(
            object_id=object_id,
            content=content,
            causal_premises=causal_premises or [],
            causal_consequences=causal_consequences or [],
            depth=depth,
            confidence=confidence,
            source=source,
        )
        self.add(record)
        return record

    def get_explanations_by_depth(self, min_depth: int = 1) -> list[ExplanationRecord]:
        return [e for e in self.explanations.values() if e.depth >= min_depth]

    def stats(self) -> dict:
        return {
            "total": len(self.explanations),
            "by_depth": {
                str(d): len([e for e in self.explanations.values() if e.depth == d])
                for d in range(6)
            },
            "avg_confidence": (
                sum(e.confidence for e in self.explanations.values()) / max(len(self.explanations), 1)
            ),
        }

    def to_dict(self) -> dict:
        return {
            eid: er.to_dict()
            for eid, er in self.explanations.items()
        }

    @classmethod
    def from_dict(cls, data: dict) -> ExplanationTracker:
        tracker = cls()
        for eid, edata in data.items():
            tracker.explanations[eid] = ExplanationRecord(
                explanation_id=edata.get("explanation_id", eid),
                object_id=edata.get("object_id", ""),
                content=edata.get("content", ""),
                causal_premises=edata.get("causal_premises", []),
                causal_consequences=edata.get("causal_consequences", []),
                depth=edata.get("depth", 0),
                confidence=edata.get("confidence", 0.5),
                created=edata.get("created", time.time()),
                updated=edata.get("updated", time.time()),
                source=edata.get("source", ""),
            )
        return tracker
