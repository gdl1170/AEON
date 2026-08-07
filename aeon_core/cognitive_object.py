from __future__ import annotations

import uuid
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class ObjectType(Enum):
    CONCEPT = "concept"
    FACT = "fact"
    RELATION = "relation"
    RULE = "rule"
    HYPOTHESIS = "hypothesis"
    DEDUCTION = "deduction"
    QUERY = "query"


class ObjectStatus(Enum):
    ACTIVE = "active"
    MARKED = "marked"
    FORGOTTEN = "forgotten"


@dataclass
class Relation:
    predicate: str
    target_id: str
    confidence: float = 1.0
    source: str = ""


@dataclass
class SourceInfo:
    origin: str
    timestamp: float = 0.0
    raw_text: str = ""


@dataclass
class EvolutionEvent:
    timestamp: float
    event_type: str
    description: str = ""


@dataclass
class CognitiveObject:
    concept: str
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    type: ObjectType = ObjectType.CONCEPT
    properties: Dict[str, Any] = field(default_factory=dict)
    relations: List[Relation] = field(default_factory=list)
    source: SourceInfo = field(default_factory=lambda: SourceInfo(origin="unknown"))
    confidence: float = 0.5
    importance: float = 0.5
    creation_time: float = field(default_factory=time.time)
    last_access: float = field(default_factory=time.time)
    last_update: float = field(default_factory=time.time)
    revision: int = 1
    status: ObjectStatus = ObjectStatus.ACTIVE
    evolution_history: List[EvolutionEvent] = field(default_factory=list)
    access_count: int = 0

    def touch(self) -> None:
        self.last_access = time.time()
        self.access_count += 1

    def add_relation(self, predicate: str, target: CognitiveObject, confidence: float = 1.0, source: str = "manual") -> None:
        self.relations.append(Relation(predicate=predicate, target_id=target.id, confidence=confidence, source=source))

    def mark(self, status: ObjectStatus = ObjectStatus.MARKED) -> None:
        self.status = status
        self.last_update = time.time()
        self.revision += 1

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id, "concept": self.concept, "type": self.type.value,
            "properties": self.properties,
            "relations": [r.__dict__ for r in self.relations],
            "source": self.source.__dict__,
            "confidence": self.confidence, "importance": self.importance,
            "creation_time": self.creation_time, "last_access": self.last_access,
            "last_update": self.last_update, "revision": self.revision,
            "status": self.status.value,
            "evolution_history": [e.__dict__ for e in self.evolution_history],
            "access_count": self.access_count,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> CognitiveObject:
        return cls(
            id=data["id"], concept=data["concept"],
            type=ObjectType(data["type"]),
            properties=data.get("properties", {}),
            relations=[Relation(**r) for r in data.get("relations", [])],
            source=SourceInfo(**data.get("source", {})),
            confidence=data.get("confidence", 0.5),
            importance=data.get("importance", 0.5),
            creation_time=data.get("creation_time", time.time()),
            last_access=data.get("last_access", time.time()),
            last_update=data.get("last_update", time.time()),
            revision=data.get("revision", 1),
            status=ObjectStatus(data.get("status", "active")),
            evolution_history=[EvolutionEvent(**e) for e in data.get("evolution_history", [])],
            access_count=data.get("access_count", 0),
        )
