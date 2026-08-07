"""Neural Observatory (Fase 2: Cognitive Metrics).

Analysis layer built *on top of* ``NeuralObservatoryService``. It transforms
the raw ``NeuralActivityEvent`` stream into three families of cognitive
metrics without touching the cognitive engine:

  * ActivationMetrics  -> rate, avg intensity, peaks, module timing,
                          activation frequency, most-active modules, flows.
  * MemoryMetrics      -> per memory store (working/episodic/semantic/
                          reasoning/candidate): reads, writes, hits, misses,
                          growth, latency.
  * ReasoningMetrics   -> reasoning depth, hypotheses, deductions,
                          simulations, validations, avg confidence.

The engine is stateless (each access recomputes over the observatory's
rolling window) and is subscribed to the observatory for SSE fan-out.
"""
from __future__ import annotations

import logging
from collections import Counter, defaultdict, deque
from typing import Any, Deque, Dict, List, Optional, Tuple

log = logging.getLogger("aeon.neural_metrics")

# Cognitive memory stores represented in the metrics (ordered).
MEMORY_TYPES = [
    "working_memory",
    "episodic_memory",
    "semantic_memory",
    "reasoning_memory",
    "candidate_knowledge",
]

# Best-effort module/cognitive-region -> memory store attribution.
# The observatory only receives module/region strings; exact internal store
# assignment is impossible, so we rely on the strongest textual match.
_MEMORY_KEYWORDS: List[Tuple[str, List[str]]] = [
    ("working_memory", ["working_memory", "working", "cognitive_memory_controller"]),
    ("episodic_memory", ["episodic"]),
    ("semantic_memory", ["semantic_graph", "semantic_memory", "semantic", "ontology"]),
    ("reasoning_memory", ["reasoning_memory", "reasoning"]),
    ("candidate_knowledge", ["candidate_knowledge", "candidate", "acquisition", "candidate_store"]),
]

# event_type -> I/O & hit/miss classification (best-effort).
_READ_MARKERS = ("memory.retrieved", "memory.read", "retrieval", "lookup", "query", ".load")
_WRITE_MARKERS = ("memory.stored", "memory.consolidate", "memory.write", "concept.created",
                  "concept.updated", "concept.relation_added", "knowledge_added",
                  "candidate.added", "candidate.submitted", "learned", "state.changed")
_HIT_MARKERS = ("retrieved", ".hit", "found", "matched", "query_hit")
_MISS_MARKERS = ("miss", "not_found", "notfound", "failed", "absent", "missed", "rejected")

# event_type -> reasoning operation classification.
_HYPOTHESIS_MARKERS = ("hypoth", "assumpt", "proposal", "conjectur")
_DEDUCTION_MARKERS = ("deduc", "infer", "entail", "conclude")
_SIMULATION_MARKERS = ("simul", "counterfactual", "scenario")
_VALIDATION_MARKERS = ("valid", "confirm", "verify", "check", "evaluated")

_PEAK_THRESHOLD = 0.75


def _mean(values: List[float]) -> float:
    return round(sum(values) / len(values), 3) if values else 0.0


def _memory_type_of(event: Any) -> Optional[str]:
    """Return the best-effort memory store for a single activity event."""
    name = (getattr(event, "module_name", "") or "").lower()
    region = (getattr(event, "cognitive_region", "") or "").lower()
    etype = (getattr(event, "event_type", "") or "").lower()
    haystack = f"{name} {region}".strip()
    for store, keywords in _MEMORY_KEYWORDS:
        for kw in keywords:
            if kw in haystack:
                return store
    # Fall back to event_type when it names the store directly.
    for store, keywords in _MEMORY_KEYWORDS:
        if any(kw in etype for kw in keywords):
            return store
    return None


def _has_any(text: str, markers: Tuple[str, ...]) -> bool:
    return any(m in text for m in markers)


