"""Knowledge Reuse observability: canonical ``knowledge.used`` events, uses
counters derived from real events, knowledge effectiveness / utility,
concept maturation, contradiction ledger, forgetting-vs-source-retention and
the concept timeline (T0..T8). All data is real and persisted — nothing is
fabricated.

Architectural contract (LONGITUDINAL KNOWLEDGE REUSE):
- ``uses`` is NEVER incremented merely because a concept was retrieved. It is
  derived from ``knowledge.used`` events whose stage is engaged
  (activated / used_in_reasoning / used_in_response). Plain ``retrieved``
  does not count.
- Knowledge effectiveness before/after values come from real answer outcomes
  (error, doubt, confidence, reasoning-quality proxy) recorded on the same
  concept before the knowledge existed and after it was reused.
- Maturation never relies on time alone: it is a weighted function of
  confidence, reuse, cross-source support, relation density, inference
  support and contradiction rate (temporal stability only modulates).
- Knowledge decay is a cognitive-representation state, NEVER source
  deletion. The Source Continuum stays the provenance authority and a
  reprocessing pass can reconstruct / re-learn the knowledge.
"""
from __future__ import annotations

import json
import logging
import os
import time
import uuid
from typing import Any, Dict, List, Optional

from core.state_artifacts import default_data_dir, write_state_artifact

log = logging.getLogger("aeon")

#: Legacy snapshot, kept only for callers/tests that read the name. Resolution no
#: longer goes through it: ``__init__`` calls :func:`default_data_dir` at
#: construction time. An import-time env snapshot is frozen for the whole
#: process, so an isolation harness that rebinds its scope after the first
#: import kept resolving the path that was live at import time -- which is
#: how two apparently isolated experiments ended up sharing one sidecar.
DEFAULT_DATA_DIR = default_data_dir()
REUSE_FILE_NAME = "knowledge_reuse.json"

# stages of a reuse event (strictly ordered engagement levels)
STAGE_RETRIEVED = "retrieved"
STAGE_ACTIVATED = "activated"
STAGE_USED_IN_REASONING = "used_in_reasoning"
STAGE_USED_IN_RESPONSE = "used_in_response"
STAGES = (
    STAGE_RETRIEVED, STAGE_ACTIVATED,
    STAGE_USED_IN_REASONING, STAGE_USED_IN_RESPONSE,
)
# stages that count as a real "use" (engaged, not merely retrieved)
ENGAGED_STAGES = {STAGE_ACTIVATED, STAGE_USED_IN_REASONING, STAGE_USED_IN_RESPONSE}

# maturation states
STATE_SHORT_TERM = "short_term"
STATE_DEVELOPING = "developing"
STATE_CONSOLIDATED = "consolidated"
STATE_STABLE = "stable"

# canonical concept-timeline event types (T0..T8)
EVOLUTION_EVENT_TYPES = {
    "created": "T0 created",
    "reinforced": "T1 reinforced",
    "relation_added": "T2 relation added",
    "inference_added": "T3 inference added",
    "reused": "T4 reused",
    "contradicted": "T5 contradicted",
    "enriched": "T6 enriched",
    "consolidated": "T7 consolidated",
    "reused_again": "T8 reused again",
    "decayed": "T? knowledge decayed",
    "reconstructed": "T? knowledge reconstructed",
}


def _now() -> float:
    return time.time()


def _event_id() -> str:
    return str(uuid.uuid4())[:12]


def _clamp(v: Optional[float]) -> Optional[float]:
    if v is None:
        return None
    try:
        return round(max(0.0, min(1.0, float(v))), 4)
    except Exception:
        return None


# measured outcome signs (single deterministic observation point, spec §2)
SIGN_POSITIVE = "positive"
SIGN_NEGATIVE = "negative"
SIGN_NEUTRAL = "neutral"
SIGN_INSUFFICIENT = "insufficient"
MEASURED_SIGNS = {SIGN_POSITIVE, SIGN_NEGATIVE, SIGN_NEUTRAL}
ALL_SIGNS = {SIGN_POSITIVE, SIGN_NEGATIVE, SIGN_NEUTRAL, SIGN_INSUFFICIENT}


