from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class EventType(Enum):
    OBJECT_CREATED = "object_created"
    OBJECT_UPDATED = "object_updated"
    OBJECT_MERGED = "object_merged"
    OBJECT_SPLIT = "object_split"
    OBJECT_FORGOTTEN = "object_forgotten"
    OBJECT_LINKED = "object_linked"
    OBJECT_UNLINKED = "object_unlinked"
    OBJECT_VALIDATED = "object_validated"
    OBJECT_REJECTED = "object_rejected"
    RELATION_CREATED = "relation_created"
    RELATION_REMOVED = "relation_removed"
    MEMORY_CONSOLIDATED = "memory_consolidated"
    MEMORY_DECAYED = "memory_decayed"
    CONFLICT_DETECTED = "conflict_detected"
    KNOWLEDGE_GAP_DETECTED = "knowledge_gap_detected"
    IDENTITY_UPDATED = "identity_updated"
    INFERENCE_GENERATED = "inference_generated"
    ETHICS_REJECTED = "ethics_rejected"
    ETHICS_WARNING = "ethics_warning"
    ETHICS_EVALUATION_COMPLETED = "ethics_evaluation_completed"
    EXPERIENCE_LOGGED = "experience_logged"
    GOAL_UPDATED = "goal_updated"
    METACOGNITION_UPDATED = "metacognition_updated"
    PROTOCOL_COMPLETED = "protocol_completed"


@dataclass
class CognitiveEvent:
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    timestamp: float = field(default_factory=time.time)
    type: EventType = EventType.EXPERIENCE_LOGGED
    source: str = ""
    object_id: str = ""
    object_concept: str = ""
    description: str = ""
    details: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "timestamp": self.timestamp,
            "type": self.type.value,
            "source": self.source,
            "object_id": self.object_id,
            "object_concept": self.object_concept,
            "description": self.description,
            "details": self.details,
        }


class EventLog:
    def __init__(self, capacity: int = 5000):
        self._events: List[CognitiveEvent] = []
        self._capacity = capacity

    def append(self, event: CognitiveEvent) -> None:
        self._events.append(event)
        if len(self._events) > self._capacity:
            self._events.pop(0)

    def get_all(self) -> List[CognitiveEvent]:
        return list(self._events)

    def get_recent(self, n: int = 100) -> List[CognitiveEvent]:
        return self._events[-n:]

    def filter(self, event_type: Optional[EventType] = None,
               object_id: Optional[str] = None,
               min_confidence: Optional[float] = None) -> List[CognitiveEvent]:
        results = self._events
        if event_type:
            results = [e for e in results if e.type == event_type]
        if object_id:
            results = [e for e in results if e.object_id == object_id]
        return results

    def clear(self) -> None:
        self._events.clear()

    def size(self) -> int:
        return len(self._events)

    def to_dict(self, limit: int = 500) -> List[dict]:
        return [e.to_dict() for e in self._events[-limit:]]
