"""LONGITUDINAL COGNITIVE ADAPTATION.

Implements the EXPERIENCE → REUSE → OUTCOME → LEARNING DELTA → COGNITIVE
ADAPTATION → CONSOLIDATION → FUTURE BEHAVIOR loop on top of the real
KnowledgeReuse observability:

    SOURCE → CANDIDATE → VALIDATION → KNOWLEDGE → CONCEPT/RELATION
      → REUSE → OUTCOME → UTILITY → LEARNING DELTA → COGNITIVE ADAPTATION
      → MATURATION / DECAY / REVISION → FUTURE REUSE

Architectural contract:
- REUSE ≠ LEARNING. ``learning_delta`` is computed ONLY from real measured
  before/after outcome evidence; when that evidence is missing the value is
  explicitly ``None`` and NO learning claim is made (I-LKA-1/2).
- No fabricated values. ``effectiveness`` and ``utility`` come from the
  KnowledgeReuseStore (itself derived from real answer outcomes).
- Small, incremental updates only: ``Δx = learning_rate × evidence ×
  confidence × utility`` with an adaptive learning rate (I-LKA-3/4).
- KAE stays the single write authority of the Knowledge Graph: this store
  keeps a cognitive *overlay* (effective confidence / utility / retrieval
  priority) derived from real evidence and never writes the KG directly.
- Negative learning (contradiction / repeated failure) lowers confidence and
  utility, raises the contradiction count and flags revalidation; it NEVER
  deletes history (I-LKA-5, H(t+1) ⊇ H(t)).
- Reconstruction preserves provenance: it reuses the persistent Source
  Continuum record and marks the concept revalidated (I-LKA-6/13).
- Adaptation is observable in the cognitive state S(t) and in the neural
  substrate through the NetworkEvolutionService reuse-experience path
  (I-LKA-7/8).
"""
from __future__ import annotations

import json
import logging
import os
import time
import uuid
from typing import Any, Dict, List, Optional

from core.error_handling import log_silent_error
from core.state_artifacts import default_data_dir, write_state_artifact

log = logging.getLogger("aeon")

#: Legacy snapshot, kept only for callers/tests that read the name. Resolution no
#: longer goes through it: ``__init__`` calls :func:`default_data_dir` at
#: construction time. An import-time env snapshot is frozen for the whole
#: process, so an isolation harness that rebinds its scope after the first
#: import kept resolving the path that was live at import time -- which is
#: how two apparently isolated experiments ended up sharing one sidecar.
DEFAULT_DATA_DIR = default_data_dir()
ADAPTATION_FILE_NAME = "cognitive_adaptation.json"

# learning classes (real evidence only)
LEARNING_POSITIVE = "positive_learning"
LEARNING_NEGATIVE = "negative_learning"
LEARNING_NEUTRAL = "neutral_experience"
LEARNING_INSUFFICIENT = "insufficient_evidence"

# knowledge lifecycle states (never destructive)
STATE_ACTIVE = "active"
STATE_MATURE = "mature"
STATE_UNCERTAIN = "uncertain"
STATE_DEPRECATED = "deprecated"
STATE_CONTRADICTED = "contradicted"
STATE_OBSOLETE = "obsolete"
STATE_ARCHIVED = "archived"
ADAPTATION_STATES = (
    STATE_ACTIVE, STATE_MATURE, STATE_UNCERTAIN, STATE_DEPRECATED,
    STATE_CONTRADICTED, STATE_OBSOLETE, STATE_ARCHIVED,
)

# timeline stages for the longitudinal concept history
TIMELINE_STAGES = {
    "source.acquired": "T0 source acquired",
    "candidate.created": "T1 candidate created",
    "relation.created": "T2 relation created",
    "concept.created": "T3 concept created",
    "knowledge.consolidated": "T4 consolidated",
    "reuse": "T5 reuse",
    "outcome": "T6 outcome",
    "learning": "T7 learning",
    "adaptation": "T8 adaptation",
    "reuse_again": "T9 reuse again",
    "contradiction": "T10 contradiction",
    "reprocessing": "T11 reprocessing",
    "reconstruction": "T12 reconstruction",
    "new_reuse": "T13 new reuse",
}

# adaptive learning-rate bounds (incremental, never a single large change)
LR_MIN = 0.005
LR_MAX = 0.10


def _now() -> float:
    return time.time()


def _event_id() -> str:
    return str(uuid.uuid4())[:12]


def _clamp(v: Optional[float], lo: float = 0.0, hi: float = 1.0) -> Optional[float]:
    if v is None:
        return None
    try:
        return round(max(lo, min(hi, float(v))), 4)
    except Exception:
        return None


def _delta(before: Optional[float], after: Optional[float]) -> Optional[float]:
    if before is None or after is None:
        return None
    return round(after - before, 4)