class ActivationMetrics:
    """Mostly computed from the observatory window; pure view over events."""

    def __init__(self, events: List[Any]) -> None:
        self._events = events

    def compute(self) -> Dict[str, Any]:
        events = self._events
        if not events:
            return self._empty()
        count = len(events)
        span = max(1e-3, events[-1].timestamp - events[0].timestamp)
        rate = count / span

        avg_intensity = _mean([e.intensity for e in events])
        avg_duration = _mean([e.duration_ms for e in events])
        max_intensity = max(e.intensity for e in events)

        # Activity peaks: samples that are local maxima and above threshold,
        # plus a global toggle so a single hot window is flagged.
        peaks = self._detect_peaks(events)
        peak_count = len(peaks)

        # Per-module timing and activation frequency.
        durations: Dict[str, List[float]] = defaultdict(list)
        activation: Counter = Counter()
        region_activation: Counter = Counter()
        for e in events:
            durations[e.module_name].append(e.duration_ms)
            activation[e.module_name] += 1
            region_activation[e.cognitive_region] += 1

        avg_module_time = {m: _mean(v) for m, v in durations.items()}
        total = max(1, count)
        module_frequency = {
            m: round(c / total, 4) for m, c in sorted(activation.items(), key=lambda x: -x[1])
        }
        most_active = [
            {"module": m, "count": c, "frequency": round(c / total, 4)}
            for m, c in sorted(activation.items(), key=lambda x: -x[1])[:10]
        ]
        flows, loop_ratio = self._module_flows(events)

        return {
            "events": count,
            "span_seconds": round(span, 3),
            "events_per_second": round(rate, 3),
            "avg_intensity": avg_intensity,
            "max_intensity": max_intensity,
            "avg_duration_ms": avg_duration,
            "peak_count": peak_count,
            "peaks": peaks,
            "module_activation": dict(activation),
            "region_activation": {k: v for k, v in sorted(region_activation.items(), key=lambda x: -x[1])},
            "module_frequency": module_frequency,
            "avg_module_time_ms": avg_module_time,
            "most_active_modules": most_active,
            "module_flows": flows,
            "flow_loop_ratio": round(loop_ratio, 3),
        }

    @staticmethod
    def _detect_peaks(events: List[Any], threshold: float = _PEAK_THRESHOLD) -> List[Dict[str, Any]]:
        peaks: List[Dict[str, Any]] = []
        for i, e in enumerate(events):
            prev_i = i - 1 if i > 0 else 0
            next_i = i + 1 if i < len(events) - 1 else i
            is_local_max = (e.intensity >= events[prev_i].intensity and
                            e.intensity >= events[next_i].intensity)
            if e.intensity >= threshold and (is_local_max or len(events) == 1):
                peaks.append({
                    "timestamp": round(e.timestamp, 3),
                    "module": e.module_name,
                    "intensity": round(e.intensity, 3),
                    "event_type": e.event_type,
                })
        peaks.sort(key=lambda p: p["intensity"], reverse=True)
        return peaks[:10]

    @staticmethod
    def _module_flows(events: List[Any]) -> Tuple[List[Dict[str, Any]], float]:
        flows: Counter = Counter()
        loops = 0
        prev = None
        for e in events:
            if prev is not None:
                flows[(prev.module_name, e.module_name)] += 1
                if prev.module_name == e.module_name:
                    loops += 1
            prev = e
        pairs = len(events) - 1
        loop_ratio = (loops / pairs) if pairs > 0 else 0.0
        top_flows = [
            {"source": s, "target": t, "count": c}
            for (s, t), c in sorted(flows.items(), key=lambda x: -x[1])[:12]
        ]
        return top_flows, loop_ratio

    @staticmethod
    def _empty() -> Dict[str, Any]:
        return {
            "events": 0, "span_seconds": 0.0, "events_per_second": 0.0,
            "avg_intensity": 0.0, "max_intensity": 0.0, "avg_duration_ms": 0.0,
            "peak_count": 0, "peaks": [], "module_activation": {},
            "region_activation": {}, "module_frequency": {},
            "avg_module_time_ms": {}, "most_active_modules": [],
            "module_flows": [], "flow_loop_ratio": 0.0,
        }


class MemoryMetrics:
    """Per-store read/write/hit/miss/growth/latency over an event window."""

    def __init__(self, events: List[Any], max_history: int = 0) -> None:
        self._events = events
        self._max_history = max_history  # for growth: absolute written volume tracked

    def compute(self) -> Dict[str, Any]:
        stores: Dict[str, Dict[str, float]] = {
            t: {"reads": 0, "writes": 0, "hits": 0, "misses": 0,
                "ops": 0, "latency_ms": 0.0, "events": 0}
            for t in MEMORY_TYPES
        }
        read_events: Counter = Counter()
        write_events: Counter = Counter()
        for e in self._events:
            s = _memory_type_of(e)
            if s is None:
                continue
            row = stores[s]
            row["events"] += 1
            row["ops"] += 1
            row["reads"] += e.memory_reads
            row["writes"] += e.memory_writes
            row["latency_ms"] += e.duration_ms
            etype = (e.event_type or "").lower()
            is_miss = _has_any(etype, _MISS_MARKERS)
            is_hit = _has_any(etype, _HIT_MARKERS) or (
                e.memory_reads > 0 and _has_any(etype, _READ_MARKERS)
            )
            # Miss takes precedence: "found" is a substring of "not_found".
            if is_hit and not is_miss:
                row["hits"] += 1
            elif is_miss:
                row["misses"] += 1
            if e.memory_writes > 0:
                write_events[s] += e.memory_writes
            if e.memory_reads > 0:
                read_events[s] += e.memory_reads

        per_store: Dict[str, Any] = {}
        for s, row in stores.items():
            if row["events"] == 0:
                per_store[s] = self._empty_store(s)
                continue
            reads = int(row["reads"])
            writes = int(row["writes"])
            hits = int(row["hits"])
            misses = int(row["misses"])
            ops = int(max(1, row["ops"]))
            growth = writes - reads
            per_store[s] = {
                "reads": reads,
                "writes": writes,
                "hits": hits,
                "misses": misses,
                "hit_rate": round(hits / max(hits + misses, 1), 3),
                "miss_rate": round(misses / max(hits + misses, 1), 3),
                "read_events": read_events[s],
                "write_events": write_events[s],
                "growth": growth,
                "net_change": growth,
                "avg_latency_ms": round(row["latency_ms"] / ops, 3),
                "events": int(row["events"]),
            }

        total_reads = sum(v["reads"] for v in per_store.values())
        total_writes = sum(v["writes"] for v in per_store.values())
        total_hits = sum(v["hits"] for v in per_store.values())
        total_misses = sum(v["misses"] for v in per_store.values())

        return {
            "stores": per_store,
            "totals": {
                "reads": total_reads,
                "writes": total_writes,
                "hits": total_hits,
                "misses": total_misses,
                "hit_rate": round(total_hits / max(total_hits + total_misses, 1), 3),
                "growth": total_writes - total_reads,
            },
        }

    @staticmethod
    def _empty_store(name: str) -> Dict[str, Any]:
        return {
            "reads": 0, "writes": 0, "hits": 0, "misses": 0,
            "hit_rate": 0.0, "miss_rate": 0.0, "read_events": 0,
            "write_events": 0, "growth": 0, "net_change": 0,
            "avg_latency_ms": 0.0, "events": 0,
        }


