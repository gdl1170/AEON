"""Episodic Memory (Architecture: separation of learning and response).

Episodic memory stores *conversation events only*: user questions,
assistant answers, feedback, corrections, commands and retrieval events.
It is the raw log from which the Knowledge Acquisition Engine derives
learning candidates; it never stores knowledge triples and never feeds
the response engine directly with assertions.
"""
from __future__ import annotations

import logging
import os
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

log = logging.getLogger("aeon")

EVENT_USER_QUESTION = "user_question"
EVENT_SYSTEM_ANSWER = "system_answer"
EVENT_FEEDBACK = "feedback"
EVENT_CORRECTION = "correction"
EVENT_COMMAND = "command"
EVENT_RETRIEVAL = "retrieval"
EVENT_LEARNING = "learning"
EVENT_INTERACTION = "interaction"

VALID_EVENT_TYPES = {
    EVENT_USER_QUESTION, EVENT_SYSTEM_ANSWER, EVENT_FEEDBACK,
    EVENT_CORRECTION, EVENT_COMMAND, EVENT_RETRIEVAL,
    EVENT_LEARNING, EVENT_INTERACTION,
}


@dataclass
class EpisodicEvent:
    """One raw conversation event. Content is opaque text: no triples here."""

    id: str = ""
    event_type: str = EVENT_INTERACTION
    actor: str = "user"  # user | system
    content: str = ""
    confidence: float = 0.5
    context: Dict[str, Any] = field(default_factory=dict)
    timestamp: float = 0.0

    def __post_init__(self) -> None:
        if not self.id:
            self.id = uuid.uuid4().hex[:12]
        if not self.timestamp:
            self.timestamp = time.time()
        if self.event_type not in VALID_EVENT_TYPES:
            self.event_type = EVENT_INTERACTION

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "event_type": self.event_type,
            "actor": self.actor,
            "content": self.content[:4000],
            "confidence": round(self.confidence, 3),
            "context": self.context,
            "timestamp": self.timestamp,
        }

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "EpisodicEvent | None":
        if not data:
            return None
        return cls(
            id=data.get("id", ""),
            event_type=data.get("event_type", EVENT_INTERACTION),
            actor=data.get("actor", "user"),
            content=data.get("content", ""),
            confidence=data.get("confidence", 0.5),
            context=data.get("context", {}),
            timestamp=data.get("timestamp", 0.0),
        )


class EpisodicMemory:
    """Append-only event log of conversation events."""

    def __init__(self, max_events: int = 5000, persist_max: Optional[int] = None):
        self._events: List[EpisodicEvent] = []
        self.max_events = max_events
        if persist_max is None:
            persist_max = int(os.environ.get("AEON_EPISODIC_PERSIST_MAX", "1000") or "1000")
        self.persist_max = max(1, min(persist_max, self.max_events))

    # ── Public API (append-only) ──

    def record(
        self,
        event_type: str,
        content: str,
        actor: str = "user",
        confidence: float = 0.5,
        context: Optional[Dict[str, Any]] = None,
    ) -> EpisodicEvent:
        event = EpisodicEvent(
            event_type=event_type,
            actor=actor,
            content=(content or "")[:4000],
            confidence=max(0.0, min(1.0, confidence)),
            context=context or {},
        )
        self._events.append(event)
        self._trim()
        return event

    def get(self, event_id: str) -> Optional[EpisodicEvent]:
        for event in self._events:
            if event.id == event_id:
                return event
        return None

    def recent(self, limit: int = 50) -> List[EpisodicEvent]:
        return self._events[-limit:]

    def by_type(self, event_type: str, limit: int = 100) -> List[EpisodicEvent]:
        out = [e for e in self._events if e.event_type == event_type]
        return out[-limit:]

    def count(self, event_type: Optional[str] = None) -> int:
        if event_type is None:
            return len(self._events)
        return sum(1 for e in self._events if e.event_type == event_type)

    def stats(self) -> Dict[str, Any]:
        by_type: Dict[str, int] = {}
        for e in self._events:
            by_type[e.event_type] = by_type.get(e.event_type, 0) + 1
        return {
            "total": len(self._events),
            "by_type": by_type,
        }

    # ── Persistence ──

    def to_dict(self) -> Dict[str, Any]:
        events = self._events[-self.persist_max:]
        if len(self._events) > len(events):
            log.warning(
                "EpisodicMemory: persisting only last %d of %d events "
                "(truncation is silent unless AEON_EPISODIC_PERSIST_MAX is raised).",
                len(events), len(self._events),
            )
        return {
            "max_events": self.max_events,
            "persist_max": self.persist_max,
            "events": [e.to_dict() for e in events],
        }

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "EpisodicMemory":
        memory = cls(max_events=(data or {}).get("max_events", 5000))
        for ed in (data or {}).get("events", []):
            event = EpisodicEvent.from_dict(ed)
            if event is not None:
                memory._events.append(event)
        return memory

    def _trim(self) -> None:
        if len(self._events) <= self.max_events:
            return
        self._events = self._events[len(self._events) - self.max_events:]
