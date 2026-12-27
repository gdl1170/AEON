"""Neural Observatory (Fase 1: infrastruttura event monitoring).

Observability layer that passively records cognitive activity from the
existing EventBus without touching the cognitive engine.

The engine is strictly untouched: this module only *subscribes* to events
already published on ``EventBus`` (via ``add_bridge``, the same additive hook
used by the SSE bridge) and turns them into ``NeuralActivityEvent`` records
(timestamp, module, region, type, intensity, duration, confidence, memory
reads/writes, reasoning depth).

Nothing here writes to the Knowledge Graph, memories or any engine module.
"""
from __future__ import annotations

import logging
import math
import time
import uuid
from collections import Counter, deque
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Set

log = logging.getLogger("aeon.neural_observatory")

# Cognitive regions as declared by the distributed model (cognitive_regions).
COGNITIVE_REGIONS = [
    "perception",
    "semantic_learning",
    "entity_recognition",
    "knowledge_acquisition",
    "validation",
    "memory_consolidation",
    "reasoning",
    "decision",
    "response_generation",
    "system",
]

# Best-effort module → cognitive region mapping (telemetry only).
_MODULE_REGION: Dict[str, str] = {
    "perception": "perception",
    "scanner": "perception",
    "file_parser": "perception",
    "cognitive_engine": "perception",
    "semantic_learning": "semantic_learning",
    "language_cognition": "semantic_learning",
    "language_acquisition": "semantic_learning",
    "concept_formation": "entity_recognition",
    "knowledge_extraction": "entity_recognition",
    "acquisition": "knowledge_acquisition",
    "knowledge_acquisition_engine": "knowledge_acquisition",
    "validation": "validation",
    "memory_consolidation": "memory_consolidation",
    "memory": "memory_consolidation",
    "reasoning": "reasoning",
    "reasoning_engine": "reasoning",
    "reasoning_module": "reasoning",
    "cognitive_router": "decision",
    "decision_engine": "decision",
    "response_generation": "response_generation",
    "response_composer": "response_generation",
    "language_generator": "response_generation",
}

# Event-type prefix → cognitive region (fallback when the module is unknown).
_TYPE_REGION: Dict[str, str] = {
    "perception": "perception",
    "language.word_learned": "semantic_learning",
    "language.concept_evolved": "semantic_learning",
    "concept": "entity_recognition",
    "memory": "memory_consolidation",
    "reasoning": "reasoning",
    "simulation": "reasoning",
    "cognitive.evaluated": "decision",
    "decision": "decision",
    "identity": "decision",
    "world_model": "decision",
    "response": "response_generation",
    "language.generated": "response_generation",
    "goal": "response_generation",
}

# Event-type prefix → memory channel classification (read/write).
_READ_PREFIXES = ("memory.retrieved", "memory.read", "retrieval", "query")
_WRITE_PREFIXES = ("memory.stored", "memory.consolidated", "concept.created",
                   "concept.updated", "concept.relation_added",
                   "knowledge_added", "state.changed", "learned")


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        f = float(value)
        if math.isfinite(f):
            return f
    except (TypeError, ValueError):
        pass
    return default


def _to_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


@dataclass
class NeuralActivityEvent:
    """A single cognitive activity observation.

    Pure observability: never influences the engine, only records it.
    """

    timestamp: float
    module_name: str
    cognitive_region: str
    event_type: str
    intensity: float = 0.5
    duration_ms: float = 0.0
    confidence: float = 0.5
    memory_reads: int = 0
    memory_writes: int = 0
    reasoning_depth: int = 0
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "timestamp": round(self.timestamp, 3),
            "module_name": self.module_name,
            "cognitive_region": self.cognitive_region,
            "event_type": self.event_type,
            "intensity": round(self.intensity, 3),
            "duration_ms": round(self.duration_ms, 3),
            "confidence": round(self.confidence, 3),
            "memory_reads": self.memory_reads,
            "memory_writes": self.memory_writes,
            "reasoning_depth": self.reasoning_depth,
        }

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "NeuralActivityEvent | None":
        if not data:
            return None
        try:
            return cls(
                id=str(data.get("id", "") or uuid.uuid4().hex[:12]),
                timestamp=float(data.get("timestamp", 0.0) or time.time()),
                module_name=str(data.get("module_name", "") or "unknown"),
                cognitive_region=str(data.get("cognitive_region", "") or "system"),
                event_type=str(data.get("event_type", "") or "custom"),
                intensity=float(data.get("intensity", 0.5) or 0.5),
                duration_ms=float(data.get("duration_ms", 0.0) or 0.0),
                confidence=float(data.get("confidence", 0.5) or 0.5),
                memory_reads=int(data.get("memory_reads", 0) or 0),
                memory_writes=int(data.get("memory_writes", 0) or 0),
                reasoning_depth=int(data.get("reasoning_depth", 0) or 0),
            )
        except (TypeError, ValueError):
            return None


