from __future__ import annotations

import logging
import threading
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional

from core.error_handling import log_silent_error

log = logging.getLogger("aeon")


class EventPriority(str, Enum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    CRITICAL = "critical"


class EventType(str, Enum):
    COGNITIVE_THOUGHT = "cognitive.thought"
    COGNITIVE_LEARNED = "cognitive.learned"
    COGNITIVE_EVALUATED = "cognitive.evaluated"

    MEMORY_STORED = "memory.stored"
    MEMORY_RETRIEVED = "memory.retrieved"
    MEMORY_CONSOLIDATED = "memory.consolidated"
    MEMORY_FORGOTTEN = "memory.forgotten"

    LANGUAGE_UNDERSTOOD = "language.understood"
    LANGUAGE_GENERATED = "language.generated"
    LANGUAGE_WORD_LEARNED = "language.word_learned"
    LANGUAGE_CONCEPT_EVOLVED = "language.concept_evolved"

    REASONING_COMPLETED = "reasoning.completed"
    REASONING_DEDUCED = "reasoning.deduced"
    REASONING_INDUCED = "reasoning.induced"

    SIMULATION_RAN = "simulation.ran"
    SIMULATION_EVALUATED = "simulation.evaluated"

    CONCEPT_CREATED = "concept.created"
    CONCEPT_MERGED = "concept.merged"
    CONCEPT_UPDATED = "concept.updated"
    CONCEPT_RELATION_ADDED = "concept.relation_added"

    GOAL_CREATED = "goal.created"
    GOAL_COMPLETED = "goal.completed"
    GOAL_UPDATED = "goal.updated"

    IDENTITY_UPDATED = "identity.updated"
    IDENTITY_CREATED = "identity.created"
    IDENTITY_CONFLICT = "identity.conflict"
    IDENTITY_EVALUATED = "identity.evaluated"
    IDENTITY_IMPROVED = "identity.improved"
    WORLD_MODEL_CHANGED = "world_model.changed"
    ATTENTION_SHIFT = "attention.shift"

    MODULE_READY = "module.ready"
    MODULE_ERROR = "module.error"
    STATE_CHANGED = "state.changed"
    SYSTEM_TICK = "system.tick"

    CUSTOM = "custom"


@dataclass
class Event:
    id: str
    type: str
    source: str
    data: Dict[str, Any]
    priority: EventPriority = EventPriority.NORMAL
    timestamp: float = field(default_factory=time.time)
    correlation_id: Optional[str] = None
    target: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id[:8],
            "type": self.type,
            "source": self.source,
            "priority": self.priority.value,
            "timestamp": self.timestamp,
            "correlation_id": self.correlation_id[:8] if self.correlation_id else None,
            "target": self.target,
            "data_keys": list(self.data.keys()),
        }