def measure_reuse_outcome(before: Optional[Dict[str, Any]],
                          after: Optional[Dict[str, Any]],
                          evidence: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """THE single deterministic observation point for a reuse outcome
    (spec §2). ``before``/``after`` are real measured states (confidence /
    error / doubt / reasoning quality); ``evidence`` carries the provenance
    (query, query_id, concept, retrieval_score, strategy, context).

    Returns ``{measured, sign, delta, evidence, provenance}``:
    - measured=True only when a verifiable BEFORE→AFTER relation exists
      (both confidences present). Never fabricated.
    - sign ∈ positive / negative / neutral / insufficient.
    - delta = after.confidence − before.confidence when measured.
    """
    before = dict(before or {})
    after = dict(after or {})
    evidence = dict(evidence or {})
    b_conf = _clamp(before.get("confidence"))
    a_conf = _clamp(after.get("confidence"))
    provenance = {
        "measure": "measure_reuse_outcome",
        "query": (evidence.get("query") or "")[:240],
        "query_id": evidence.get("query_id", ""),
        "concept": evidence.get("concept_label", ""),
        "knowledge_id": evidence.get("knowledge_id", ""),
        "source_id": evidence.get("source_id", ""),
        "retrieval_score": _clamp(evidence.get("retrieval_score")),
        "strategy": evidence.get("strategy"),
        "context": dict(evidence.get("context") or {}),
    }
    if b_conf is None or a_conf is None:
        return {
            "measured": False,
            "sign": SIGN_INSUFFICIENT,
            "delta": None,
            "evidence": evidence,
            "provenance": provenance,
        }
    delta = round(a_conf - b_conf, 4)
    if a_conf > b_conf + 1e-9:
        sign = SIGN_POSITIVE
    elif a_conf < b_conf - 1e-9:
        sign = SIGN_NEGATIVE
    else:
        # equal confidence → error direction decides, if measurable
        b_err = _clamp(before.get("error"))
        a_err = _clamp(after.get("error"))
        if a_err is not None and b_err is not None:
            if a_err < b_err - 1e-9:
                sign = SIGN_POSITIVE
            elif a_err > b_err + 1e-9:
                sign = SIGN_NEGATIVE
            else:
                sign = SIGN_NEUTRAL
        else:
            sign = SIGN_NEUTRAL
    return {
        "measured": True,
        "sign": sign,
        "delta": delta,
        "evidence": evidence,
        "provenance": provenance,
    }


class KnowledgeReuseStore:
    """Persistent store of reuse events, outcomes, evolution timeline,
    contradictions and decay records."""

    def __init__(self, data_dir: Optional[str] = None,
                 file_name: str = REUSE_FILE_NAME,
                 event_bus: Any = None,
                 max_events: int = 3000) -> None:
        self._data_dir = os.path.abspath(data_dir or default_data_dir())
        self._file = os.path.join(self._data_dir, file_name)
        self.event_bus = event_bus
        self._max_events = max_events
        self._events: List[Dict[str, Any]] = []            # knowledge.used
        self._evolution: List[Dict[str, Any]] = []         # concept timeline
        self._outcomes: Dict[str, Dict[str, Any]] = {}     # label → last outcome
        self._outcome_history: Dict[str, List[Dict[str, Any]]] = {}
        self._baselines: Dict[str, Dict[str, Any]] = {}    # label → pre-use baseline
        self._contradictions: List[Dict[str, Any]] = []
        self._decay: Dict[str, Dict[str, Any]] = {}
        self._source_stats: Dict[str, Dict[str, Any]] = {}  # source_id → usage/value
        self._load()

    # ── persistence ────────────────────────────────────────────────────
    def set_graph(self, kg: Any = None) -> None:
        self._graph = kg

    def _graph(self) -> Any:
        return getattr(self, "_graph", None)

    def _load(self) -> None:
        try:
            if os.path.exists(self._file):
                with open(self._file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self._events = data.get("events", [])
                self._evolution = data.get("evolution", [])
                self._outcomes = data.get("outcomes", {})
                self._outcome_history = data.get("outcome_history", {})
                self._baselines = data.get("baselines", {})
                self._contradictions = data.get("contradictions", [])
                self._decay = data.get("decay", {})
                self._source_stats = data.get("source_stats", {})
        except Exception:
            log.debug("knowledge_reuse: load failed", exc_info=True)

    @staticmethod
    def _mark_dirty() -> None:
        """Register this store's module in the central dirty set (see
        ``CognitiveAdaptationStore._mark_dirty`` for rationale)."""
        try:
            from core.persistence import mark_dirty
            mark_dirty("knowledge_reuse")
        except Exception:
            log.debug("knowledge_reuse: mark_dirty failed", exc_info=True)

    def save(self) -> None:
        self._mark_dirty()
        try:
            write_state_artifact(self._file, {
                    "events": self._events[-self._max_events:],
                    "evolution": self._evolution[-self._max_events:],
                    "outcomes": self._outcomes,
                    "outcome_history": self._outcome_history,
                    "baselines": self._baselines,
                    "contradictions": self._contradictions[-500:],
                    "decay": self._decay,
                    "source_stats": self._source_stats,
                }, ensure_ascii=False, default=str, indent=None, artifact="knowledge_reuse.json")
        except Exception:
            log.debug("knowledge_reuse: save failed", exc_info=True)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "events": self._events[-self._max_events:],
            "evolution": self._evolution[-self._max_events:],
            "outcomes": self._outcomes,
            "outcome_history": self._outcome_history,
            "baselines": self._baselines,
            "contradictions": self._contradictions[-500:],
            "decay": self._decay,
            "source_stats": self._source_stats,
        }

    def restore(self, data: Optional[Dict[str, Any]]) -> None:
        if not data:
            return
        self._events = list(data.get("events") or [])
        self._evolution = list(data.get("evolution") or [])
        self._outcomes = dict(data.get("outcomes") or {})
        self._outcome_history = dict(data.get("outcome_history") or {})
        self._baselines = dict(data.get("baselines") or {})
        self._contradictions = list(data.get("contradictions") or [])
        self._decay = dict(data.get("decay") or {})
        self._source_stats = dict(data.get("source_stats") or {})

    # ── outcome recording (real answer measurements) ───────────────────
    def record_outcome(self, concept_label: str, *, error: float,
                       doubt: float, confidence: float,
                       reasoning_quality: Optional[float] = None,
                       knowledge_available: bool = False,
                       query: str = "", query_id: str = "",
                       timestamp: Optional[float] = None,
                       evaluation_unit_id: str = "",
                       correction_id: str = "") -> None:
        label = (concept_label or "").strip()
        if not label:
            return
        ts = timestamp or _now()
        entry = {
            # `event_id` gives the outcome its OWN persistent historical
            # identity, so a controlled pre/post comparison can reference the
            # real baseline event instead of re-identifying it by time.
            "event_id": _event_id(),
            "timestamp": ts,
            "error": _clamp(error),
            "doubt": _clamp(doubt),
            "confidence": _clamp(confidence),
            "reasoning_quality": _clamp(reasoning_quality),
            "knowledge_available": bool(knowledge_available),
            "query": (query or "")[:240],
            "query_id": query_id,
            # controlled-comparison identity (opt-in; "" = uncontrolled /
            # legacy record, never retro-converted).
            "evaluation_unit_id": (evaluation_unit_id or "").strip(),
            "correction_id": (correction_id or "").strip(),
        }
        self._outcomes[label] = entry
        hist = self._outcome_history.setdefault(label, [])
        hist.append(entry)
        self._outcome_history[label] = hist[-40:]
        self.save()

    def outcome_history(self, concept_label: str) -> List[Dict[str, Any]]:
        """Append-only answer-outcome history for a concept (copies).

        Read-only accessor for the controlled comparison path: it exposes the
        real baseline entries (with their own ``event_id``) without mutating or
        rewriting history. Legacy entries lack the controlled fields; callers
        must read them as ``""``.
        """
        label = (concept_label or "").strip()
        return [dict(e) for e in (self._outcome_history.get(label, []) or [])]

    def last_outcome_without_knowledge(self, concept_label: str) -> Optional[Dict[str, Any]]:
        """The most recent answer outcome for this concept recorded while the
        knowledge was NOT yet available (the experimental BEFORE baseline)."""
        label = (concept_label or "").strip()
        for entry in reversed(self._outcome_history.get(label, []) or []):
            if not entry.get("knowledge_available"):
                return entry
        return None

    def last_outcome(self, concept_label: str) -> Optional[Dict[str, Any]]:
        return self._outcomes.get((concept_label or "").strip())

    # ── pre-use baseline (GAP #1: already-known concepts) ───────────────
    def record_baseline(self, concept_label: str, *, confidence: float,
                        retrieval_score: float,
                        strategy: Optional[str] = None,
                        context: Optional[Dict[str, Any]] = None,
                        knowledge_ids: Optional[List[str]] = None,
                        source_id: str = "", query: str = "",
                        query_id: str = "") -> Dict[str, Any]:
        """Persist a REAL pre-use baseline snapshot for an already-known
        concept.

        The before-state of an already-known concept is its own stored state
        (retrieval score / confidence / strategy / context / knowledge ids)
        at the moment it is first reused by the runtime — never a fabricated
        value. It gives the FIRST natural reuse of the concept a verifiable
        BEFORE→AFTER relation, so ``measure_reuse_outcome`` can declare a
        measured outcome instead of INSUFFICIENT.
        """
        label = (concept_label or "").strip()
        if not label:
            return {}
        snapshot = {
            "concept_label": label,
            "confidence": _clamp(confidence),
            "retrieval_score": _clamp(retrieval_score),
            "strategy": strategy,
            "context": dict(context or {}),
            "knowledge_ids": list(knowledge_ids or []),
            "source_id": source_id,
            "query": (query or "")[:240],
            "query_id": query_id,
            "timestamp": _now(),
            "provenance": {
                "measure": "pre_use_baseline",
                "source": "kg_node_state",
                "note": "real stored state of the concept before its first "
                        "natural runtime reuse",
            },
        }
        self._baselines[label] = snapshot
        self.save()
        return dict(snapshot)

    def baseline(self, concept_label: str) -> Optional[Dict[str, Any]]:
        """The persisted pre-use baseline for this concept, or None."""
        return self._baselines.get((concept_label or "").strip())

    def baselines(self) -> Dict[str, Dict[str, Any]]:
        return dict(self._baselines)

    # ── canonical knowledge.used events ────────────────────────────────
    def record_usage(
        self,
        *,
        concept_label: str,
        concept_id: str = "",
        source_id: str = "",
        query: str = "",
        query_id: str = "",
        reason: str = "answer",
        retrieval_score: float = 0.0,
        stage: str = STAGE_RETRIEVED,
        confidence_before: Optional[float] = None,
        confidence_after: Optional[float] = None,
        error_before: Optional[float] = None,
        error_after: Optional[float] = None,
        doubt_before: Optional[float] = None,
        doubt_after: Optional[float] = None,
        reasoning_quality_before: Optional[float] = None,
        reasoning_quality_after: Optional[float] = None,
        context: Optional[Dict[str, Any]] = None,
        evaluation_unit_id: str = "",
        correction_id: str = "",
    ) -> Optional[Dict[str, Any]]:
        label = (concept_label or "").strip()
        if not label:
            return None
        if stage not in STAGES:
            stage = STAGE_RETRIEVED
        already_used = self.uses(label) > 0
        event = {
            "event_id": _event_id(),
            "timestamp": _now(),
            "knowledge_id": concept_id or label,
            "concept_id": concept_id,
            "concept_label": label,
            "source_id": source_id,
            "query_id": query_id,
            "query": (query or "")[:240],
            "reason": reason,
            "retrieval_score": _clamp(retrieval_score) or 0.0,
            "confidence_before": _clamp(confidence_before),
            "confidence_after": _clamp(confidence_after),
            "error_before": _clamp(error_before),
            "error_after": _clamp(error_after),
            "doubt_before": _clamp(doubt_before),
            "doubt_after": _clamp(doubt_after),
            "reasoning_quality_before": _clamp(reasoning_quality_before),
            "reasoning_quality_after": _clamp(reasoning_quality_after),
            "stage": stage,
            "context": dict(context or {}),
            # controlled-comparison identity (opt-in). An event writes the
            # evaluation unit it belongs to and, when provided, the id of the
            # behavior correction it was measured AFTER. Default "" keeps every
            # legacy caller byte-compatible and the field reads as "" on legacy
            # records (never retro-converted).
            "evaluation_unit_id": (evaluation_unit_id or "").strip(),
            "correction_id": (correction_id or "").strip(),
        }
        self._events.append(event)
        self._events = self._events[-self._max_events:]
        self._record_source_usage(source_id, event)
        self._record_evolution(
            label, "reused_again" if already_used else "reused",
            source_id=source_id, confidence=confidence_after,
            extra={"query": (query or "")[:120], "query_id": query_id,
                   "stage": stage},
        )
        if self.event_bus is not None:
            try:
                self.event_bus.publish(
                    "knowledge.used", dict(event), source="knowledge_reuse")
            except Exception:
                log.debug("knowledge_reuse: publish failed", exc_info=True)
        self.save()
        return event

    def uses(self, concept_label: str) -> int:
        """Derived from real events: only engaged stages count."""
        label = (concept_label or "").strip()
        return sum(1 for e in self._events
                   if e.get("concept_label") == label
                   and e.get("stage") in ENGAGED_STAGES)

    def retrieved_count(self, concept_label: str) -> int:
        label = (concept_label or "").strip()
        return sum(1 for e in self._events
                   if e.get("concept_label") == label)

    def use_events(self, concept_label: Optional[str] = None) -> List[Dict[str, Any]]:
        if concept_label:
            label = (concept_label or "").strip()
            return [e for e in self._events if e.get("concept_label") == label]
        return list(self._events)

    # ── source value (S4) — sources that won a strategy, counted ──────
    def _record_source_usage(self, source_id: str, event: Dict[str, Any]) -> None:
        """Accumulate per-source evidence: how many times a source was used in
        an answer and how often it was *decisive* (confidence improved or
        error decreased across the reuse). Turns 'assimilation' into source
        feedback for the ranking of what to study next.
        """
        if not source_id:
            return
        stats = self._source_stats.setdefault(source_id, {
            "uses": 0, "decisive": 0, "last_used": None,
        })
        stats["uses"] = stats.get("uses", 0) + 1
        stats["last_used"] = event.get("timestamp") or _now()
        cb, ca = event.get("confidence_before"), event.get("confidence_after")
        eb, ea = event.get("error_before"), event.get("error_after")
        won = (
            (cb is not None and ca is not None and ca > cb)
            or (eb is not None and ea is not None and ea < eb)
        )
        if won:
            stats["decisive"] = stats.get("decisive", 0) + 1

    def source_value(self, source_id: str) -> Dict[str, Any]:
        """Value of a source: uses, decisive wins and their ratio."""
        s = self._source_stats.get(source_id) or {}
        uses = int(s.get("uses", 0))
        decisive = int(s.get("decisive", 0))
        return {
            "source_id": source_id,
            "uses": uses,
            "decisive_wins": decisive,
            "value": round(decisive / uses, 4) if uses else 0.0,
            "last_used": s.get("last_used"),
        }

    def source_values(self) -> Dict[str, Dict[str, Any]]:
        return {sid: self.source_value(sid) for sid in self._source_stats}

    def top_sources(self, n: int = 10) -> List[Dict[str, Any]]:
        """Sources ranked by decisive wins first, then value ratio."""
        ranked = sorted(
            (self.source_value(sid) for sid in self._source_stats),
            key=lambda v: (v["decisive_wins"], v["value"]),
            reverse=True,
        )
        return ranked[:max(0, n)]

    # ── effectiveness / utility ────────────────────────────────────────
    def effectiveness(self, concept_label: str) -> Dict[str, Any]:
        """Mean before/after deltas over real reuse events that carry both
        measurements. Any unmeasured component is explicitly ``None``."""
        label = (concept_label or "").strip()
        evs = [e for e in self._events
               if e.get("concept_label") == label
               and e.get("confidence_before") is not None
               and e.get("confidence_after") is not None]
        if not evs:
            return {
                "concept": label, "measured": False,
                "error_delta": None, "doubt_delta": None,
                "confidence_delta": None, "reasoning_quality_delta": None,
                "events_with_before_after": 0, "note": "no before/after pair measured",
            }
        def mean(key):
            vals = [e.get(key) for e in evs if e.get(key) is not None]
            return round(sum(vals) / len(vals), 4) if vals else None
        return {
            "concept": label, "measured": True,
            "error_delta": mean("error_after") - mean("error_before")
            if mean("error_before") is not None else None,
            "doubt_delta": mean("doubt_after") - mean("doubt_before")
            if mean("doubt_before") is not None else None,
            "confidence_delta": mean("confidence_after") - mean("confidence_before")
            if mean("confidence_before") is not None else None,
            "reasoning_quality_delta": mean("reasoning_quality_after") - mean("reasoning_quality_before")
            if mean("reasoning_quality_before") is not None else None,
            "events_with_before_after": len(evs),
        }

    def utility(self, concept_label: str) -> Dict[str, Any]:
        """KnowledgeUtility = outcome improvement / cognitive cost.

        outcome improvement: mean Δconfidence over events with a real
        before/after pair (clamped ≥ 0).
        cognitive cost: mean recall effort (1 − retrieval_score) over the
        same events plus a small reasoning-operation cost when the stage was
        used_in_reasoning. If no before/after pair exists the metric is
        explicitly unmeasured (None), never invented."""
        label = (concept_label or "").strip()
        evs = [e for e in self._events
               if e.get("concept_label") == label
               and e.get("confidence_before") is not None
               and e.get("confidence_after") is not None]
        if not evs:
            return {"concept": label, "value": None, "measurable": False,
                    "reason": "no before/after outcome pair available"}
        improvements = []
        costs = []
        for e in evs:
            before = e.get("confidence_before") or 0.0
            after = e.get("confidence_after") or 0.0
            improvements.append(max(0.0, after - before))
            recall_cost = 1.0 - (e.get("retrieval_score") or 0.0)
            reasoning_cost = 0.05 if e.get("stage") == STAGE_USED_IN_REASONING else 0.0
            costs.append(max(0.001, recall_cost + reasoning_cost))
        improvement = round(sum(improvements) / len(improvements), 4)
        cost = round(sum(costs) / len(costs), 4)
        return {
            "concept": label, "value": round(improvement / cost, 4),
            "measurable": True, "outcome_improvement": improvement,
            "cognitive_cost": cost, "events": len(evs),
        }

    # ── concept evolution timeline ─────────────────────────────────────
    def _record_evolution(self, concept_label: str, event_type: str, *,
                          source_id: str = "", confidence: Optional[float] = None,
                          provenance: Optional[Any] = None,
                          extra: Optional[Dict[str, Any]] = None,
                          publish: bool = False) -> None:
        label = (concept_label or "").strip()
        if not label:
            return
        stage = EVOLUTION_EVENT_TYPES.get(event_type, f"T? {event_type}")
        entry = {
            "event_id": _event_id(),
            "timestamp": _now(),
            "concept_label": label,
            "event_type": event_type,
            "stage": stage,
            "source": source_id,
            "confidence": _clamp(confidence),
            "provenance": provenance,
            "extra": dict(extra or {}),
        }
        self._evolution.append(entry)
        self._evolution = self._evolution[-self._max_events:]
        if publish and self.event_bus is not None:
            try:
                self.event_bus.publish(
                    "knowledge.evolved", dict(entry), source="knowledge_reuse")
            except Exception:
                log.debug("knowledge_reuse: bus publish failed", exc_info=True)
        self.save()

    def record_evolution(self, concept_label: str, event_type: str, *,
                         source_id: str = "", confidence: Optional[float] = None,
                         provenance: Optional[Any] = None,
                         extra: Optional[Dict[str, Any]] = None) -> None:
        self._record_evolution(concept_label, event_type,
                               source_id=source_id, confidence=confidence,
                               provenance=provenance, extra=extra, publish=True)

    def concept_timeline(self, concept_label: str) -> Dict[str, Any]:
        label = (concept_label or "").strip()
        timeline = []
        for e in self._evolution:
            if e.get("concept_label") != label:
                continue
            timeline.append({
                "timestamp": e["timestamp"],
                "source": e.get("source", ""),
                "event": e.get("event_type", ""),
                "stage": e.get("stage", ""),
                "confidence": e.get("confidence"),
                "provenance": e.get("provenance"),
                "extra": e.get("extra", {}),
            })
        for u in self._events:
            if u.get("concept_label") != label:
                continue
            timeline.append({
                "timestamp": u["timestamp"],
                "source": u.get("source_id", ""),
                "event": "used",
                "stage": f"T? {u.get('stage', 'used')}",
                "confidence": u.get("confidence_after"),
                "provenance": {"query_id": u.get("query_id", ""),
                               "query": u.get("query", "")},
                "extra": {"knowledge_id": u.get("knowledge_id", "")},
            })
        timeline.sort(key=lambda t: t["timestamp"])
        return {"concept": label, "events": timeline}

    # ── contradictions ─────────────────────────────────────────────────
    def record_contradiction(self, concept_label: str, *, evidence_a: str,
                             evidence_b: str, confidence: Optional[float] = None,
                             provenance_a: Optional[Any] = None,
                             provenance_b: Optional[Any] = None,
                             resolution_status: str = "open",
                             source_id: str = "") -> Dict[str, Any]:
        label = (concept_label or "").strip()
        entry = {
            "event_id": _event_id(),
            "timestamp": _now(),
            "concept_label": label,
            "evidence_a": (evidence_a or "")[:240],
            "evidence_b": (evidence_b or "")[:240],
            "confidence": _clamp(confidence),
            "provenance_a": provenance_a,
            "provenance_b": provenance_b,
            "resolution_status": resolution_status,
            "source_id": source_id,
        }
        # dedup: an identical open conflict is a single first-class state, not
        # an infinite re-record of the same evidence pair
        for existing in self._contradictions:
            if (existing.get("concept_label") == label
                    and existing.get("evidence_a") == entry["evidence_a"]
                    and existing.get("evidence_b") == entry["evidence_b"]
                    and existing.get("resolution_status") == "open"):
                return existing
        self._contradictions.append(entry)
        self._record_evolution(label, "contradicted", source_id=source_id,
                               confidence=confidence,
                               extra={"evidence_a": entry["evidence_a"],
                                      "evidence_b": entry["evidence_b"]},
                               publish=True)
        if self.event_bus is not None:
            try:
                self.event_bus.publish("contradiction.detected",
                                       dict(entry), source="knowledge_reuse")
            except Exception:
                log.debug("knowledge_reuse: bus publish failed", exc_info=True)
        self.save()
        return entry

    def resolve_contradiction(self, event_id: str,
                              resolution_status: str = "resolved") -> bool:
        for c in self._contradictions:
            if c.get("event_id") == event_id:
                c["resolution_status"] = resolution_status
                self.save()
                return True
        return False

    def contradictions(self) -> List[Dict[str, Any]]:
        return list(self._contradictions)

    # ── forgetting vs source retention ─────────────────────────────────
    def record_decay(self, concept_label: str, reason: str = "low_reuse",
                     source_id: str = "") -> Dict[str, Any]:
        label = (concept_label or "").strip()
        entry = {
            "timestamp": _now(),
            "concept_label": label,
            "reason": reason,
            "source_id": source_id,
        }
        self._decay[label] = entry
        self._record_evolution(label, "decayed", source_id=source_id,
                               extra={"reason": reason}, publish=True)
        if self.event_bus is not None:
            try:
                self.event_bus.publish("knowledge.decayed", dict(entry),
                                       source="knowledge_reuse")
            except Exception:
                log.debug("knowledge_reuse: bus publish failed", exc_info=True)
        self.save()
        return entry

    def is_decayed(self, concept_label: str) -> bool:
        return (concept_label or "").strip() in self._decay

    def clear_decay(self, concept_label: str, source_id: str = "") -> bool:
        label = (concept_label or "").strip()
        if label not in self._decay:
            return False
        del self._decay[label]
        self._record_evolution(label, "reconstructed", source_id=source_id,
                               publish=True)
        if self.event_bus is not None:
            try:
                self.event_bus.publish("knowledge.reconstructed",
                                       {"concept_label": label,
                                        "timestamp": _now(),
                                        "source_id": source_id},
                                       source="knowledge_reuse")
            except Exception:
                log.debug("knowledge_reuse: bus publish failed", exc_info=True)
        self.save()
        return True

    # ── maturation (evidence-based, never time-only) ───────────────────
    def maturation_state(self, concept_label: str,
                         profile: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        label = (concept_label or "").strip()
        p = profile or {}
        confidence = p.get("confidence") or 0.0
        uses = int(p.get("uses") or 0)
        # ``sources`` is a count for direct callers and the list of source
        # labels in the profile built by ``concept_profile``. Reading the list
        # with int() raised TypeError for every concept that had a source.
        # Cross-source support counts DISTINCT sources.
        raw_sources = p.get("sources")
        if isinstance(raw_sources, (list, tuple, set, frozenset)):
            sources = len({str(s) for s in raw_sources})
        else:
            sources = int(raw_sources or 0)
        relations = int(p.get("relations") or 0)
        inferences = int(p.get("inferences") or 0)
        contradictions = int(p.get("contradictions") or 0)
        age_days = float(p.get("age_days") or 0.0)
        reused = bool(p.get("reused") or uses > 0)

        # temporal stability only MODULATES the evidence-driven score; an old
        # never-used concept stays short_term.
        temporal = min(1.0, age_days / 7.0) * (0.3 if reused else 0.0)

        score = (
            0.22 * min(1.0, confidence)
            + 0.20 * min(1.0, uses / 3.0)
            + 0.20 * min(1.0, sources / 2.0)
            + 0.12 * min(1.0, relations / 4.0)
            + 0.10 * min(1.0, inferences / 2.0)
            + 0.06 * min(1.0, (contradictions == 0))
            + temporal
        )
        if score >= 0.68:
            state = STATE_STABLE
        elif score >= 0.44:
            state = STATE_CONSOLIDATED
        elif score >= 0.20:
            state = STATE_DEVELOPING
        else:
            state = STATE_SHORT_TERM
        return {
            "concept": label,
            "state": state,
            "score": round(score, 4),
            "factors": {
                "confidence": round(min(1.0, confidence), 4),
                "reuse": round(min(1.0, uses / 3.0), 4),
                "cross_source_support": round(min(1.0, sources / 2.0), 4),
                "relation_density": round(min(1.0, relations / 4.0), 4),
                "inference_support": round(min(1.0, inferences / 2.0), 4),
                "contradiction_rate": round(min(1.0, (contradictions == 0)), 4),
                "temporal_stability": round(temporal, 4),
            },
            "decayed": self.is_decayed(label),
        }

    # ── overview / adaptation ──────────────────────────────────────────
    def concept_profile(self, concept_label: str) -> Dict[str, Any]:
        """Real per-concept reuse profile: uses (from events), sources /
        relations / inferences (from the Knowledge Graph), contradictions
        (from the ledger), maturity (evidence-based)."""
        label = (concept_label or "").strip()
        kg = self._graph
        node = None
        if kg is not None:
            try:
                if hasattr(kg, "find_node"):
                    node = kg.find_node(label)
                if node is None:
                    node = next(
                        (n for n in getattr(kg, "nodes", {}).values()
                         if (getattr(n, "label", "") or "").lower()
                         == label.lower()),
                        None,
                    )
            except Exception:
                node = None
        confidence = float(getattr(node, "confidence", 0.0) or 0.0) if node else 0.0
        sources = list(getattr(node, "sources", []) or []) if node else []
        uses = self.uses(label)
        if node is not None and getattr(node, "conversation_uses", 0):
            uses = max(uses, int(getattr(node, "conversation_uses", 0)))
        relations = 0
        inferences = 0
        if node is not None:
            sid = getattr(node, "id", "") or ""
            for edge in list(getattr(kg, "edges", []) or []):
                if str(getattr(edge, "source_id", "") or "") == sid:
                    relations += 1
            for fact in list(getattr(node, "facts", []) or []):
                if getattr(fact, "kind", "") == "inference":
                    inferences += 1
        contradictions = sum(
            1 for c in self._contradictions
            if c.get("concept_label") == label)
        age_days = 0.0
        if node is not None and getattr(node, "created_at", None):
            age_days = max(0.0, (time.time() - node.created_at) / 86400.0)
        profile = {
            "concept": label,
            "concept_id": getattr(node, "id", "") if node else "",
            "confidence": confidence,
            "sources": sources,
            "source_count": len(sources),
            "uses": uses,
            "retrieved_count": self.retrieved_count(label),
            "relations": relations,
            "inferences": inferences,
            "contradictions": contradictions,
            "age_days": round(age_days, 3),
            "decayed": self.is_decayed(label),
            "evidence_count": len(getattr(node, "examples", []) or []) if node else 0,
        }
        profile["maturation"] = self.maturation_state(label, profile)
        return profile

    def overview(self) -> Dict[str, Any]:
        engaged = [e for e in self._events if e.get("stage") in ENGAGED_STAGES]
        by_stage: Dict[str, int] = {}
        for s in STAGES:
            by_stage[s] = sum(1 for e in self._events if e.get("stage") == s)
        concept_uses: Dict[str, int] = {}
        for e in engaged:
            concept_uses[e.get("concept_label", "")] = \
                concept_uses.get(e.get("concept_label", ""), 0) + 1
        top = sorted(concept_uses.items(), key=lambda kv: kv[1], reverse=True)[:20]
        return {
            "total_use_events": len(self._events),
            "engaged_uses": len(engaged),
            "by_stage": by_stage,
            "concepts_used": len(concept_uses),
            "top_concepts": [{"concept": k, "uses": v} for k, v in top],
            "contradictions": len(self._contradictions),
            "decayed_concepts": list(self._decay.keys()),
            "timeline_events": len(self._evolution),
            "saved_at": _now(),
        }

    def why_changed(self, event_id: str) -> Optional[Dict[str, Any]]:
        """WHY DID AEON CHANGE? — fully derived from the real event ledger."""
        for e in self._events:
            if e.get("event_id") == event_id:
                return self._why_from_event(e)
        for e in self._evolution:
            if e.get("event_id") == event_id:
                before = self.last_outcome_without_knowledge(
                    e.get("concept_label", ""))
                after = self.last_outcome(e.get("concept_label", ""))
                return {
                    "event_id": e["event_id"],
                    "timestamp": e["timestamp"],
                    "concept": e.get("concept_label", ""),
                    "trigger": {"type": "evolution",
                                "event": e.get("event_type", ""),
                                "source": e.get("source", "")},
                    "before": {"knowledge": before or None},
                    "after": {"knowledge": after or None},
                    "effective": self.effectiveness(e.get("concept_label", "")),
                }
        return None

    def _why_from_event(self, e: Dict[str, Any]) -> Dict[str, Any]:
        before = {
            "confidence": e.get("confidence_before"),
            "error": e.get("error_before"),
            "doubt": e.get("doubt_before"),
            "reasoning_quality": e.get("reasoning_quality_before"),
        }
        after = {
            "confidence": e.get("confidence_after"),
            "error": e.get("error_after"),
            "doubt": e.get("doubt_after"),
            "reasoning_quality": e.get("reasoning_quality_after"),
        }
        return {
            "event_id": e.get("event_id"),
            "timestamp": e.get("timestamp"),
            "concept": e.get("concept_label"),
            "trigger": {"type": "knowledge_reuse",
                        "query": e.get("query"),
                        "query_id": e.get("query_id"),
                        "reason": e.get("reason"),
                        "source": e.get("source_id"),
                        "stage": e.get("stage"),
                        "retrieval_score": e.get("retrieval_score")},
            "before": before,
            "after": after,
            "effective": {
                "confidence_delta": _delta(before["confidence"], after["confidence"]),
                "error_delta": _delta(before["error"], after["error"]),
                "doubt_delta": _delta(before["doubt"], after["doubt"]),
                "reasoning_quality_delta": _delta(
                    before["reasoning_quality"], after["reasoning_quality"]),
            },
        }

    def reset(self) -> None:
        self._events = []
        self._evolution = []
        self._outcomes = {}
        self._outcome_history = {}
        self._contradictions = []
        self._decay = {}
        self.save()


def _delta(before: Optional[float], after: Optional[float]) -> Optional[float]:
    if before is None or after is None:
        return None
    return round(after - before, 4)