def infer_region(module_name: str, event_type: str, data: Optional[Dict] = None) -> str:
    """Best-effort cognitive region for telemetry; never authoritative."""
    data = data or {}
    explicit = data.get("cognitive_region") or data.get("region")
    if explicit:
        return str(explicit)
    region = _MODULE_REGION.get((module_name or "").lower())
    if region:
        return region
    low = (event_type or "").lower()
    for prefix, mapped in _TYPE_REGION.items():
        if low.startswith(prefix):
            return mapped
    return "system"


class NeuralObservatoryService:
    """Passive collector of neural/cognitive activity.

    Responsibilities:
      * subscribes to the existing EventBus (additive bridge);
      * converts raw events into ``NeuralActivityEvent``;
      * keeps a circular buffer of the most recent activity;
      * keeps an (optional) rolling history for persistence/statistics;
      * aggregates statistics per module / region / event type;
      * notifies SSE subscribers of newly recorded activity.
    """

    def __init__(
        self,
        event_bus: Any = None,
        buffer_size: int = 2000,
        max_history: int = 20000,
    ) -> None:
        self._event_bus = event_bus
        self._running = False
        self._bridge_registered = False

        # Circular buffer: the most recent activity (default window for UI).
        self._buffer: deque = deque(maxlen=buffer_size)
        # Rolling history: everything recorded since start (bounded).
        self._history: deque = deque(maxlen=max_history)

        # Subscribers (SSE fan-out) notified synchronously on each record.
        self._subscribers: Set[Callable[[NeuralActivityEvent], None]] = set()

        # Incremental aggregates (cheap, never recomputed from scratch).
        self._by_module: Counter = Counter()
        self._by_region: Counter = Counter()
        self._by_type: Counter = Counter()
        self._by_priority: Counter = Counter()

        self._sum_intensity = 0.0
        self._sum_duration_ms = 0.0
        self._sum_confidence = 0.0
        self._sum_reads = 0
        self._sum_writes = 0
        self._sum_depth = 0

        self._started_at = time.time()
        self._total = 0
        self._dropped = 0

    # ── Lifecycle ──

    def start(self) -> "NeuralObservatoryService":
        """Register the EventBus bridge once (idempotent)."""
        if self._event_bus is None:
            return self
        self._running = True
        if not self._bridge_registered:
            try:
                self._event_bus.add_bridge(self._bridge)
                self._bridge_registered = True
                log.debug("NeuralObservatory: bridge registered")
            except Exception:
                log.warning("NeuralObservatory: bridge registration failed",
                            exc_info=True)
        return self

    def stop(self) -> None:
        self._running = False

    @property
    def is_running(self) -> bool:
        return self._running

    # ── Recording ──

    def record(
        self,
        module_name: str,
        event_type: str,
        cognitive_region: str = "",
        intensity: float = 0.5,
        duration_ms: float = 0.0,
        confidence: float = 0.5,
        memory_reads: int = 0,
        memory_writes: int = 0,
        reasoning_depth: int = 0,
        timestamp: Optional[float] = None,
    ) -> NeuralActivityEvent:
        """Record a single activity event (public API, also used by tests
        and by callers that want to publish observability data directly)."""
        event = NeuralActivityEvent(
            timestamp=timestamp if timestamp is not None else time.time(),
            module_name=str(module_name or "unknown"),
            cognitive_region=cognitive_region or infer_region(
                module_name, event_type),
            event_type=str(event_type or "custom"),
            intensity=max(0.0, min(1.0, _to_float(intensity, 0.5))),
            duration_ms=max(0.0, _to_float(duration_ms, 0.0)),
            confidence=max(0.0, min(1.0, _to_float(confidence, 0.5))),
            memory_reads=max(0, _to_int(memory_reads, 0)),
            memory_writes=max(0, _to_int(memory_writes, 0)),
            reasoning_depth=max(0, _to_int(reasoning_depth, 0)),
        )
        self._store(event)
        return event

    def _bridge(self, event: Any) -> None:
        """EventBus bridge: convert a raw bus event into activity."""
        if not self._running:
            return
        try:
            data = dict(getattr(event, "data", None) or {})
            source = str(getattr(event, "source", "") or "system")
            event_type = str(getattr(event, "type", "") or "custom")
            priority = getattr(event, "priority", None)
            priority_name = str(getattr(priority, "value", None) or priority or "normal")

            intensity = _to_float(data.get("intensity"))
            if intensity <= 0.0:
                intensity = _to_float(
                    data.get("strength", data.get("salience", data.get("impact_score"))))
            if intensity <= 0.0:
                intensity = {
                    "critical": 1.0, "high": 0.8, "normal": 0.5, "low": 0.3,
                }.get(priority_name, 0.5)

            confidence = _to_float(data.get("confidence"))
            if confidence <= 0.0:
                confidence = 0.9 if priority_name in ("critical", "high") else 0.5

            event_obj = NeuralActivityEvent(
                timestamp=_to_float(getattr(event, "timestamp", None), time.time()),
                module_name=source,
                cognitive_region=infer_region(source, event_type, data),
                event_type=event_type,
                intensity=intensity,
                duration_ms=max(0.0, _to_float(data.get("duration_ms"), 0.0)),
                confidence=max(0.0, min(1.0, confidence)),
                memory_reads=max(0, _to_int(
                    data.get("memory_reads", 0 if not event_type.startswith(("memory.", "retrieval")) else 1))),
                memory_writes=max(0, _to_int(
                    data.get("memory_writes", 1 if event_type.startswith(_WRITE_PREFIXES) else 0))),
                reasoning_depth=max(0, _to_int(data.get("reasoning_depth"), 0)),
            )
            self._store(event_obj)
            self._by_priority[priority_name] += 1
        except Exception:
            log.debug("NeuralObservatory: bridge conversion failed", exc_info=True)

    def _store(self, event: NeuralActivityEvent) -> None:
        self._buffer.append(event)
        self._history.append(event)
        self._by_module[event.module_name] += 1
        self._by_region[event.cognitive_region] += 1
        self._by_type[event.event_type] += 1
        self._sum_intensity += event.intensity
        self._sum_duration_ms += event.duration_ms
        self._sum_confidence += event.confidence
        self._sum_reads += event.memory_reads
        self._sum_writes += event.memory_writes
        self._sum_depth += event.reasoning_depth
        self._total += 1
        for handler in list(self._subscribers):
            try:
                handler(event)
            except Exception:
                log.debug("NeuralObservatory: subscriber failed", exc_info=True)

    # ── SSE subscription ──

    def subscribe(self, handler: Callable[[NeuralActivityEvent], None]) -> None:
        if callable(handler):
            self._subscribers.add(handler)

    def unsubscribe(self, handler: Callable[[NeuralActivityEvent], None]) -> None:
        self._subscribers.discard(handler)

    # ── Queries ──

    def recent(self, limit: int = 100) -> List[NeuralActivityEvent]:
        return list(self._buffer)[-limit:]

    def activity(
        self,
        limit: int = 100,
        module_name: Optional[str] = None,
        cognitive_region: Optional[str] = None,
        event_type: Optional[str] = None,
    ) -> List[NeuralActivityEvent]:
        items = self._history
        if module_name:
            items = [e for e in items if e.module_name == module_name]
        if cognitive_region:
            items = [e for e in items if e.cognitive_region == cognitive_region]
        if event_type:
            items = [e for e in items if e.event_type == event_type]
        return list(items)[-limit:]

    def stats(self, window: int = 200) -> Dict[str, Any]:
        recent = list(self._history)[-window:]
        n = len(recent)
        def avg(values):
            return (sum(values) / len(values)) if values else 0.0

        def per_key(key_fn):
            acc: Dict[str, Dict[str, float]] = {}
            for e in recent:
                k = key_fn(e)
                d = acc.setdefault(k, {"count": 0, "intensity": 0.0,
                                       "duration_ms": 0.0, "confidence": 0.0,
                                       "reads": 0, "writes": 0, "depth": 0})
                d["count"] += 1
                d["intensity"] += e.intensity
                d["duration_ms"] += e.duration_ms
                d["confidence"] += e.confidence
                d["reads"] += e.memory_reads
                d["writes"] += e.memory_writes
                d["depth"] += e.reasoning_depth
            for d in acc.values():
                c = max(1, d["count"])
                d["intensity"] = round(d["intensity"] / c, 3)
                d["duration_ms"] = round(d["duration_ms"] / c, 3)
                d["confidence"] = round(d["confidence"] / c, 3)
            return acc

        return {
            "uptime_seconds": round(time.time() - self._started_at, 1),
            "total": self._total,
            "history_size": len(self._history),
            "buffer_size": len(self._buffer),
            "window": n,
            "rate_per_second": round(n / max(1.0, time.time() - self._started_at), 3),
            "averages": {
                "intensity": round(avg([e.intensity for e in recent]), 3),
                "duration_ms": round(avg([e.duration_ms for e in recent]), 3),
                "confidence": round(avg([e.confidence for e in recent]), 3),
                "memory_reads": round(avg([e.memory_reads for e in recent]), 3),
                "memory_writes": round(avg([e.memory_writes for e in recent]), 3),
                "reasoning_depth": round(avg([e.reasoning_depth for e in recent]), 3),
            },
            "totals": {
                "memory_reads": self._sum_reads,
                "memory_writes": self._sum_writes,
                "reasoning_depth": self._sum_depth,
                "intensity": round(self._sum_intensity, 3),
                "duration_ms": round(self._sum_duration_ms, 3),
            },
            "by_module": dict(sorted(self._by_module.items(), key=lambda x: -x[1])),
            "by_region": dict(sorted(self._by_region.items(), key=lambda x: -x[1])),
            "by_event_type": dict(sorted(self._by_type.items(), key=lambda x: -x[1])[:25]),
            "by_priority": dict(self._by_priority),
            "regions_window": per_key(lambda e: e.cognitive_region),
            "modules_window": per_key(lambda e: e.module_name),
            "top_regions": [
                {"region": k, "count": v}
                for k, v in sorted(self._by_region.items(), key=lambda x: -x[1])[:10]
            ],
            "top_modules": [
                {"module": k, "count": v}
                for k, v in sorted(self._by_module.items(), key=lambda x: -x[1])[:10]
            ],
        }

    def modules(self) -> List[Dict[str, Any]]:
        return [
            {
                "module": name,
                "count": self._by_module[name],
                "region": infer_region(name, ""),
            }
            for name, _ in sorted(self._by_module.items(), key=lambda x: -x[1])
        ]

    def regions(self) -> List[Dict[str, Any]]:
        return [
            {"region": r, "count": self._by_region[r]}
            for r in COGNITIVE_REGIONS
            if self._by_region[r] > 0
        ]

    # ── Persistence (lightweight snapshot of the history) ──

    def to_dict(self) -> Dict[str, Any]:
        return {
            "events": [e.to_dict() for e in self._history],
            "buffer_size": self._buffer.maxlen,
            "max_history": self._history.maxlen,
            "total": self._total,
            "started_at": self._started_at,
        }

    def from_dict(self, data: Optional[Dict[str, Any]]) -> None:
        if not data:
            return
        for ed in (data.get("events") or []):
            event = NeuralActivityEvent.from_dict(ed)
            if event is not None:
                self._store(event)
        self._started_at = _to_float(data.get("started_at"), self._started_at)
        self._total = max(self._total, _to_int(data.get("total"), self._total))

    def get_state(self) -> Dict[str, Any]:
        """Uniform interface used by other observability layers."""
        return self.stats()
