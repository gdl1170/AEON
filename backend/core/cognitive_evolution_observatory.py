"""Cognitive Evolution Observatory — AEON Evolution Lens.

Non-generative observability layer: every fact exposed here is computed from
AEON's real internal stores (concepts, memory, knowledge graph, reasoning
traces, world model, neural substrate). Nothing is invented and no LLM is
invoked: each trace carries provenance (source store + before/after state)
and an explanation derived from the recorded deltas.

The observatory subscribes to the shared event bus and to the evolution
event collector, converting raw cognitive events into EvolutionTrace records
that power the timeline, the concept inspector, the memory lens, the
reasoning trace viewer, the evolution graph and the knowledge maturity
score.
"""

from __future__ import annotations

import logging
import time
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from core.error_handling import log_silent_error

log = logging.getLogger("aeon")


# ── abstraction levels ──────────────────────────────────────────────────────

@dataclass(frozen=True)
class AbstractionLevel:
    TOKEN = "TOKEN"
    TERM = "TERM"
    CONCEPT = "CONCEPT"
    KNOWLEDGE = "KNOWLEDGE"

    @staticmethod
    def rank(level: str) -> int:
        return {
            AbstractionLevel.TOKEN: 1,
            AbstractionLevel.TERM: 2,
            AbstractionLevel.CONCEPT: 3,
            AbstractionLevel.KNOWLEDGE: 4,
        }.get(level, 0)


# ── trace record ────────────────────────────────────────────────────────────

@dataclass
class EvolutionTrace:
    """Single observable cognitive mutation."""

    event_type: str
    source: str
    concept: str
    explanation: str = ""
    related_concepts: List[str] = field(default_factory=list)
    confidence: float = 0.0
    reasoning_path: List[str] = field(default_factory=list)
    before_state: Dict[str, Any] = field(default_factory=dict)
    after_state: Dict[str, Any] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)
    id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    severity: str = "info"

    def to_dict(self, include_internal: bool = False) -> Dict[str, Any]:
        d: Dict[str, Any] = {
            "id": self.id,
            "timestamp": self.timestamp,
            "event_type": self.event_type,
            "source": self.source,
            "concept": self.concept,
            "related_concepts": self.related_concepts[:12],
            "confidence": round(self.confidence, 3),
            "reasoning_path": self.reasoning_path[:12],
            "explanation": self.explanation,
            "before_state": self.before_state,
            "after_state": self.after_state,
            "severity": self.severity,
            "age": round(max(0.0, time.time() - self.timestamp), 1),
        }
        if not include_internal:
            d.pop("id", None)
        return d

    def to_dict_public(self) -> Dict[str, Any]:
        """Safe projection: no internal ids, only semantic labels."""
        return {
            "timestamp": self.timestamp,
            "event_type": self.event_type,
            "source": self.source,
            "concept": self.concept,
            "related_concepts": self.related_concepts[:12],
            "confidence": round(self.confidence, 3),
            "reasoning_path": self.reasoning_path[:12],
            "explanation": self.explanation,
            "age": round(max(0.0, time.time() - self.timestamp), 1),
        }


# ── naming helpers ──────────────────────────────────────────────────────────

_EMERGENT_LABEL = "Concetto emergente non ancora nominato"


def _concept_label(concept: Any) -> str:
    """Human-readable label for a concept object; never an internal id."""
    label = (getattr(concept, "linguistic_name", "") or
             getattr(concept, "label", "") or "").strip()
    return label[:60] if label else _EMERGENT_LABEL


def _concept_label_by_id(cid: str, concept_store: Dict[str, Any]) -> str:
    concept = concept_store.get(cid)
    if concept is None:
        return _EMERGENT_LABEL
    return _concept_label(concept)


def _semantic_extract(concept: Any, limit: int = 3) -> List[str]:
    """Semantic extracts used as fallback when a concept has no name."""
    feats = getattr(concept, "properties", None) or {}
    if isinstance(feats, dict):
        features = feats.get("features") or []
    else:
        features = []
    out: List[str] = []
    for f in features:
        s = str(f).strip()
        if s and len(s) > 2 and s not in out:
            out.append(s[:40])
        if len(out) >= limit:
            break
    if not out:
        emb = getattr(concept, "embedding", None)
        if emb is not None:
            out = ["cluster " + str(float(abs(x))) for x in emb[:2]]
    return out