class ReasoningMetrics:
    """Reasoning statistics over an event window."""

    def __init__(self, events: List[Any]) -> None:
        self._events = events

    def compute(self) -> Dict[str, Any]:
        counter = Counter()
        depths: List[int] = []
        confs: List[float] = []
        for e in self._events:
            etype = (e.event_type or "").lower()
            source = (e.module_name or "").lower()
            region = (e.cognitive_region or "").lower()

            # Operation counters scan all events (a validation produced by a
            # validation/acquisition module still counts as a validation).
            if _has_any(etype, _HYPOTHESIS_MARKERS):
                counter["hypotheses"] += 1
            if _has_any(etype, _DEDUCTION_MARKERS):
                counter["deductions"] += 1
            if _has_any(etype, _SIMULATION_MARKERS):
                counter["simulations"] += 1
            if _has_any(etype, _VALIDATION_MARKERS):
                counter["validations"] += 1

            is_reasoning = (
                region == "reasoning" or "reasoning" in source or e.reasoning_depth > 0
            )
            if not is_reasoning:
                continue
            depths.append(e.reasoning_depth)
            confs.append(e.confidence)
            counter["reasoning_events"] += 1

        total_reasoning = len(depths)
        return {
            "reasoning_events": total_reasoning,
            "avg_depth": _mean(depths),
            "max_depth": max(depths) if depths else 0,
            "depth_distribution": dict(sorted(Counter(depths).items())),
            "hypotheses": counter["hypotheses"],
            "deductions": counter["deductions"],
            "simulations": counter["simulations"],
            "validations": counter["validations"],
            "avg_confidence": _mean(confs),
            "min_confidence": round(min(confs), 3) if confs else 0.0,
            "max_confidence": round(max(confs), 3) if confs else 0.0,
        }


class NeuralMetricsEngine:
    """Facade that transforms the observatory's activity window into the
    three metric families and supports SSE snapshot export."""

    def __init__(self, observatory: Any, window: int = 500) -> None:
        self.observatory = observatory
        self.window = window
        self._recent_timestamps: Deque[float] = deque(maxlen=2000)
        self._total_events = 0

    def _events(self, limit: Optional[int] = None) -> List[Any]:
        try:
            return list(self.observatory.activity(limit=limit or self.window)) or []
        except Exception:
            return []

    def note(self, event: Any) -> None:
        """Called for every new activity event (SSE trigger)."""
        self._total_events += 1
        self._recent_timestamps.append(getattr(event, "timestamp", 0.0))

    def lifetime_rate(self) -> float:
        """Events/second since the engine started observing."""
        if len(self._recent_timestamps) < 2:
            return 0.0
        span = max(1e-3, self._recent_timestamps[-1] - self._recent_timestamps[0])
        return round(len(self._recent_timestamps) / span, 3)

    def activation(self) -> Dict[str, Any]:
        return ActivationMetrics(self._events()).compute()

    def memory(self) -> Dict[str, Any]:
        return MemoryMetrics(self._events()).compute()

    def reasoning(self) -> Dict[str, Any]:
        return ReasoningMetrics(self._events()).compute()

    def snapshot(self) -> Dict[str, Any]:
        return {
            "activation": self.activation(),
            "memory": self.memory(),
            "reasoning": self.reasoning(),
            "lifetime": {
                "total_observed": self._total_events,
                "rate_per_second": self.lifetime_rate(),
            },
            "timestamp": self._events()[-1].timestamp if self._events() else 0.0,
        }