class LearningDelta:
    """First-class longitudinal learning delta, always derived from real
    evidence. Any unmeasured component is explicitly ``None`` (never ``0``:
    zero would imply a measured result)."""

    def __init__(
        self,
        *,
        knowledge_id: str = "",
        concept_id: str = "",
        source_id: str = "",
        reuse_count: int = 0,
        successful_uses: int = 0,
        failed_uses: int = 0,
        contradictions: int = 0,
        effectiveness: Optional[Dict[str, Any]] = None,
        confidence_before: Optional[float] = None,
        confidence_after: Optional[float] = None,
        utility_before: Optional[float] = None,
        utility_after: Optional[float] = None,
        learning_delta: Optional[float] = None,
        trigger: str = "",
        evidence: Optional[List[Dict[str, Any]]] = None,
        timestamp: Optional[float] = None,
    ) -> None:
        self.knowledge_id = knowledge_id
        self.concept_id = concept_id
        self.source_id = source_id
        self.reuse_count = reuse_count
        self.successful_uses = successful_uses
        self.failed_uses = failed_uses
        self.contradictions = contradictions
        self.effectiveness = effectiveness or {}
        self.confidence_before = _clamp(confidence_before)
        self.confidence_after = _clamp(confidence_after)
        self.utility_before = _clamp(utility_before)
        self.utility_after = _clamp(utility_after)
        self.learning_delta = _clamp(learning_delta, lo=-1.0)
        self.trigger = trigger
        self.evidence = list(evidence or [])
        self.timestamp = timestamp or _now()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "knowledge_id": self.knowledge_id,
            "concept_id": self.concept_id,
            "source_id": self.source_id,
            "reuse_count": self.reuse_count,
            "successful_uses": self.successful_uses,
            "failed_uses": self.failed_uses,
            "contradictions": self.contradictions,
            "effectiveness": dict(self.effectiveness),
            "confidence_before": self.confidence_before,
            "confidence_after": self.confidence_after,
            "utility_before": self.utility_before,
            "utility_after": self.utility_after,
            "learning_delta": self.learning_delta,
            "trigger": self.trigger,
            "evidence": self.evidence,
            "timestamp": self.timestamp,
            "learned": self.learning_delta is not None,
        }