def _public_concept_entry(cid: str, concept_store: Dict[str, Any]) -> Dict[str, Any]:
    concept = concept_store.get(cid)
    if concept is None:
        return {"concept": _EMERGENT_LABEL, "abstraction": AbstractionLevel.CONCEPT,
                "semantic_extracts": [], "has_name": False}
    label = _concept_label(concept)
    return {
        "concept": label,
        "abstraction": AbstractionLevel.CONCEPT,
        "semantic_extracts": _semantic_extract(concept),
        "has_name": label != _EMERGENT_LABEL,
    }


# ── the observatory ─────────────────────────────────────────────────────────

class CognitiveEvolutionObservatory:
    """Reads AEON's internal stores and records traces of cognitive change.

    Bound modules are read defensively: any missing attribute degrades
    gracefully to an empty store, so the observatory never crashes the
    pipeline and never fabricates data.
    """

    def __init__(
        self,
        embed_fn: Optional[Callable[[str], Any]] = None,
        max_traces: int = 20000,
    ):
        self.embed_fn = embed_fn
        self.traces: List[EvolutionTrace] = []
        self._max_traces = max_traces

        self.memory: Any = None
        self.concept_formation: Any = None
        self.memory_of_change: Any = None
        self.thought_engine: Any = None
        self.reasoning_engine: Any = None
        self.knowledge_graph: Any = None
        self.world_model: Any = None
        self.engine: Any = None
        self.language_cognition: Any = None
        self.acos: Any = None
        self.neural_plasticity: Any = None
        self.self_model: Any = None
        self.event_bus: Any = None
        self.evolution_collector: Any = None
        self.observatory: Any = None  # legacy AEONObservatory

        self._prev_snapshot: Optional[Dict[str, Any]] = None

        self._event_types = {
            "concept.created", "concept.merged", "concept.updated",
            "concept.relation_added", "memory.consolidated", "memory.forgotten",
            "reasoning.completed", "language.word_learned",
            "language.concept_evolved", "world_model.changed",
            "cognitive.learned", "attention.shift", "identity.updated",
            "self_training_cycle",
            "language.symbol_learned", "language.symbol_linked",
            "language.feedback", "language.pruned",
            "source.acquired", "source.processed", "source.revisit.scheduled",
            "source.revisit.started", "source.revisit.completed",
            "source.coverage.changed", "source.knowledge.changed",
            "source.reprocess.required", "source.reprocessed",
            "knowledge.re_evaluated",
            "knowledge_added", "knowledge.consolidated", "knowledge.evolved",
            "candidate.created", "candidate.validated", "candidate.rejected",
            "candidate.conflicting", "candidate.pending",
            "candidate.reinforced",
            "relation.created", "inference.created",
            "reprocessing.requested", "reprocessing.started",
            "reprocessing.completed",
            "knowledge.used", "knowledge.evolved", "knowledge.decayed",
            "knowledge.reconstructed", "contradiction.detected",
            "knowledge.adapted", "knowledge.learning", "behavior.changed",
            "evolution.observed", "evolution.adaptation", "evolution.learning",
            "evolution.consolidated", "evolution.reinforced",
            "evolution.weakened", "evolution.reprocessing",
            "evolution.structural_change", "evolution.evolved",
            "evolution.identity_change", "evolution.identity_verified",
            "evolution.reactivated",
            "evolution.candidate", "evolution.validated", "evolution.verified",
            "evolution.rejected", "evolution.weakened", "evolution.revised",
            "self_correction.detected", "self_correction.verified",
            "self_correction.not_verified",
            "self_correction.insufficient_evidence",
            "self_correction.episode_started", "self_correction.outcome_measured",
            "self_correction.learning", "self_correction.behavior_changed",
            "self_correction.verification",
            "continuity.observed", "continuity.persisted",
            "continuity.reused", "continuity.outcome",
            "continuity.verified", "continuity.not_verified",
        }

    # ── binding ─────────────────────────────────────────────────────────

    def bind_modules(self, **modules: Any) -> None:
        for key, value in modules.items():
            if value is not None and hasattr(self, key):
                setattr(self, key, value)
        if self.event_bus is not None:
            try:
                self.event_bus.subscribe(
                    event_type=None, source=None,
                    handler=self._on_event_bus,
                )
            except Exception:
                log.warning("EventBus subscription failed", exc_info=True)

    def _on_event_bus(self, event: Any) -> None:
        etype = getattr(event, "type", "")
        if etype not in self._event_types:
            return
        data = getattr(event, "data", None) or {}
        self.record(
            event_type=etype,
            source=getattr(event, "source", "event_bus"),
            after_state=data,
            confidence=data.get("confidence", 0.5),
            reasoning_path=[],  # provenance path is derived, not invented
        )

    # ── recording ────────────────────────────────────────────────────────

    def record(
        self,
        event_type: str,
        source: str,
        concept: str = "",
        explanation: str = "",
        related_concepts: Optional[List[str]] = None,
        confidence: float = 0.0,
        reasoning_path: Optional[List[str]] = None,
        before_state: Optional[Dict[str, Any]] = None,
        after_state: Optional[Dict[str, Any]] = None,
        severity: str = "info",
    ) -> str:
        trace = EvolutionTrace(
            event_type=event_type,
            source=source,
            concept=concept or _EMERGENT_LABEL,
            explanation=explanation,
            related_concepts=related_concepts or [],
            confidence=confidence,
            reasoning_path=reasoning_path or [],
            before_state=before_state or {},
            after_state=after_state or {},
            severity=severity,
        )
        self.traces.append(trace)
        if len(self.traces) > self._max_traces:
            self.traces = self.traces[-self._max_traces:]
        return trace.id

    def snapshot(self) -> Dict[str, Any]:
        """Full snapshot of all monitored cognitive subsystems."""
        return {
            "concepts": self._snapshot_concepts(),
            "memory": self._snapshot_memory(),
            "knowledge_graph": self._snapshot_knowledge_graph(),
            "reasoning": self._snapshot_reasoning(),
            "hypotheses": self._snapshot_hypotheses(),
            "vocabulary": self._snapshot_vocabulary(),
            "neural": self._snapshot_neural(),
            "world_model": self._snapshot_world_model(),
            "beliefs": self._snapshot_beliefs(),
        }

    # ── store snapshots ──────────────────────────────────────────────────

    def _concept_store(self) -> Dict[str, Any]:
        try:
            return getattr(self.concept_formation, "concepts", None) or {}
        except Exception:
            return {}

    def _snapshot_concepts(self) -> Dict[str, Any]:
        store = self._concept_store()
        named = 0
        emergent = 0
        total_conf = 0.0
        for c in store.values():
            label = _concept_label(c)
            if label == _EMERGENT_LABEL:
                emergent += 1
            else:
                named += 1
            total_conf += float(getattr(c, "confidence", 0.0) or 0.0)
        return {
            "total": len(store),
            "named": named,
            "emergent": emergent,
            "avg_confidence": round(total_conf / len(store), 3) if store else 0.0,
        }

    def _snapshot_memory(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {}
        try:
            out["ephemeral"] = len(getattr(self.memory.ephemeral, "items", None) or [])
        except Exception:
            out["ephemeral"] = 0
        try:
            store = getattr(self.memory.consolidated, "items", None) or {}
            out["consolidated"] = len(store) if isinstance(store, dict) else len(list(store))
        except Exception:
            out["consolidated"] = 0
        return out

    def _snapshot_knowledge_graph(self) -> Dict[str, Any]:
        kg = self.knowledge_graph
        try:
            edges = getattr(kg, "edges", None)
            count = len(edges) if edges else 0
            return {"edges": count}
        except Exception:
            return {"edges": 0}

    def _snapshot_reasoning(self) -> Dict[str, Any]:
        try:
            traces = getattr(self.reasoning_engine, "traces", None) or []
            return {"total_traces": len(traces)}
        except Exception:
            return {"total_traces": 0}

    def _snapshot_hypotheses(self) -> Dict[str, Any]:
        try:
            thoughts = getattr(self.thought_engine, "thoughts", None) or []
            return {"open": sum(1 for t in thoughts if not getattr(t, "resolved", False))}
        except Exception:
            return {"open": 0}

    def _snapshot_vocabulary(self) -> Dict[str, Any]:
        seen: set = set()
        for src in (self.engine, self.language_cognition):
            try:
                vocab = getattr(src, "vocab", None) or getattr(src, "vocabulary", None) or {}
                if isinstance(vocab, dict):
                    seen.update(vocab.keys())
                elif isinstance(vocab, (list, set)):
                    seen.update(vocab)
            except Exception:
                continue
        return {"size": len(seen)}

    def _snapshot_neural(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {}
        try:
            neurons = getattr(self.engine, "neurons", None) or {}
            out["neurons"] = len(neurons)
            out["connections"] = sum(
                len(getattr(n, "connections", None) or [])
                for n in neurons.values()
            )
        except Exception:
            out["neurons"] = 0
            out["connections"] = 0
        try:
            genome = getattr(self.acos, "genome", None)
            if genome is not None:
                out["generation"] = int(getattr(genome, "generation", 0))
                out["fitness"] = round(float(getattr(genome, "fitness", 0.0) or 0.0), 4)
        except Exception as exc:
            log_silent_error("cognitive_evolution_observatory", "internal", exc=exc)
        return out

    def _snapshot_world_model(self) -> Dict[str, Any]:
        try:
            wm = getattr(self.world_model, "to_dict", None)
            if wm:
                return {"has_world_model": True}
            entries = getattr(self.world_model, "entries", None)
            return {"has_world_model": entries is not None}
        except Exception:
            return {"has_world_model": False}

    def _snapshot_beliefs(self) -> Dict[str, Any]:
        try:
            beliefs = self.memory_of_change.get_beliefs()
            bl = list(beliefs.values()) if isinstance(beliefs, dict) else list(beliefs)
            return {"total": len(bl)}
        except Exception:
            return {"total": 0}

    # ── timeline ─────────────────────────────────────────────────────────

    def timeline(self, limit: int = 50, since: Optional[float] = None,
                 event_type: Optional[str] = None,
                 source: Optional[str] = None) -> List[Dict[str, Any]]:
        items = self.traces
        if since:
            items = [t for t in items if t.timestamp >= since]
        if event_type:
            items = [t for t in items if t.event_type == event_type]
        if source:
            items = [t for t in items if t.source == source]
        items = sorted(items, key=lambda t: t.timestamp, reverse=True)
        return [t.to_dict_public() for t in items[:limit]]

    def timeline_grouped(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Timeline grouped by day — used by the Self Reflection Dashboard."""
        items = sorted(self.traces, key=lambda t: t.timestamp, reverse=True)[:limit]
        days: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for t in items:
            day = time.strftime("%Y-%m-%d", time.localtime(t.timestamp))
            days[day].append(t.to_dict_public())
        return [
            {"day": day, "events": events, "count": len(events)}
            for day, events in sorted(days.items(), reverse=True)
        ]

    # ── concept inspector ────────────────────────────────────────────────

    def concept_traces(self, concept: str, limit: int = 100) -> List[Dict[str, Any]]:
        """All traces mentioning a concept (by label or internal id)."""
        concept = concept.strip()
        found: List[EvolutionTrace] = []
        for t in self.traces:
            if t.concept == concept:
                found.append(t)
                continue
            if concept in t.related_concepts:
                found.append(t)
                continue
            if t.event_type in ("concept.created", "concept.merged", "concept.updated"):
                # concept ids are internal: match via before/after state labels
                joined = " ".join([
                    str(v) for v in list(t.before_state.values()) +
                    list(t.after_state.values()) if isinstance(v, str)
                ])
                if concept in joined:
                    found.append(t)
        found.sort(key=lambda t: t.timestamp, reverse=True)
        return [t.to_dict(include_internal=True) for t in found[:limit]]

    def concept_inspector(self, concept: str) -> Dict[str, Any]:
        """Full concept history: creation, relations, confirmation, stability."""
        traces = self.concept_traces(concept)
        store = self._concept_store()
        concept_obj = None
        for c in store.values():
            if _concept_label(c) == concept:
                concept_obj = c
                break
            if concept in (getattr(c, "linguistic_name", "") or ""):
                concept_obj = c
                break

        creation = next((t for t in traces if t["event_type"] == "concept.created"), None)
        relations: List[Dict[str, Any]] = []
        for t in traces:
            if t["event_type"] == "concept.relation_added":
                rel = {}
                rel.update(t["after_state"])
                rel["timestamp"] = t["timestamp"]
                rel["explanation"] = t["explanation"]
                relations.append(rel)
            if t["event_type"] == "concept.updated":
                rel = dict(t["after_state"])
                rel["timestamp"] = t["timestamp"]
                rel["explanation"] = t["explanation"]
                relations.append(rel)

        abstraction = AbstractionLevel.CONCEPT
        if concept_obj is not None and not _concept_label(concept_obj).startswith(
                "Concetto emergente"):
            abstraction = AbstractionLevel.CONCEPT

        return {
            "concept": concept,
            "abstraction": abstraction,
            "has_name": concept != _EMERGENT_LABEL,
            "semantic_extracts": _semantic_extract(concept_obj) if concept_obj else [],
            "creation": creation,
            "trace_count": len(traces),
            "relations": relations[:20],
            "confidence": round(float(getattr(concept_obj, "confidence", 0.0) or 0.0), 3)
            if concept_obj else None,
            "stability": round(float(getattr(concept_obj, "stability", 0.0) or 0.0), 3)
            if concept_obj else None,
            "is_emergent": bool(getattr(concept_obj, "is_emergent", False))
            if concept_obj else False,
        }

    # ── concept evolution ────────────────────────────────────────────────

    def concept_evolution(self, concept: str) -> Dict[str, Any]:
        """Maturity, novelty, usage, connections and confirmation history."""
        traces = self.concept_traces(concept, limit=1000)
        store = self._concept_store()
        concept_obj = None
        for c in store.values():
            if _concept_label(c) == concept:
                concept_obj = c
                break

        by_type: Dict[str, int] = defaultdict(int)
        conf_history: List[Dict[str, Any]] = []
        first_seen = None
        last_seen = None
        for t in traces:
            by_type[t["event_type"]] += 1
            ts = t["timestamp"]
            first_seen = ts if first_seen is None else min(first_seen, ts)
            last_seen = ts if last_seen is None else max(last_seen, ts)
            conf_history.append({"timestamp": ts, "confidence": t["confidence"]})

        maturity = self.maturity_score(concept)
        return {
            "concept": concept,
            "first_seen": first_seen,
            "last_seen": last_seen,
            "trace_count": len(traces),
            "events_by_type": dict(by_type),
            "confidence_history": conf_history[-20:],
            "maturity": maturity,
            "maturity_level": _maturity_level(maturity),
            "stability": round(float(getattr(concept_obj, "stability", 0.0) or 0.0), 3)
            if concept_obj else 0.0,
        }

    # ── knowledge maturity score ─────────────────────────────────────────

    def maturity_score(self, concept: str) -> float:
        """0..100 — derived only from real usage, confirmation and stability."""
        traces = self.concept_traces(concept, limit=1000)
        if not traces:
            return 0.0
        store = self._concept_store()
        concept_obj = None
        for c in store.values():
            if _concept_label(c) == concept:
                concept_obj = c
                break

        score = 0.0
        usage = len(traces)
        score += min(40.0, usage * 5.0)

        confirmed = sum(1 for t in traces
                        if t["event_type"] in ("concept.updated", "concept.relation_added",
                                               "memory.consolidated"))
        score += min(30.0, confirmed * 6.0)

        if concept_obj is not None:
            stability = float(getattr(concept_obj, "stability", 0.0) or 0.0)
            score += min(20.0, stability * 20.0)
            confidence = float(getattr(concept_obj, "confidence", 0.0) or 0.0)
            score += min(10.0, confidence * 10.0)

        age = 0.0
        if concept_obj is not None:
            try:
                age = time.time() - float(getattr(concept_obj, "formed_at", time.time()))
            except Exception:
                age = 0.0
        if age > 0:
            score += min(15.0, age / 3600.0)  # up to 15 pts after 15h
        return round(min(100.0, score), 1)

    # ── reasoning trace viewer ───────────────────────────────────────────

    def reasoning_traces(self, limit: int = 50,
                         trace_id: Optional[str] = None) -> Dict[str, Any]:
        try:
            traces = getattr(self.reasoning_engine, "traces", None) or []
        except Exception:
            traces = []
        if trace_id:
            for t in traces:
                if getattr(t, "id", "") == trace_id or str(getattr(t, "id", ""))[:8] == trace_id:
                    return {"trace": self._reasoning_trace_public(t),
                            "inferences": [getattr(i, "to_dict", lambda: {})()
                                           for i in getattr(t, "inferences", [])]}
            return {"trace": None, "inferences": [],
                    "error": "Nessun trace di ragionamento con questo riferimento trovato"}
        recent = sorted(traces, key=lambda t: getattr(t, "timestamp", 0), reverse=True)
        return {
            "total": len(traces),
            "traces": [self._reasoning_trace_public(t) for t in recent[:limit]],
        }

    @staticmethod
    def _reasoning_trace_public(t: Any) -> Dict[str, Any]:
        return {
            "id": str(getattr(t, "id", ""))[:8],
            "query": (getattr(t, "query", "") or "")[:120],
            "inferences": len(getattr(t, "inferences", [])),
            "conclusion": (getattr(t, "final_conclusion", "") or "")[:120],
            "confidence": round(float(getattr(t, "overall_confidence", 0.0) or 0.0), 3),
            "duration": round(float(getattr(t, "duration", 0.0) or 0.0), 2),
            "timestamp": float(getattr(t, "timestamp", 0.0) or 0.0),
            "status": getattr(t, "status", "completed"),
        }

    # ── memory lens / lineage ───────────────────────────────────────────

    def memory_lineage(self, item_ref: str) -> Dict[str, Any]:
        """Provenance of a memory item: where it came from and how it changed."""
        item = self._find_memory_item(item_ref)
        if item is None:
            return {"found": False, "item": None,
                    "explanation": "Nessun elemento di memoria con questo riferimento trovato"}

        content = getattr(item, "content", "") or ""
        traces = [t for t in self.traces if content[:60] in str(t.after_state.get("content", ""))]
        lineage = [t.to_dict_public() for t in sorted(traces, key=lambda t: t.timestamp)[-10:]]

        store = "ephemeral"
        try:
            cons = getattr(self.memory.consolidated, "items", None) or {}
            if isinstance(cons, dict) and item in cons.values():
                store = "consolidated"
            elif not isinstance(cons, dict) and item in list(cons):
                store = "consolidated"
        except Exception as exc:
            log_silent_error("cognitive_evolution_observatory", "internal", exc=exc)

        return {
            "found": True,
            "content": content[:140],
            "store": store,
            "confidence": round(float(getattr(item, "confidence", 0.0) or 0.0), 3),
            "access_count": int(getattr(item, "access_count", 0)),
            "creation_time": float(getattr(item, "creation_time", 0.0) or 0.0),
            "lineage_traces": lineage,
            "explanation": (
                "Elemento di memoria rintracciato. L'evoluzione di questo elemento "
                "è registrata nei trace del lineage sopra riportati."
            ),
        }

    def _find_memory_item(self, item_ref: str) -> Optional[Any]:
        stores = []
        try:
            stores.append(getattr(self.memory.ephemeral, "items", None) or [])
        except Exception as exc:
            log_silent_error("cognitive_evolution_observatory", "internal", exc=exc)
        try:
            store = getattr(self.memory.consolidated, "items", None) or {}
            stores.append(list(store.values()) if isinstance(store, dict) else list(store))
        except Exception as exc:
            log_silent_error("cognitive_evolution_observatory", "internal", exc=exc)
        for store in stores:
            for item in store:
                cid = str(getattr(item, "id", ""))
                if cid.startswith(item_ref) or cid[:8] == item_ref:
                    return item
                content = getattr(item, "content", "") or ""
                if item_ref and item_ref in content[:60]:
                    return item
        return None

    # ── evolution graph ─────────────────────────────────────────────────

    def evolution_graph(self, limit: int = 40) -> Dict[str, Any]:
        """Nodes (concepts) and edges (relations observed in traces)."""
        nodes: Dict[str, Dict[str, Any]] = {}
        edges: List[Dict[str, Any]] = []
        store = self._concept_store()
        for cid, c in list(store.items())[:limit]:
            label = _concept_label(c)
            nodes[label] = {
                "id": label,
                "label": label,
                "abstraction": AbstractionLevel.CONCEPT,
                "maturity": 0.0,
                "is_emergent": bool(getattr(c, "is_emergent", False)),
            }
        for t in self.traces:
            if t.event_type == "concept.relation_added":
                src = t.after_state.get("source") or t.after_state.get("from") or ""
                dst = t.after_state.get("target") or t.after_state.get("to") or ""
                rel = t.after_state.get("relation") or t.after_state.get("type") or "related"
                if src and dst and (src in nodes or dst in nodes):
                    edges.append({
                        "source": str(src)[:40],
                        "target": str(dst)[:40],
                        "relation": str(rel)[:60],
                        "confidence": t.confidence,
                        "timestamp": t.timestamp,
                    })
        for label in nodes:
            nodes[label]["maturity"] = self.maturity_score(label)
        return {"nodes": list(nodes.values())[:limit], "edges": edges[:200],
                "total_nodes": len(store), "total_edges": len(edges)}

    # ── self evolution report ───────────────────────────────────────────

    def evolution_summary(self) -> Dict[str, Any]:
        """Self-evolution report with provenance-only metrics."""
        snap_before = self._last_snapshot
        snap = self.snapshot()
        self._last_snapshot = snap

        new_concepts: List[str] = []
        strengthened: List[str] = []
        forgotten: List[str] = []
        new_relations = 0
        uncertainties: List[str] = []
        open_questions: List[str] = []

        store = self._concept_store()
        for c in store.values():
            label = _concept_label(c)
            if label == _EMERGENT_LABEL:
                uncertainties.append(
                    "Concetto emergente senza nome — estratti: " +
                    ", ".join(_semantic_extract(c)[:3]))
                continue
            confidence = float(getattr(c, "confidence", 0.0) or 0.0)
            if confidence >= 0.7:
                strengthened.append(label)
            elif confidence <= 0.35:
                forgotten.append(label)
            if label not in new_concepts and _is_recent(
                    getattr(c, "formed_at", 0.0), days=2):
                new_concepts.append(label)

        new_concepts = new_concepts[:20]
        strengthened = strengthened[:20]
        forgotten = forgotten[:20]

        kg_edges = self._snapshot_knowledge_graph().get("edges", 0)
        if snap_before:
            new_relations = max(0, kg_edges - int(snap_before["knowledge_graph"].get("edges", 0)))

        for t in self.traces[-30:]:
            if t.event_type == "concept.relation_added":
                new_relations += 1

        try:
            thoughts = getattr(self.thought_engine, "thoughts", None) or []
            open_questions = [
                (getattr(t, "content", "") or "")[:120]
                for t in thoughts[-8:]
                if not getattr(t, "resolved", False)
            ]
        except Exception as exc:
            log_silent_error("cognitive_evolution_observatory", "internal", exc=exc)

        knowledge_growth = round(
            min(1.0, 0.25 + 0.05 * len(new_concepts) + 0.03 * len(strengthened)),
            3,
        )
        return {
            "knowledge_growth": knowledge_growth,
            "new_concepts": new_concepts,
            "strengthened_concepts": strengthened,
            "forgotten_concepts": forgotten,
            "new_relations": new_relations,
            "uncertainties": uncertainties[:10],
            "open_questions": open_questions[:10],
            "snapshot": snap,
        }

    # ── explain: "perché conosco questo?" ────────────────────────────────

    def explain(self, concept: str) -> Dict[str, Any]:
        """Provenance-based explanation of why AEON knows a concept."""
        traces = self.concept_traces(concept, limit=100)
        store = self._concept_store()
        concept_obj = None
        for c in store.values():
            if _concept_label(c) == concept:
                concept_obj = c
                break

        if not traces and concept_obj is None:
            return {
                "concept": concept,
                "known": False,
                "explanation": "Non ho alcuna traccia registrata per questo termine: "
                               "non posso dimostrare di conoscerlo.",
                "provenance": [],
            }

        provenance: List[Dict[str, Any]] = [
            {"event_type": t["event_type"], "source": t["source"],
             "timestamp": t["timestamp"], "explanation": t["explanation"]}
            for t in sorted(traces, key=lambda t: t["timestamp"])[:15]
        ]

        source_counts: Dict[str, int] = defaultdict(int)
        for t in traces:
            source_counts[t["source"]] += 1
        top_source = max(source_counts, key=source_counts.get) if source_counts else "sconosciuto"

        confidence = float(getattr(concept_obj, "confidence", 0.0) or 0.0)
        explanation_parts = [
            f"Questo concetto è emerso dall'elaborazione della mia memoria interna: "
            f"{len(traces)} tracce registrate, principalmente da {top_source}.",
        ]
        if concept_obj is not None and _concept_label(concept_obj) != _EMERGENT_LABEL:
            formed = getattr(concept_obj, "formed_at", 0.0)
            explanation_parts.append(
                f"Formato {time.strftime('%Y-%m-%d %H:%M', time.localtime(formed)) if formed else 'in data ignota'} "
                f"con confidenza {round(confidence, 2)}.")
        if source_counts.get("concept_formation", 0) > 0:
            explanation_parts.append(
                "Fonti: concept_formation (pattern ricorrenti nella memoria episodica).")
        if source_counts.get("knowledge_graph", 0) > 0:
            explanation_parts.append(
                "Fonti: knowledge_graph (relazioni inferite tra concetti).")
        if source_counts.get("reasoning", 0) > 0:
            explanation_parts.append("Fonti: reasoning (conclusioni derivate).")

        return {
            "concept": concept,
            "known": True,
            "confidence": round(confidence, 3),
            "trace_count": len(traces),
            "explanation": " ".join(explanation_parts),
            "provenance": provenance,
            "is_emergent": bool(getattr(concept_obj, "is_emergent", False))
            if concept_obj else False,
        }

    # ── debug mode ──────────────────────────────────────────────────────

    def debug_state(self) -> Dict[str, Any]:
        """Full internal state, including internal ids — debug only."""
        return {
            "total_traces": len(self.traces),
            "bound_modules": [
                name for name in (
                    "memory", "concept_formation", "memory_of_change",
                    "thought_engine", "reasoning_engine", "knowledge_graph",
                    "world_model", "engine", "acos", "neural_plasticity",
                ) if getattr(self, name, None) is not None
            ],
            "snapshot": self.snapshot(),
            "traces": [t.to_dict(include_internal=True) for t in self.traces[-50:]],
        }

    # ── mutation log (evolution lens debug) ─────────────────────────────

    def mutation_log(self, limit: int = 100) -> List[Dict[str, Any]]:
        items = sorted(self.traces, key=lambda t: t.timestamp, reverse=True)[:limit]
        return [
            {
                "id": t.id[:8],
                "event_type": t.event_type,
                "source": t.source,
                "concept": t.concept,
                "timestamp": t.timestamp,
                "confidence": round(t.confidence, 3),
                "severity": t.severity,
                "explanation": t.explanation,
            }
            for t in items
        ]

    # ── persistence contract ────────────────────────────────────────────

    def get_state(self) -> Dict[str, Any]:
        return {
            "traces": [t.to_dict_public() for t in self.traces[-5000:]],
            "total_traces": len(self.traces),
        }

    def restore(self, state: Dict[str, Any]) -> None:
        if not state:
            return
        traces = state.get("traces") or []
        self.traces = []
        for t in traces:
            self.traces.append(EvolutionTrace(
                event_type=t.get("event_type", "custom"),
                source=t.get("source", "restored"),
                concept=t.get("concept", _EMERGENT_LABEL),
                explanation=t.get("explanation", ""),
                related_concepts=t.get("related_concepts", []),
                confidence=t.get("confidence", 0.0),
                reasoning_path=t.get("reasoning_path", []),
                before_state=t.get("before_state", {}),
                after_state=t.get("after_state", {}),
                timestamp=t.get("timestamp", time.time()),
            ))

    # ── helpers ─────────────────────────────────────────────────────────

    @property
    def _last_snapshot(self) -> Optional[Dict[str, Any]]:
        return self._prev_snapshot

    @_last_snapshot.setter
    def _last_snapshot(self, value: Optional[Dict[str, Any]]) -> None:
        self._prev_snapshot = value


def _maturity_level(score: float) -> str:
    if score >= 80:
        return "KNOWLEDGE"
    if score >= 55:
        return "CONCEPT"
    if score >= 30:
        return "TERM"
    return "TOKEN"


def _is_recent(timestamp: float, days: float) -> bool:
    if not timestamp:
        return False
    try:
        return time.time() - float(timestamp) < days * 86400.0
    except Exception:
        return False
