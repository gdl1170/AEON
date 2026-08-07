from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .cognitive_event_types import (
    AttentionEventType,  DriveEventType,  ErrorEventType,
    EvolutionEventType,  IdentityEventType,  LearningEventType,
    MemoryEventType,  PerceptionEventType,  ReasoningEventType,
    SimulationEventType,  UnderstandingEventType,
)


@dataclass
class EventRelation:
    subject: str = ""
    predicate: str = ""
    object: str = ""
    confidence: float = 0.5

    def to_dict(self) -> dict:
        return {
            "subject": self.subject,
            "predicate": self.predicate,
            "object": self.object,
            "confidence": self.confidence,
        }

    @classmethod
    def from_dict(cls, data: dict) -> EventRelation:
        return cls(
            subject=data.get("subject", ""),
            predicate=data.get("predicate", ""),
            object=data.get("object", ""),
            confidence=data.get("confidence", 0.5),
        )


@dataclass
class EventSource:
    origin: str = ""
    document: str = ""
    fragment: str = ""

    def to_dict(self) -> dict:
        return {
            "origin": self.origin,
            "document": self.document,
            "fragment": self.fragment,
        }

    @classmethod
    def from_dict(cls, data: dict) -> EventSource:
        return cls(
            origin=data.get("origin", ""),
            document=data.get("document", ""),
            fragment=data.get("fragment", ""),
        )


@dataclass
class MemoryUpdateInfo:
    working: bool = False
    semantic: bool = False
    episodic: bool = False

    def to_dict(self) -> dict:
        return {
            "working": self.working,
            "semantic": self.semantic,
            "episodic": self.episodic,
        }

    @classmethod
    def from_dict(cls, data: dict) -> MemoryUpdateInfo:
        return cls(
            working=data.get("working", False),
            semantic=data.get("semantic", False),
            episodic=data.get("episodic", False),
        )


@dataclass
class ContradictionInfo:
    previous_belief: str = ""
    previous_source: str = ""
    previous_confidence: float = 0.0
    new_evidence: str = ""
    new_source: str = ""
    new_confidence: float = 0.0
    status: str = "open"

    def to_dict(self) -> dict:
        return {
            "previous_belief": self.previous_belief,
            "previous_source": self.previous_source,
            "previous_confidence": self.previous_confidence,
            "new_evidence": self.new_evidence,
            "new_source": self.new_source,
            "new_confidence": self.new_confidence,
            "status": self.status,
        }

    @classmethod
    def from_dict(cls, data: dict) -> ContradictionInfo:
        return cls(
            previous_belief=data.get("previous_belief", ""),
            previous_source=data.get("previous_source", ""),
            previous_confidence=data.get("previous_confidence", 0.0),
            new_evidence=data.get("new_evidence", ""),
            new_source=data.get("new_source", ""),
            new_confidence=data.get("new_confidence", 0.0),
            status=data.get("status", "open"),
        )


CognitiveEventType = str


@dataclass
class CognitiveEvent:
    event_id: str = field(default_factory=lambda: f"evt_{uuid.uuid4().hex[:6]}")
    timestamp: str = field(default_factory=lambda: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    type: CognitiveEventType = "NEW_INFORMATION_RECEIVED"
    source: EventSource = field(default_factory=EventSource)
    input: str = ""
    content: str = ""
    concepts: List[str] = field(default_factory=list)
    relations: List[EventRelation] = field(default_factory=list)
    confidence: float = 0.5
    memory_update: MemoryUpdateInfo = field(default_factory=MemoryUpdateInfo)
    contradiction: Optional[ContradictionInfo] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        d: dict = {
            "event_id": self.event_id,
            "timestamp": self.timestamp,
            "type": self.type,
            "source": self.source.to_dict(),
            "input": self.input,
            "content": self.content,
            "concepts": self.concepts,
            "relations": [r.to_dict() for r in self.relations],
            "confidence": self.confidence,
            "memory_update": self.memory_update.to_dict(),
        }
        if self.contradiction:
            d["contradiction"] = self.contradiction.to_dict()
        if self.metadata:
            d["metadata"] = self.metadata
        return d

    @classmethod
    def from_dict(cls, data: dict) -> CognitiveEvent:
        return cls(
            event_id=data.get("event_id", f"evt_{uuid.uuid4().hex[:6]}"),
            timestamp=data.get("timestamp", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())),
            type=data.get("type", "NEW_INFORMATION_RECEIVED"),
            source=EventSource.from_dict(data.get("source", {})),
            input=data.get("input", ""),
            content=data.get("content", ""),
            concepts=data.get("concepts", []),
            relations=[EventRelation.from_dict(r) for r in data.get("relations", [])],
            confidence=data.get("confidence", 0.5),
            memory_update=MemoryUpdateInfo.from_dict(data.get("memory_update", {})),
            contradiction=ContradictionInfo.from_dict(data["contradiction"]) if data.get("contradiction") else None,
            metadata=data.get("metadata", {}),
        )
