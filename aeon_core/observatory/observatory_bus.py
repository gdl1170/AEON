from __future__ import annotations
import time
import threading
from typing import Any, Callable, Optional
from .observatory_event import ObservatoryEvent, EventSeverity


class CognitiveEventBus:

    def __init__(self, max_events: int = 10000):
        self.events: list[ObservatoryEvent] = []
        self.max_events = max_events
        self._subscribers: list[Callable[[ObservatoryEvent], None]] = []
        self._lock = threading.Lock()

    def emit(self, event_type: str, source_module: str, payload: dict = None,
             confidence: float = 0.5, impact: float = 0.0,
             severity: EventSeverity = EventSeverity.INFO) -> ObservatoryEvent:
        event = ObservatoryEvent(
            event_type=event_type,
            source_module=source_module,
            payload=payload or {},
            confidence=confidence,
            impact=impact,
            severity=severity,
        )
        with self._lock:
            self.events.append(event)
            if len(self.events) > self.max_events:
                self.events.pop(0)
            for sub in self._subscribers:
                try:
                    sub(event)
                except Exception:
                    pass
        return event

    def subscribe(self, callback: Callable[[ObservatoryEvent], None]):
        with self._lock:
            self._subscribers.append(callback)

    def unsubscribe(self, callback: Callable[[ObservatoryEvent], None]):
        with self._lock:
            if callback in self._subscribers:
                self._subscribers.remove(callback)

    def by_type(self, event_type: str) -> list[ObservatoryEvent]:
        return [e for e in self.events if e.event_type == event_type]

    def by_source(self, source_module: str) -> list[ObservatoryEvent]:
        return [e for e in self.events if e.source_module == source_module]

    def by_severity(self, severity: EventSeverity) -> list[ObservatoryEvent]:
        return [e for e in self.events if e.severity == severity]

    def recent(self, n: int = 50) -> list[ObservatoryEvent]:
        return self.events[-n:]

    def timeline(self, limit: int = 100) -> list[dict]:
        return [e.to_dict() for e in self.events[-limit:]]

    def stats(self) -> dict:
        if not self.events:
            return {"total_events": 0}
        type_counts = {}
        for e in self.events:
            type_counts[e.event_type] = type_counts.get(e.event_type, 0) + 1
        sev_counts = {}
        for e in self.events:
            sev_counts[e.severity.value] = sev_counts.get(e.severity.value, 0) + 1
        return {
            "total_events": len(self.events),
            "by_type": type_counts,
            "by_severity": sev_counts,
            "avg_impact": sum(e.impact for e in self.events[-100:]) / max(len(self.events[-100:]), 1),
        }

    def clear(self):
        with self._lock:
            self.events.clear()