class EventBus:
    def __init__(self, max_history: int = 10000):
        self._subscriptions: Dict[str, List[Callable]] = {}
        self._source_subscriptions: Dict[str, List[Callable]] = {}
        self._wildcard_subscriptions: List[Callable] = []
        self._history: List[Event] = []
        self._max_history = max_history
        self._bridges: List[Callable] = []
        # publish() may be called from executor threads (ask, cognitive runtime)
        # while the event loop publishes too; serialize dispatch/bridge fan-out.
        self._publish_lock = threading.RLock()

        self._fabric_bus = None
        self._evolution_collector = None
        self._neural_bus = None

    def bind_fabric_bus(self, fabric_bus: Any) -> None:
        self._fabric_bus = fabric_bus

    def bind_evolution_collector(self, collector: Any) -> None:
        self._evolution_collector = collector

    def bind_neural_bus(self, neural_bus: Any) -> None:
        self._neural_bus = neural_bus

    def publish(self, event_type: str, data: Dict[str, Any],
                source: str = "system",
                priority: EventPriority = EventPriority.NORMAL,
                target: Optional[str] = None,
                correlation_id: Optional[str] = None) -> Event:
        event = Event(
            id=str(uuid.uuid4()),
            type=event_type,
            source=source,
            data=data,
            priority=priority,
            target=target,
            correlation_id=correlation_id,
        )
        self._history.append(event)
        if len(self._history) > self._max_history:
            self._history = self._history[-self._max_history // 2:]

        with self._publish_lock:
            self._dispatch(event)
            self._bridge(event)
        return event

    def subscribe(self, event_type: Optional[str] = None,
                  source: Optional[str] = None,
                  handler: Optional[Callable] = None) -> None:
        if handler is None:
            return
        # Idempotent subscription: re-running an init/reset path (e.g.
        # StateManager._init_router after reset()) must never register the
        # same handler twice, otherwise every canonical event is delivered
        # twice and the continuity/evolution ledgers double-count it.
        if event_type is None and source is None:
            if handler not in self._wildcard_subscriptions:
                self._wildcard_subscriptions.append(handler)
        elif source is not None:
            handlers = self._source_subscriptions.setdefault(source, [])
            if handler not in handlers:
                handlers.append(handler)
        else:
            handlers = self._subscriptions.setdefault(event_type, [])
            if handler not in handlers:
                handlers.append(handler)

    def unsubscribe(self, event_type: str, handler: Callable) -> None:
        handlers = self._subscriptions.get(event_type, [])
        if handler in handlers:
            handlers.remove(handler)

    def query(self, event_type: Optional[str] = None,
              source: Optional[str] = None,
              limit: int = 100) -> List[Event]:
        results = self._history
        if event_type:
            results = [e for e in results if e.type == event_type]
        if source:
            results = [e for e in results if e.source == source]
        return results[-limit:]

    def get_statistics(self) -> Dict[str, Any]:
        type_counts: Dict[str, int] = {}
        source_counts: Dict[str, int] = {}
        for e in self._history:
            type_counts[e.type] = type_counts.get(e.type, 0) + 1
            source_counts[e.source] = source_counts.get(e.source, 0) + 1
        return {
            "total_events": len(self._history),
            "subscribers": (len(self._subscriptions)
                            + len(self._source_subscriptions)
                            + len(self._wildcard_subscriptions)),
            "event_types": dict(sorted(type_counts.items(), key=lambda x: -x[1])[:20]),
            "sources": dict(sorted(source_counts.items(), key=lambda x: -x[1])[:10]),
            "has_fabric_bridge": self._fabric_bus is not None,
            "has_evolution_bridge": self._evolution_collector is not None,
            "has_neural_bridge": self._neural_bus is not None,
        }

    def add_bridge(self, bridge_fn: Callable) -> None:
        self._bridges.append(bridge_fn)

    def clear(self) -> None:
        self._history.clear()
        self._subscriptions.clear()
        self._source_subscriptions.clear()
        self._wildcard_subscriptions.clear()

    def _dispatch(self, event: Event) -> None:
        for handler in self._subscriptions.get(event.type, []):
            try:
                handler(event)
            except Exception:
                log.warning("EventBus handler error for %s", event.type, exc_info=True)
        for handler in self._source_subscriptions.get(event.source, []):
            try:
                handler(event)
            except Exception:
                log.warning("EventBus source handler error for %s", event.source, exc_info=True)
        for handler in self._wildcard_subscriptions:
            try:
                handler(event)
            except Exception:
                log.warning("EventBus wildcard handler error", exc_info=True)

    def _bridge(self, event: Event) -> None:
        if self._fabric_bus and hasattr(self._fabric_bus, 'publish'):
            try:
                from core.cognitive_fabric_models import CognitiveFabricEvent
                from core.cognitive_fabric_models import EventPriority as FabricPriority
                fp = FabricPriority.NORMAL
                if event.priority == EventPriority.HIGH:
                    fp = FabricPriority.HIGH
                elif event.priority == EventPriority.CRITICAL:
                    fp = FabricPriority.CRITICAL
                fe = CognitiveFabricEvent(
                    event_id=event.id,
                    timestamp=event.timestamp,
                    source_module=event.source,
                    target_module=event.target,
                    event_type=event.type,
                    priority=fp,
                    correlation_id=event.correlation_id,
                    before_state={},
                    proposed_state=event.data,
                    confidence=event.data.get("confidence", 0.5),
                    metadata={},
                )
                self._fabric_bus.publish(fe)
            except Exception as exc:
                log_silent_error("event_bus", "internal", exc=exc)

        if self._evolution_collector and hasattr(self._evolution_collector, 'publish'):
            try:
                self._evolution_collector.publish(
                    component=event.source,
                    event_type=event.type,
                    after_state=event.data,
                    confidence=event.data.get("confidence", 1.0),
                    source="event_bus",
                )
            except Exception as exc:
                log_silent_error("event_bus", "internal", exc=exc)

        if self._neural_bus and hasattr(self._neural_bus, 'send'):
            try:
                self._neural_bus.send(
                    sender="event_bus",
                    receiver=event.target or "system",
                    message_type=event.type,
                    strength=event.data.get("confidence", 0.5),
                    concept=event.type,
                    payload=event.data,
                )
            except Exception as exc:
                log_silent_error("event_bus", "internal", exc=exc)

        for bridge_fn in self._bridges:
            try:
                bridge_fn(event)
            except Exception as exc:
                log_silent_error("event_bus", "internal", exc=exc)

    def get_state(self) -> Dict[str, Any]:
        return self.get_statistics()
