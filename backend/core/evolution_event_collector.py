from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, Dict, List, Optional, Set

from core.error_handling import log_silent_error


class EventType(str, Enum):
    KNOWLEDGE_ADDED = "knowledge_added"
    KNOWLEDGE_UPDATED = "knowledge_updated"
    KNOWLEDGE_REMOVED = "knowledge_removed"
    CONCEPT_CREATED = "concept_created"
    CONCEPT_MERGED = "concept_merged"
    CONCEPT_SPLIT = "concept_split"
    RELATION_CREATED = "relation_created"
    RELATION_UPDATED = "relation_updated"
    MEMORY_CONSOLIDATED = "memory_consolidated"
    MEMORY_FORGOTTEN = "memory_forgotten"
    REASONING_COMPLETED = "reasoning_completed"
    SIMULATION_EXECUTED = "simulation_executed"
    CAPABILITY_INSTALLED = "capability_installed"
    CAPABILITY_IMPROVED = "capability_improved"
    CAPABILITY_DEPRECATED = "capability_deprecated"
    IDENTITY_UPDATED = "identity_updated"
    WORLD_MODEL_CHANGED = "world_model_changed"
    LEARNING_COMPLETED = "learning_completed"
    GOAL_CREATED = "goal_created"
    GOAL_COMPLETED = "goal_completed"
    DECISION_MADE = "decision_made"
    ATTENTION_SHIFT = "attention_shift"
    ONTOLOGY_EVOLVED = "ontology_evolved"
    PROCEDURE_CREATED = "procedure_created"
    PROCEDURE_EXECUTED = "procedure_executed"
    ADAPTATION_RECORDED = "adaptation_recorded"
    NODE_CREATED = "node_created"
    NODE_REMOVED = "node_removed"
    SYSTEM_RESET = "system_reset"
    # System lifecycle events (uppercase names, matching the strings emitted
    # by the system wiring; each carries a `status` field on the event).
    SYSTEM_SECURITY_CHECK = "SYSTEM_SECURITY_CHECK"
    CRYPTO_HEALTH_CHECK = "CRYPTO_HEALTH_CHECK"
    PERCEPTION_STARTED = "PERCEPTION_STARTED"
    PERCEPTION_STOPPED = "PERCEPTION_STOPPED"
    SOURCE_ADAPTER_ERROR = "SOURCE_ADAPTER_ERROR"
    SHUTDOWN_COMPLETE = "SHUTDOWN_COMPLETE"
    CUSTOM = "custom"


@dataclass
class EvolutionEvent:
    id: str
    timestamp: float
    component: str
    event_type: str
    before_state: Dict = field(default_factory=dict)
    after_state: Dict = field(default_factory=dict)
    impact_score: float = 0.0
    confidence: float = 1.0
    source: str = "system"
    author: str = "aeon"
    metadata: Dict = field(default_factory=dict)
    parent_id: Optional[str] = None
    status: str = "ok"

    def to_dict(self) -> Dict:
        return {
            "id": self.id[:8],
            "timestamp": self.timestamp,
            "component": self.component,
            "event_type": self.event_type,
            "status": self.status,
            "impact_score": round(self.impact_score, 3),
            "confidence": round(self.confidence, 3),
            "source": self.source,
            "parent_id": self.parent_id[:8] if self.parent_id else None,
            "age": round(time.time() - self.timestamp, 1),
            "summary": self._summary(),
        }

    def _summary(self) -> str:
        changes = []
        for k in self.after_state:
            if k not in self.before_state:
                changes.append(f"{k} added")
            elif self.before_state.get(k) != self.after_state.get(k):
                changes.append(f"{k} changed")
        removed = [k for k in self.before_state if k not in self.after_state]
        for k in removed:
            changes.append(f"{k} removed")
        return f"{self.event_type}: {', '.join(changes[:3])}" if changes else self.event_type