class CognitiveAdaptationStore:
    """Persistent cognitive overlay derived exclusively from real reuse
    outcomes. Keeps per-concept adaptation state, an append-only LearningDelta
    ledger, the adaptation event timeline and the WHY-DID-AEON-CHANGE view.

    The store never writes the Knowledge Graph (KAE authority preserved) and
    never fabricates evidence (I-LKA-11)."""

    def __init__(
        self,
        data_dir: Optional[str] = None,
        file_name: str = ADAPTATION_FILE_NAME,
        event_bus: Any = None,
        max_entries: int = 2000,
    ) -> None:
        self._data_dir = os.path.abspath(data_dir or default_data_dir())
        self._file = os.path.join(self._data_dir, file_name)
        self.event_bus = event_bus
        self._max_entries = max_entries
        self._graph: Any = None
        self._reuse: Any = None
        self._network_service: Any = None
        self._cognitive_state: Any = None
        self._validation: Any = None
        # label → adaptation state (the cognitive overlay)
        self._adaptations: Dict[str, Dict[str, Any]] = {}
        # label → append-only LearningDelta ledger
        self._learning_deltas: Dict[str, List[Dict[str, Any]]] = {}
        # canonical adaptation events (knowledge.adapted / learning.*)
        self._events: List[Dict[str, Any]] = []
        self._load()

    # ── wiring ──────────────────────────────────────────────────────────
    def set_graph(self, kg: Any = None) -> None:
        self._graph = kg

    def set_reuse_store(self, store: Any = None) -> None:
        self._reuse = store

    def set_network_service(self, service: Any = None) -> None:
        self._network_service = service

    def set_cognitive_state(self, state: Any = None) -> None:
        self._cognitive_state = state

    def set_validation(self, validation: Any = None) -> None:
        self._validation = validation

    def _graph(self) -> Any:
        return self._graph

    # ── persistence ─────────────────────────────────────────────────────
    def _load(self) -> None:
        try:
            if os.path.exists(self._file):
                with open(self._file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self._adaptations = dict(data.get("adaptations") or {})
                self._learning_deltas = dict(data.get("learning_deltas") or {})
                self._events = list(data.get("events") or [])
        except Exception:
            log.debug("cognitive_adaptation: load failed", exc_info=True)

    @staticmethod
    def _mark_dirty() -> None:
        """Register this store's module in the central dirty set.

        Every mutation funnels through ``save()``; flagging the module dirty
        here lets the background ``persist()`` loop fold this store's changes
        into ``state.json`` so the canonical snapshot does not lag the
        per-store ``data/*.json`` mirror.
        """
        try:
            from core.persistence import mark_dirty
            mark_dirty("cognitive_adaptation")
        except Exception:
            log.debug("cognitive_adaptation: mark_dirty failed", exc_info=True)

    def save(self) -> None:
        self._mark_dirty()
        try:
            write_state_artifact(self._file, {
                "adaptations": self._adaptations,
                "learning_deltas": {
                    k: v[-self._max_entries:] for k, v in self._learning_deltas.items()
                },
                "events": self._events[-self._max_entries:],
            }, ensure_ascii=False, default=str, indent=None, artifact="cognitive_adaptation.json")
        except Exception:
            log.debug("cognitive_adaptation: save failed", exc_info=True)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "adaptations": self._adaptations,
            "learning_deltas": {
                k: v[-self._max_entries:] for k, v in self._learning_deltas.items()
            },
            "events": self._events[-self._max_entries:],
        }

    def restore(self, data: Optional[Dict[str, Any]]) -> None:
        if not data:
            return
        self._adaptations = dict(data.get("adaptations") or {})
        self._learning_deltas = dict(data.get("learning_deltas") or {})
        self._events = list(data.get("events") or [])

    # ── real evidence helpers ───────────────────────────────────────────
    def _kg_node(self, label: str) -> Any:
        kg = self._graph
        if kg is None:
            return None
        try:
            if hasattr(kg, "find_node"):
                node = kg.find_node(label)
                if node is not None:
                    return node
            for n in getattr(kg, "nodes", {}).values():
                if (getattr(n, "label", "") or "").lower() == label.lower():
                    return n
        except Exception:
            return None
        return None

    def _base_confidence(self, label: str) -> float:
        node = self._kg_node(label)
        if node is not None:
            return _clamp(getattr(node, "confidence", 0.0)) or 0.0
        return 0.0

    def _engaged_events(self, label: str) -> List[Dict[str, Any]]:
        if self._reuse is None:
            return []
        return [
            e for e in self._reuse.use_events(label)
            if e.get("stage") in getattr(self._reuse, "ENGAGED_STAGES", {"activated"})
            or e.get("stage") in ("activated", "used_in_reasoning", "used_in_response")
        ]

    def _success_failure_counts(self, label: str) -> Dict[str, int]:
        """Count real measured outcomes only. An engaged event without a
        before/after pair is INSUFFICIENT (insufficient evidence) — it never
        counts as success, failure OR neutral. Only events carrying BOTH a
        measured before and after confidence contribute to the rate."""
        success = 0
        failure = 0
        neutral = 0
        insufficient = 0
        for e in self._engaged_events(label):
            before = e.get("confidence_before")
            after = e.get("confidence_after")
            if before is None or after is None:
                insufficient += 1
                continue
            if after > before + 1e-9:
                success += 1
            elif after < before - 1e-9:
                failure += 1
            else:
                neutral += 1
        return {"successful": success, "failed": failure,
                "neutral": neutral, "insufficient": insufficient}

    def _measure_utility(self, label: str) -> Optional[float]:
        """Real KnowledgeUtility value from the reuse store, or None."""
        if self._reuse is None:
            return None
        u = self._reuse.utility(label)
        if not u.get("measurable"):
            return None
        return _clamp(u.get("value"))

    def _measure_effectiveness(self, label: str) -> Dict[str, Any]:
        if self._reuse is None:
            return {"measured": False, "confidence_delta": None}
        return self._reuse.effectiveness(label)

    # ── learning rate (adaptive, small) ─────────────────────────────────
    def _adaptive_learning_rate(self, state: Dict[str, Any]) -> float:
        """Lower learning rate as the knowledge matures: a mature concept
        changes more slowly than an uncertain one."""
        base = float(state.get("learning_rate") or LR_MIN)
        reuse_count = int(state.get("reuse_count") or 0)
        contradictions = int(state.get("contradictions") or 0)
        # learning rate recovers slightly on contradiction (revalidation mode)
        if contradictions > 0:
            base = min(LR_MAX, base * (1.0 + 0.5 * min(1.0, contradictions)))
        # saturating decay with reuse: mature knowledge is stable
        base = base * (1.0 - 0.15 * min(1.0, reuse_count / 8.0))
        return max(LR_MIN, min(LR_MAX, round(base, 4)))

    # ── effective overlay ───────────────────────────────────────────────
    def effective_confidence(self, label: str) -> float:
        state = self._adaptations.get((label or "").strip(), {})
        return _clamp(state.get("confidence_effective")) or self._base_confidence(label)

    def effective_utility(self, label: str) -> Optional[float]:
        state = self._adaptations.get((label or "").strip(), {})
        return _clamp(state.get("utility_effective")) if state.get("utility_effective") is not None else self._measure_utility(label)

    def retrieval_priority(self, label: str) -> Optional[float]:
        """Behavioral retrieval priority derived from REAL evidence:
        confidence, utility, success rate, recency, contradiction rate.
        Returns None when there is no reuse evidence at all."""
        label = (label or "").strip()
        state = self._adaptations.get(label)
        if state is None:
            return None
        reuse_count = int(state.get("reuse_count") or 0)
        if reuse_count == 0:
            return None
        confidence = float(state.get("confidence_effective") or 0.0)
        utility = float(state.get("utility_effective") or 0.0)
        total = reuse_count
        success = int(state.get("successful_uses") or 0)
        _failed = int(state.get("failed_uses") or 0)
        contradictions = int(state.get("contradictions") or 0)
        success_rate = success / total if total else 0.0
        contradiction_rate = contradictions / max(1, reuse_count)
        last = float(state.get("last_reuse_at") or 0.0)
        recency = min(1.0, (time.time() - last) / 3600.0) if last else 0.0
        score = (
            0.40 * confidence
            + 0.25 * utility
            + 0.15 * success_rate
            + 0.10 * (1.0 - recency)
            + 0.10 * (1.0 - contradiction_rate)
        )
        return _clamp(score)

    def apply_retrieval_priority(self, node: Dict[str, Any]) -> Dict[str, Any]:
        """Enrich a resolved KG node dict with the adapted retrieval signal
        (read-only enrichment — the KG itself is never modified)."""
        label = str(node.get("label") or "")
        priority = self.retrieval_priority(label)
        node = dict(node)
        node["adapted_retrieval_priority"] = priority
        base = float(node.get("confidence") or 0.0)
        if priority is not None:
            node["effective_retrieval_score"] = _clamp(0.5 * base + 0.5 * priority)
        else:
            node["effective_retrieval_score"] = _clamp(base)
        return node

    # ── learning delta computation (real evidence only) ─────────────────
    def compute_learning_delta(self, label: str) -> Dict[str, Any]:
        """Derive a LearningDelta from real evidence. ``learning_delta`` is
        ``None`` (never 0) when no measured before/after evidence exists."""
        label = (label or "").strip()
        node = self._kg_node(label)
        state = self._adaptations.get(label, {})
        reuse_count = len(self._engaged_events(label))
        counts = self._success_failure_counts(label)
        contradictions = 0
        if self._reuse is not None:
            contradictions = sum(
                1 for c in self._reuse.contradictions()
                if c.get("concept_label") == label)
        effectiveness = self._measure_effectiveness(label)
        measured = bool(effectiveness.get("measured"))
        measured_conf = effectiveness.get("confidence_delta")
        if measured and measured_conf is not None and abs(float(measured_conf)) > 1e-9:
            learning_delta = round(float(measured_conf), 4)
        else:
            learning_delta = None
        return {
            "knowledge_id": getattr(node, "id", "") or label,
            "concept_id": getattr(node, "id", "") if node else "",
            "concept_label": label,
            "source_id": self._source_for(label),
            "reuse_count": reuse_count,
            "successful_uses": counts["successful"],
            "failed_uses": counts["failed"],
            "neutral_uses": counts["neutral"],
            "insufficient_uses": counts["insufficient"],
            "contradictions": contradictions,
            "effectiveness": effectiveness,
            "confidence_before": _clamp(state.get("confidence_effective")),
            "confidence_after": _clamp(self.effective_confidence(label)),
            "utility_before": _clamp(state.get("utility_effective")),
            "utility_after": _clamp(self.effective_utility(label)),
            "learning_delta": learning_delta,
            "trigger": "knowledge_reuse",
            "evidence": [
                {"event_id": e.get("event_id"), "stage": e.get("stage"),
                 "query_id": e.get("query_id"), "timestamp": e.get("timestamp")}
                for e in self._engaged_events(label)[-10:]
            ],
            "timestamp": _now(),
            "learned": learning_delta is not None,
        }

    def _source_for(self, label: str) -> str:
        if self._reuse is not None:
            for e in self._reuse.use_events(label):
                if e.get("source_id"):
                    return e.get("source_id", "")
        node = self._kg_node(label)
        if node is not None:
            sources = getattr(node, "sources", None) or []
            if sources:
                s = sources[0]
                return s if isinstance(s, str) else getattr(s, "source_id", "")
        return ""

    def _outcome_sign(self, event: Dict[str, Any]) -> str:
        """Sign of a single reuse outcome from real measured deltas. Without
        a measured before/after pair → insufficient_evidence. Delegates to the
        single deterministic observation point (measure_reuse_outcome)."""
        from core.knowledge_reuse import measure_reuse_outcome
        out = measure_reuse_outcome(
            {
                "confidence": event.get("confidence_before"),
                "error": event.get("error_before"),
                "doubt": event.get("doubt_before"),
                "reasoning_quality": event.get("reasoning_quality_before"),
            },
            {
                "confidence": event.get("confidence_after"),
                "error": event.get("error_after"),
                "doubt": event.get("doubt_after"),
                "reasoning_quality": event.get("reasoning_quality_after"),
            },
            evidence=event,
        )
        return {
            "positive": LEARNING_POSITIVE,
            "negative": LEARNING_NEGATIVE,
            "neutral": LEARNING_NEUTRAL,
            "insufficient": LEARNING_INSUFFICIENT,
        }[out["sign"]]

    # ── adaptation application ──────────────────────────────────────────
    def apply_reuse_outcome(self, event: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Turn a real engaged reuse event into cognitive adaptation.

        Only engaged stages count as experience. The learning delta is
        derived from the measured outcome pair carried by the event; when the
        pair is missing the event is a neutral experience and NO learning
        claim is made.
        """
        label = str(event.get("concept_label") or "").strip()
        if not label:
            return None
        stage = str(event.get("stage") or "retrieved")
        if stage not in ("activated", "used_in_reasoning", "used_in_response"):
            return None
        state = self._adaptations.setdefault(label, self._new_state(label))
        state["reuse_count"] = int(state.get("reuse_count") or 0) + 1
        state["last_reuse_at"] = _now()
        if not state.get("source_id"):
            state["source_id"] = event.get("source_id", "")
        sign = self._outcome_sign(event)
        evidence = self._event_evidence_strength(event)

        if sign == LEARNING_POSITIVE:
            state["successful_uses"] = int(state.get("successful_uses") or 0) + 1
        elif sign == LEARNING_NEGATIVE:
            state["failed_uses"] = int(state.get("failed_uses") or 0) + 1
        else:
            state["neutral_uses"] = int(state.get("neutral_uses") or 0) + 1

        base_conf = self._base_confidence(label)
        # baseline the effective confidence on the KG confidence if never set
        if not state.get("initialized"):
            state["confidence_effective"] = _clamp(base_conf)
            state["initialized"] = True
        if state.get("utility_effective") is None:
            state["utility_effective"] = self._measure_utility(label)

        # prior cognitive overlay state (real), before this outcome
        before_conf = float(state.get("confidence_effective") or 0.0)
        before_util = state.get("utility_effective")

        learning_rate = self._adaptive_learning_rate(state)
        state["learning_rate"] = learning_rate
        confidence = float(state.get("confidence_effective") or 0.0)
        utility = float(state.get("utility_effective") or 0.0)

        delta = None
        if sign == LEARNING_POSITIVE and evidence > 0:
            delta = learning_rate * evidence * (1.0 - confidence) * max(0.05, utility)
            state["confidence_effective"] = _clamp(confidence + delta)
        elif sign == LEARNING_NEGATIVE and evidence > 0:
            delta = -learning_rate * evidence * confidence * max(0.05, utility)
            state["confidence_effective"] = _clamp(confidence + delta)
            state["revalidation_required"] = True
        if sign == LEARNING_POSITIVE:
            state["status"] = STATE_MATURE if int(state.get("reuse_count") or 0) >= 3 else STATE_ACTIVE

        # utility moves with the measured outcome (small, incremental)
        measured_util = self._measure_utility(label)
        if measured_util is not None:
            state["utility_effective"] = _clamp(
                0.7 * float(state.get("utility_effective") or measured_util)
                + 0.3 * measured_util)

        learning_delta = self.compute_learning_delta(label)
        ld = LearningDelta(
            knowledge_id=learning_delta["knowledge_id"],
            concept_id=learning_delta["concept_id"],
            source_id=learning_delta["source_id"],
            reuse_count=learning_delta["reuse_count"],
            successful_uses=learning_delta["successful_uses"],
            failed_uses=learning_delta["failed_uses"],
            contradictions=learning_delta["contradictions"],
            effectiveness=learning_delta["effectiveness"],
            confidence_before=before_conf,
            confidence_after=float(state.get("confidence_effective") or 0.0),
            utility_before=before_util,
            utility_after=state.get("utility_effective"),
            learning_delta=_clamp(delta, lo=-1.0) if sign in (LEARNING_POSITIVE, LEARNING_NEGATIVE) and evidence > 0 else None,
            trigger="knowledge_reuse",
            evidence=[{
                "event_id": event.get("event_id"), "stage": stage,
                "query_id": event.get("query_id"), "query": event.get("query", ""),
                "confidence_before": event.get("confidence_before"),
                "confidence_after": event.get("confidence_after"),
            }],
        )
        self._learning_deltas.setdefault(label, []).append(ld.to_dict())
        self._learning_deltas[label] = self._learning_deltas[label][-self._max_entries:]
        self._record_adaptation_event(label, sign, ld, state, event)
        if self._network_service is not None:
            self._apply_neural_adaptation(label, sign, ld)
        self._update_cognitive_state(label, sign, ld)
        self.save()
        return ld.to_dict()

    def _new_state(self, label: str) -> Dict[str, Any]:
        return {
            "concept": label,
            "concept_id": getattr(self._kg_node(label), "id", "") if self._kg_node(label) else "",
            "source_id": "",
            "confidence_effective": None,
            "utility_effective": None,
            "retrieval_priority": None,
            "learning_rate": 0.02,
            "reuse_count": 0,
            "successful_uses": 0,
            "failed_uses": 0,
            "neutral_uses": 0,
            "contradictions": 0,
            "revalidation_required": False,
            "status": STATE_ACTIVE,
            "initialized": False,
            "created_at": _now(),
            "last_reuse_at": 0.0,
        }

    def _event_evidence_strength(self, event: Dict[str, Any]) -> float:
        """Magnitude of the measured outcome (evidence strength in [0,1])."""
        before = event.get("confidence_before")
        after = event.get("confidence_after")
        if before is None or after is None:
            return 0.0
        return _clamp(abs(float(after) - float(before)))

    # ── contradiction → negative learning ───────────────────────────────
    def apply_contradiction(self, label: str, *, evidence_a: str = "",
                            evidence_b: str = "", source_id: str = "",
                            confidence: Optional[float] = None) -> Dict[str, Any]:
        """Negative learning from a real contradiction. Confidence is lowered
        incrementally, contradiction count raised, revalidation flagged.
        History is preserved."""
        label = (label or "").strip()
        if not label:
            return {"learned": False, "reason": "no concept"}
        state = self._adaptations.setdefault(label, self._new_state(label))
        state["contradictions"] = int(state.get("contradictions") or 0) + 1
        state["revalidation_required"] = True
        state["status"] = STATE_CONTRADICTED
        confidence = float(state.get("confidence_effective") or self._base_confidence(label) or 0.0)
        # A verified contradiction WITHDRAWS the measured reuse gain, mirroring
        # the positive path (compute_learning_delta derives its delta from the
        # measured before/after evidence). The previous formula
        # (-learning_rate * confidence * 0.5) was proportional to the current
        # confidence, so on a concept whose effective confidence had decayed
        # towards zero (measured: 0.0002 after real reuse) the penalty rounded
        # to -0.0 and the negative learning was a numeric no-op: the state
        # flipped to CONTRADICTED while the confidence never moved.
        baseline = 0.0
        if self._reuse is not None:
            try:
                baseline = float((self._reuse.baseline(label) or {}).get("confidence") or 0.0)
            except Exception:
                baseline = 0.0
        before = confidence
        withdrawn = before - baseline
        if withdrawn <= 0.0:
            # nothing was gained over the pre-use baseline: the reuse
            # confidence itself is no longer supported, so that is what gets
            # revoked. A concept that never accumulated any confidence keeps a
            # zero delta and is still revoked by state (CONTRADICTED +
            # revalidation_required), which is the enforcement surface.
            withdrawn = before
        delta = -abs(withdrawn) if withdrawn > 0.0 else 0.0
        state["confidence_effective"] = _clamp(confidence + delta)
        after = float(state.get("confidence_effective") or 0.0)
        ld = LearningDelta(
            knowledge_id=label, concept_id=state.get("concept_id", ""),
            source_id=source_id or state.get("source_id", ""),
            reuse_count=int(state.get("reuse_count") or 0),
            successful_uses=int(state.get("successful_uses") or 0),
            failed_uses=int(state.get("failed_uses") or 0),
            contradictions=int(state.get("contradictions") or 0),
            effectiveness=self._measure_effectiveness(label),
            confidence_before=before, confidence_after=after,
            utility_before=state.get("utility_effective"),
            utility_after=self.effective_utility(label),
            learning_delta=_clamp(delta, lo=-1.0),
            trigger="contradiction",
            evidence=[{"evidence_a": (evidence_a or "")[:240],
                       "evidence_b": (evidence_b or "")[:240]}],
        )
        self._learning_deltas.setdefault(label, []).append(ld.to_dict())
        self._learning_deltas[label] = self._learning_deltas[label][-self._max_entries:]
        self._record_adaptation_event(label, LEARNING_NEGATIVE, ld, state, {
            "event_id": _event_id(), "stage": "contradiction",
            "source_id": source_id or "", "query_id": "", "query": "",
            "confidence_before": before, "confidence_after": after,
        })
        if self._network_service is not None:
            self._apply_neural_adaptation(label, LEARNING_NEGATIVE, ld)
        self._update_cognitive_state(label, LEARNING_NEGATIVE, ld)
        self.save()
        return ld.to_dict()

    # ── reconstruction (provenance preserved) ───────────────────────────
    def record_reconstruction(self, label: str, *, source_id: str = "") -> Dict[str, Any]:
        """Mark a concept revalidated after a real reprocessing pass over its
        persistent source. The full history (learning deltas, contradictions)
        is retained — H(t+1) ⊇ H(t)."""
        label = (label or "").strip()
        state = self._adaptations.setdefault(label, self._new_state(label))
        state["revalidation_required"] = False
        state["status"] = STATE_ACTIVE
        state["contradictions"] = max(0, int(state.get("contradictions") or 0) - 1)
        self._record_event({
            "event_id": _event_id(),
            "timestamp": _now(),
            "event_type": "knowledge.reconstructed",
            "concept_label": label,
            "source_id": source_id or state.get("source_id", ""),
            "learning": "reconstruction",
            "status": state["status"],
            "provenance": {"source_id": source_id or "", "reprocessing": True},
        })
        self.save()
        return state

    # ── neural adaptation (real, observable, bounded) ───────────────────
    def _apply_neural_adaptation(self, label: str, sign: str,
                                 ld: LearningDelta) -> None:
        # no real learning signal → the neural substrate is untouched
        if sign not in (LEARNING_POSITIVE, LEARNING_NEGATIVE):
            return
        if ld.learning_delta is None or abs(ld.learning_delta) <= 1e-9:
            return
        try:
            service = self._network_service
            if service is None or not hasattr(service, "on_reuse_experience"):
                return
            deltas = service.on_reuse_experience(
                concept=label,
                outcome_sign=sign,
                evidence_strength=float(ld.learning_delta or 0.0) if ld.learning_delta is not None else 0.0,
                confidence=float(ld.confidence_after or 0.0),
                source_id=ld.source_id or "",
                learning_delta=ld.learning_delta,
            )
            self._record_event({
                "event_id": _event_id(),
                "timestamp": _now(),
                "event_type": "knowledge.adapted.neural",
                "concept_label": label,
                "source_id": ld.source_id or "",
                "learning": sign,
                "neural_deltas": deltas,
                "provenance": {"learning_delta_id": id(ld)},
            })
        except Exception:
            log.debug("cognitive_adaptation: neural adaptation failed", exc_info=True)

    # ── cognitive state S(t) ────────────────────────────────────────────
    def _update_cognitive_state(self, label: str, sign: str,
                                ld: LearningDelta) -> None:
        try:
            cs = self._cognitive_state
            if cs is None:
                return
            before = cs.to_dict() if hasattr(cs, "to_dict") else {}
            _state = self._adaptations.get(label, {})
            updated = {
                "network": before.get("network") or {},
                "memory": before.get("memory") or {},
                "concepts": {
                    **(before.get("concepts") or {}),
                    "adapted_concepts": list(self._adaptations.keys()),
                    "adapted_concepts_count": len(self._adaptations),
                },
                "language": before.get("language") or {},
                "world_model": before.get("world_model") or {},
                "identity": before.get("identity") or {},
                "goals": before.get("goals") or {},
                "autonomy": before.get("autonomy") or {},
                "experience": {
                    **(before.get("experience") or {}),
                    "learning_deltas": sum(len(v) for v in self._learning_deltas.values()),
                    "last_learning": sign,
                    "last_concept": label,
                    "confidence_after": ld.confidence_after,
                    "utility_after": ld.utility_after,
                },
            }
            cs.update(updated)
            self._record_event({
                "event_id": _event_id(),
                "timestamp": _now(),
                "event_type": "cognitive.state.updated",
                "concept_label": label,
                "learning": sign,
                "state_before": before,
                "state_after": cs.to_dict() if hasattr(cs, "to_dict") else updated,
            })
        except Exception:
            log.debug("cognitive_adaptation: cognitive state update failed",
                      exc_info=True)

    # ── event recording / publishing ────────────────────────────────────
    def _record_event(self, entry: Dict[str, Any], publish: bool = False) -> None:
        self._events.append(entry)
        self._events = self._events[-self._max_entries:]
        if publish and self.event_bus is not None:
            try:
                self.event_bus.publish(
                    entry.get("event_type", "knowledge.adapted"),
                    dict(entry), source="cognitive_adaptation")
            except Exception:
                log.debug("cognitive_adaptation: publish failed", exc_info=True)
        self.save()

    def _record_adaptation_event(self, label: str, sign: str,
                                 ld: LearningDelta, state: Dict[str, Any],
                                 event: Dict[str, Any]) -> None:
        entry = {
            "event_id": _event_id(),
            "timestamp": _now(),
            "event_type": "knowledge.adapted",
            "concept_label": label,
            "source_id": ld.source_id or "",
            "learning": sign,
            "learned": ld.learning_delta is not None,
            "confidence_before": ld.confidence_before,
            "confidence_after": ld.confidence_after,
            "utility_before": ld.utility_before,
            "utility_after": ld.utility_after,
            "learning_delta": ld.learning_delta,
            "reuse_count": ld.reuse_count,
            "successful_uses": ld.successful_uses,
            "failed_uses": ld.failed_uses,
            "contradictions": ld.contradictions,
            "status": state.get("status", STATE_ACTIVE),
            "stage": event.get("stage", ""),
            "query": event.get("query", ""),
            "query_id": event.get("query_id", ""),
            "retrieval_priority": self.retrieval_priority(label),
            "provenance": {"trigger": ld.trigger, "evidence": ld.evidence},
        }
        self._record_event(entry, publish=True)
        if self.event_bus is not None:
            try:
                self.event_bus.publish(
                    "knowledge.learning",
                    {"concept_label": label, "learning": sign,
                     "learned": ld.learning_delta is not None,
                     "learning_delta": ld.learning_delta,
                     "timestamp": _now()},
                    source="cognitive_adaptation")
            except Exception:
                log.debug("cognitive_adaptation: learning publish failed",
                          exc_info=True)

    # ── why did AEON change? ────────────────────────────────────────────
    def why_changed(self, label: str) -> Dict[str, Any]:
        """Full longitudinal explanation of the last adaptation, or an honest
        "AEON DID NOT LEARN" when evidence is insufficient."""
        label = (label or "").strip()
        state = self._adaptations.get(label)
        deltas = self._learning_deltas.get(label, [])
        if not state and not deltas:
            return {
                "concept": label, "learned": False,
                "reason": "insufficient evidence",
                "statement": "AEON DID NOT LEARN — no reuse evidence exists yet.",
            }
        last = deltas[-1] if deltas else {}
        learned = bool(last.get("learned")) if last else False
        if not learned:
            return {
                "concept": label, "learned": False,
                "reason": "insufficient evidence",
                "statement": "AEON DID NOT LEARN — knowledge was reused but no "
                             "measured before/after outcome justified a cognitive "
                             "change.",
                "trigger": last.get("trigger") or "knowledge_reuse",
                "reuse_count": last.get("reuse_count"),
                "evidence": last.get("evidence", [])[-3:],
            }
        affected = self._affected_structures(label)
        return {
            "concept": label,
            "learned": True,
            "trigger": {"type": last.get("trigger") or "knowledge_reuse",
                        "source": last.get("source_id", "")},
            "evidence": last.get("evidence", []),
            "previous_confidence": last.get("confidence_before"),
            "new_confidence": last.get("confidence_after"),
            "previous_utility": last.get("utility_before"),
            "new_utility": last.get("utility_after"),
            "learning_delta": last.get("learning_delta"),
            "effective": last.get("effectiveness") or {},
            "reuse_count": last.get("reuse_count"),
            "successful_uses": last.get("successful_uses"),
            "failed_uses": last.get("failed_uses"),
            "contradictions": last.get("contradictions"),
            "affected_concepts": affected["concepts"],
            "affected_relations": affected["relations"],
            "affected_neural_structures": affected["neural"],
            "source": last.get("source_id", ""),
            "timestamp": last.get("timestamp"),
            "statement": "AEON changed because measured reuse evidence "
                         "justified a small cognitive update.",
        }

    def _affected_structures(self, label: str) -> Dict[str, List[str]]:
        concepts = [label]
        relations: List[str] = []
        node = self._kg_node(label)
        if node is not None and self._graph is not None:
            sid = getattr(node, "id", "") or ""
            try:
                kg = self._graph
                for edge in getattr(kg, "edges", []) or []:
                    if str(getattr(edge, "source_id", "")) == sid or str(getattr(edge, "target_id", "")) == sid:
                        relations.append(getattr(edge, "relation_type", "relation"))
            except Exception as e:
                log_silent_error("cognitive_adaptation", "kg_read", exc=e, note="relations read fallback")
        neural = ["cognitive_engine"]
        if self._network_service is not None:
            try:
                st = self._network_service.get_state() if hasattr(self._network_service, "get_state") else {}
                neural = list((st.get("networks") or {}).keys())[:6] or neural
            except Exception as e:
                log_silent_error("cognitive_adaptation", "network_state", exc=e, note="neural state read fallback")
        return {"concepts": concepts[:8], "relations": relations[:8],
                "neural": neural}

    # ── longitudinal timeline ───────────────────────────────────────────
    def timeline(self, label: str) -> Dict[str, Any]:
        """Merge the real concept evolution timeline (reuse store) with the
        adaptation events into a single longitudinal history T0..T13."""
        label = (label or "").strip()
        entries: List[Dict[str, Any]] = []
        if self._reuse is not None:
            tl = self._reuse.concept_timeline(label)
            for ev in tl.get("events", []):
                etype = ev.get("event", "used")
                stage_map = {
                    "created": "T3 concept created",
                    "reinforced": "T4 consolidated",
                    "relation_added": "T2 relation created",
                    "inference_added": "T3 concept created",
                    "contradicted": "T10 contradiction",
                    "decayed": "T10 contradiction",
                    "reconstructed": "T12 reconstruction",
                    "consolidated": "T4 consolidated",
                    "used": "T5 reuse",
                    "reused": "T5 reuse",
                    "reused_again": "T9 reuse again",
                }
                entries.append({
                    "timestamp": ev.get("timestamp"),
                    "stage": stage_map.get(etype, "T5 reuse"),
                    "event": etype,
                    "source": ev.get("source", ""),
                    "confidence": ev.get("confidence"),
                    "provenance": ev.get("provenance"),
                })
        for ev in self._events:
            if ev.get("concept_label") != label:
                continue
            etype = ev.get("event_type", "")
            if etype == "knowledge.adapted":
                stage = ("T8 adaptation" if ev.get("learned")
                         else "T7 learning")
            elif etype == "knowledge.adapted.neural":
                stage = "T8 adaptation"
            elif etype == "knowledge.reconstructed":
                stage = "T12 reconstruction"
            elif etype == "cognitive.state.updated":
                stage = "T8 adaptation"
            else:
                continue
            entries.append({
                "timestamp": ev.get("timestamp"),
                "stage": stage,
                "event": etype,
                "source": ev.get("source_id", ""),
                "confidence": ev.get("confidence_after"),
                "learning": ev.get("learning"),
                "learning_delta": ev.get("learning_delta"),
                "provenance": ev.get("provenance"),
            })
        entries.sort(key=lambda t: t.get("timestamp") or 0)
        return {"concept": label, "events": entries}

    # ── overview / adaptations ──────────────────────────────────────────
    def overview(self) -> Dict[str, Any]:
        adapted = [l for l, s in self._adaptations.items()
                   if int(s.get("reuse_count") or 0) > 0]
        learned = [l for l in adapted if any(
            bool(d.get("learned")) for d in self._learning_deltas.get(l, []))]
        negative = [l for l in adapted if any(
            d.get("trigger") == "contradiction" for d in self._learning_deltas.get(l, []))]
        return {
            "adapted_concepts": len(adapted),
            "learned_concepts": len(learned),
            "negative_learning_concepts": len(negative),
            "learning_deltas": sum(len(v) for v in self._learning_deltas.values()),
            "adaptation_events": len(self._events),
            "concepts": [
                {
                    "concept": l,
                    "reuse_count": int(s.get("reuse_count") or 0),
                    "status": s.get("status", STATE_ACTIVE),
                    "confidence": self.effective_confidence(l),
                    "utility": self.effective_utility(l),
                    "retrieval_priority": self.retrieval_priority(l),
                    "revalidation_required": bool(s.get("revalidation_required")),
                    "last_learning": (self._learning_deltas.get(l, []) or [{}])[-1].get("learning_delta"),
                }
                for l, s in self._adaptations.items()
                if int(s.get("reuse_count") or 0) > 0
            ][:50],
        }

    def adaptations(self, limit: int = 50) -> List[Dict[str, Any]]:
        out = []
        for ev in self._events[-limit:]:
            if ev.get("event_type") == "knowledge.adapted":
                out.append(dict(ev))
        return out

    def learning_deltas(self, label: str) -> List[Dict[str, Any]]:
        return list(self._learning_deltas.get((label or "").strip(), []))

    def state(self) -> Dict[str, Any]:
        return {
            "adaptations_count": len(self._adaptations),
            "events_count": len(self._events),
            "saved_at": _now(),
        }

    def reset(self) -> None:
        self._adaptations = {}
        self._learning_deltas = {}
        self._events = []
        self.save()