class EventSubscription:
    def __init__(self, callback: Callable, event_types: Optional[Set[str]] = None,
                 components: Optional[Set[str]] = None):
        self.callback = callback
        self.event_types = event_types
        self.components = components

    def matches(self, event: EvolutionEvent) -> bool:
        if self.event_types and event.event_type not in self.event_types:
            return False
        if self.components and event.component not in self.components:
            return False
        return True


class EvolutionEventCollector:
    def __init__(self, max_events: int = 10000):
        self.events: List[EvolutionEvent] = []
        self._subscriptions: List[EventSubscription] = []
        self._max_events = max_events
        self._event_counters: Dict[str, int] = {}
        self._component_counters: Dict[str, int] = {}

    def publish(self, component: str, event_type: str,
                before_state: Dict = None, after_state: Dict = None,
                impact_score: float = 0.0, confidence: float = 1.0,
                source: str = "system", metadata: Dict = None,
                parent_id: Optional[str] = None, status: str = "ok") -> str:
        eid = str(uuid.uuid4())[:12]
        event = EvolutionEvent(
            id=eid, timestamp=time.time(), component=component,
            event_type=event_type,
            before_state=before_state or {},
            after_state=after_state or {},
            impact_score=impact_score, confidence=confidence,
            source=source, metadata=metadata or {},
            parent_id=parent_id, status=status,
        )
        self.events.append(event)
        self._trim()

        self._event_counters[event_type] = self._event_counters.get(event_type, 0) + 1
        self._component_counters[component] = self._component_counters.get(component, 0) + 1

        for sub in self._subscriptions:
            if sub.matches(event):
                try:
                    sub.callback(event)
                except Exception as exc:
                    log_silent_error("evolution_event_collector", "internal", exc=exc)
        return eid

    def subscribe(self, callback: Callable, event_types: Optional[List[str]] = None,
                  components: Optional[List[str]] = None) -> None:
        self._subscriptions.append(EventSubscription(
            callback=callback,
            event_types=set(event_types) if event_types else None,
            components=set(components) if components else None,
        ))

    def query(self, event_type: Optional[str] = None,
              component: Optional[str] = None,
              since: Optional[float] = None,
              until: Optional[float] = None,
              limit: int = 100) -> List[EvolutionEvent]:
        results = self.events
        if event_type:
            results = [e for e in results if e.event_type == event_type]
        if component:
            results = [e for e in results if e.component == component]
        if since:
            results = [e for e in results if e.timestamp >= since]
        if until:
            results = [e for e in results if e.timestamp <= until]
        return sorted(results, key=lambda e: e.timestamp, reverse=True)[:limit]

    def get_timeline(self, granularity: str = "all",
                     limit: int = 500) -> List[EvolutionEvent]:
        return self.query(limit=limit)

    def get_statistics(self) -> Dict:
        return {
            "total_events": len(self.events),
            "event_types": dict(sorted(self._event_counters.items(), key=lambda x: -x[1])[:20]),
            "components": dict(sorted(self._component_counters.items(), key=lambda x: -x[1])[:20]),
            "timespan": {
                "earliest": self.events[0].timestamp if self.events else 0,
                "latest": self.events[-1].timestamp if self.events else 0,
                "duration": round(self.events[-1].timestamp - self.events[0].timestamp, 1) if len(self.events) > 1 else 0,
            },
            "event_rate": round(len(self.events) / max(1, (
                self.events[-1].timestamp - self.events[0].timestamp
            )), 2) if len(self.events) > 1 else 0,
        }

    def get_events_by_component(self, component: str, limit: int = 50) -> List[EvolutionEvent]:
        return self.query(component=component, limit=limit)

    def _trim(self) -> None:
        if len(self.events) > self._max_events:
            self.events = self.events[-self._max_events:]

    def clear(self) -> None:
        self.events.clear()
        self._event_counters.clear()
        self._component_counters.clear()

    def get_state(self) -> Dict:
        return self.get_statistics()
