"""Source Continuum — cognitive revisit of already-acquired sources.

Architecture (AEON extension, not a rewrite):

    SOURCE -> EXTRACTION -> CANDIDATE -> VALIDATION -> KNOWLEDGE -> MEMORY
                                   ^                                   |
                                   +---------- REVISIT  <-------------+

A source is a persistent, re-elaborable entity (SOURCE != KNOWLEDGE). A
source can exist even when only a small part of its content has become
knowledge. Everything that was NOT yet extracted stays part of AEON's source
memory ("H(t): History is never deleted") and can be revisited later when
new experience, concepts, contradictions, knowledge gaps, doubt or context
changes make it useful.

Hard constraints honoured here:

  * NO LLM. Extraction is the existing local ``knowledge_extraction``
    pipeline; validation is the existing ``ValidationPipeline``; the ONLY
    knowledge write path is the KAE (``KnowledgeAcquisitionEngine``). This
    module never writes to the Knowledge Graph directly.
  * REJECTED != DELETED. Rejected regions keep provenance and state.
  * The revisit planner is adaptive, provenance-aware and budget-aware: it
    never re-reads everything and never loops forever.
  * Every revisit produces a persistent ``SourceProcessingTrace``.
"""
from __future__ import annotations

import hashlib
import logging
import re
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

log = logging.getLogger("aeon")


def register_ingested_source(
    content: str,
    origin: str,
    source_type: str = "document",
    provenance: Optional[Dict[str, Any]] = None,
    initial_process: bool = True,
) -> Optional[Dict[str, Any]]:
    """Lazy bridge: register a just-ingested source into the Source Continuum.

    Called by the file/web ingestion pipelines (non-protected modules) so that
    every ingested source becomes a persistent, re-elaborable ``SourceRecord``
    instead of being processed once and abandoned. Routes through the
    versioned ``reingest_source`` path: re-ingesting the SAME origin with the
    SAME content is a ``no-op`` (no re-extraction), while changed content
    creates a NEW VERSION of the same source (update/reinforce/conflicting/
    obsolete decision derived from real runtime state). No-op (returns
    ``None``) when the continuum is not wired. Never raises.
    """
    try:
        from core.state_manager import get_state
        state = get_state()
        continuum = getattr(state, "source_continuum", None)
        if continuum is None:
            return None
        summary = continuum.reingest_source(
            content=content,
            origin=origin,
            source_type=source_type,
            provenance=dict(provenance or {}),
            initial_process=initial_process,
        )
        summary.setdefault("registered", True)
        return summary
    except Exception:
        log.debug("source_continuum: register_ingested_source failed for '%s'",
                  origin, exc_info=True)
        return None


# ── unit cognitive states ────────────────────────────────────────────────
STATE_UNSEEN = "unseen"                  # never elaborated
STATE_EXTRACTED = "extracted"            # extraction attempted (may be empty)
STATE_PENDING = "pending"                # candidate awaiting validation
STATE_VALIDATED = "validated"            # knowledge written through the KAE
STATE_REJECTED = "rejected"              # rejected by validation (kept!)
STATE_CONFLICTING = "conflicting"        # conflicts with consolidated knowledge
STATE_CONSOLIDATED = "consolidated"      # stable, no new yield on re-check
STATE_REVISIT_REQUIRED = "revisit_required"
STATE_OBSOLETE = "obsolete"

ALL_STATES = {
    STATE_UNSEEN, STATE_EXTRACTED, STATE_PENDING, STATE_VALIDATED,
    STATE_REJECTED, STATE_CONFLICTING, STATE_CONSOLIDATED,
    STATE_REVISIT_REQUIRED, STATE_OBSOLETE,
}

UNRESOLVED_STATES = {
    STATE_UNSEEN, STATE_PENDING, STATE_REJECTED, STATE_CONFLICTING,
    STATE_REVISIT_REQUIRED, STATE_OBSOLETE,
}

# ── artifact-level lifecycle states (source evolution map) ───────────────
LIFECYCLE_RECEIVED = "received"                      # registered, not segmented yet
LIFECYCLE_INGESTED = "ingested"                      # units materialized
LIFECYCLE_SEGMENTED = "segmented"                    # segments with hash/position
LIFECYCLE_PARTIALLY_PROCESSED = "partially_processed"
LIFECYCLE_PROCESSED = "processed"                    # every segment elaborated ≥1x
LIFECYCLE_KNOWLEDGE_EXTRACTED = "knowledge_extracted"
LIFECYCLE_VALIDATED = "validated"                    # ≥1 segment produced validated knowledge
LIFECYCLE_CONFLICTING = "conflicting"                # ≥1 conflicting segment
LIFECYCLE_PENDING = "pending"                        # ≥1 candidate awaiting validation
LIFECYCLE_REJECTED = "rejected"                      # all segments rejected (kept!)
LIFECYCLE_LOW_RELEVANCE = "low_relevance"            # no yield and below relevance floor
LIFECYCLE_OBSOLETE = "obsolete"                      # knowledge superseded
LIFECYCLE_REPROCESS_REQUIRED = "reprocess_required"  # a trigger requested re-elaboration
LIFECYCLE_REPROCESSING = "reprocessing"              # in-flight reprocessing
LIFECYCLE_CONSOLIDATED = "consolidated"              # stable, high knowledge coverage
LIFECYCLE_ARCHIVED = "archived"                      # terminal, excluded from planning

ALL_LIFECYCLES = {
    LIFECYCLE_RECEIVED, LIFECYCLE_INGESTED, LIFECYCLE_SEGMENTED,
    LIFECYCLE_PARTIALLY_PROCESSED, LIFECYCLE_PROCESSED,
    LIFECYCLE_KNOWLEDGE_EXTRACTED, LIFECYCLE_VALIDATED, LIFECYCLE_CONFLICTING,
    LIFECYCLE_PENDING, LIFECYCLE_REJECTED, LIFECYCLE_LOW_RELEVANCE,
    LIFECYCLE_OBSOLETE, LIFECYCLE_REPROCESS_REQUIRED, LIFECYCLE_REPROCESSING,
    LIFECYCLE_CONSOLIDATED, LIFECYCLE_ARCHIVED,
}

# lifecycle states that still hold recoverable material (never deleted)
RECOVERABLE_LIFECYCLES = {
    LIFECYCLE_PARTIALLY_PROCESSED, LIFECYCLE_PROCESSED, LIFECYCLE_PENDING,
    LIFECYCLE_REJECTED, LIFECYCLE_CONFLICTING, LIFECYCLE_LOW_RELEVANCE,
    LIFECYCLE_OBSOLETE, LIFECYCLE_REPROCESS_REQUIRED,
}

# ── Expected Information Gain weights (configurable, I-SOURCE-5) ─────────
EIG_WEIGHTS = {
    "relevance": 0.25,
    "novelty": 0.20,
    "uncertainty": 0.20,
    "knowledge_gap": 0.20,
    "demand": 0.15,
}

# ── reprocessing trigger types (I-SOURCE-4) ─────────────────────────────
TRIGGER_DEMAND = "demand"
TRIGGER_CURIOSITY = "curiosity"
TRIGGER_ERROR = "error"
TRIGGER_CONCEPT = "concept"
TRIGGER_SCHEDULED = "scheduled"
TRIGGER_MANUAL = "manual"
ALL_TRIGGERS = {
    TRIGGER_DEMAND, TRIGGER_CURIOSITY, TRIGGER_ERROR,
    TRIGGER_CONCEPT, TRIGGER_SCHEDULED, TRIGGER_MANUAL,
}

_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")
_MAX_UNIT_CHARS = 2000


def _now() -> float:
    return time.time()


def _sha256(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8", "ignore")).hexdigest()


def source_label(source_type: str, origin: str) -> str:
    """``<type>:<origin>``, without doubling a prefix the origin already carries.

    The web pipeline registers origins already labelled ``web:<url>``.
    """
    origin = str(origin or "")
    prefix = f"{source_type}:"
    return origin if origin.startswith(prefix) else f"{prefix}{origin}"


def normalize_origin(origin: str) -> str:
    """Canonical, stable identity key for a source origin.

    Two registrations of the SAME origin (same URL, same file) collapse to
    the same key so the continuum can detect changed/unchanged content and
    build a version chain instead of creating unrelated duplicates.
    """
    return re.sub(r"\s+", " ", (origin or "").strip().lower())


def chunk_text(text: str, max_chars: int = _MAX_UNIT_CHARS,
               min_chars: int = 16) -> List[str]:
    """Deterministic unitizer: sentences joined when below ``min_chars``."""
    if not text:
        return []
    parts = [p.strip() for p in _SENT_SPLIT.split(text) if p.strip()]
    units: List[str] = []
    current = ""
    for part in parts:
        if not current:
            current = part
        elif len(current) + len(part) <= max_chars:
            current = f"{current} {part}"
        else:
            units.append(current[:max_chars])
            current = part
        if len(current) >= max_chars:
            units.append(current[:max_chars])
            current = ""
    if current and len(current) >= min_chars:
        units.append(current[:max_chars])
    elif current and not units:
        units.append(current[:max_chars])
    return units


# ── models ────────────────────────────────────────────────────────────────

@dataclass
class SourceUnit:
    index: int
    text: str
    state: str = STATE_UNSEEN
    candidates: List[str] = field(default_factory=list)
    concepts_hits: int = 0
    revisit_count: int = 0
    first_processed_at: float = 0.0
    last_processed_at: float = 0.0
    provenance: List[Dict[str, Any]] = field(default_factory=list)
    # ── segment fields (source evolution vocabulary, additive) ──────────
    content_hash: str = ""
    relevance: float = 0.0
    confidence: float = 0.0
    knowledge_extracted: int = 0

    @property
    def segment_id(self) -> str:
        return "seg_%d" % self.index

    @property
    def position(self) -> int:
        return self.index

    @property
    def processed(self) -> bool:
        return self.state != STATE_UNSEEN

    def to_dict(self) -> Dict[str, Any]:
        return {
            "index": self.index,
            "segment_id": self.segment_id,
            "text": self.text,
            "state": self.state,
            "candidates": self.candidates[-20:],
            "concepts_hits": self.concepts_hits,
            "revisit_count": self.revisit_count,
            "first_processed_at": round(self.first_processed_at, 3),
            "last_processed_at": round(self.last_processed_at, 3),
            "provenance": self.provenance[-5:],
            "content_hash": self.content_hash,
            "relevance": round(self.relevance, 4),
            "confidence": round(self.confidence, 4),
            "knowledge_extracted": self.knowledge_extracted,
            "position": self.position,
            "processed": self.processed,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "SourceUnit":
        return cls(
            index=int(data.get("index", 0)),
            text=str(data.get("text", "")),
            state=str(data.get("state", STATE_UNSEEN)) if str(data.get("state", STATE_UNSEEN)) in ALL_STATES else STATE_UNSEEN,
            candidates=list(data.get("candidates", [])),
            concepts_hits=int(data.get("concepts_hits", 0)),
            revisit_count=int(data.get("revisit_count", 0)),
            first_processed_at=float(data.get("first_processed_at", 0.0)),
            last_processed_at=float(data.get("last_processed_at", 0.0)),
            provenance=list(data.get("provenance", [])),
            content_hash=str(data.get("content_hash", "")),
            relevance=float(data.get("relevance", 0.0)),
            confidence=float(data.get("confidence", 0.0)),
            knowledge_extracted=int(data.get("knowledge_extracted", 0)),
        )


@dataclass
class SourceProcessingTrace:
    source_id: str
    region: int                      # unit index
    previous_state: str
    new_state: str
    reason_for_revisit: str
    concepts_before: int
    concepts_after: int
    knowledge_before: int
    knowledge_after: int
    confidence_before: float
    confidence_after: float
    contradictions_detected: List[str] = field(default_factory=list)
    new_relations: int = 0
    reinforced_relations: int = 0
    learning_delta: float = 0.0
    timestamp: float = field(default_factory=_now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source_id": self.source_id,
            "region": self.region,
            "previous_state": self.previous_state,
            "new_state": self.new_state,
            "reason_for_revisit": self.reason_for_revisit,
            "concepts_before": self.concepts_before,
            "concepts_after": self.concepts_after,
            "knowledge_before": self.knowledge_before,
            "knowledge_after": self.knowledge_after,
            "confidence_before": round(self.confidence_before, 4),
            "confidence_after": round(self.confidence_after, 4),
            "contradictions_detected": self.contradictions_detected[-10:],
            "new_relations": self.new_relations,
            "reinforced_relations": self.reinforced_relations,
            "learning_delta": round(self.learning_delta, 4),
            "timestamp": round(self.timestamp, 3),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "SourceProcessingTrace":
        return cls(
            source_id=str(data.get("source_id", "")),
            region=int(data.get("region", -1)),
            previous_state=str(data.get("previous_state", "")),
            new_state=str(data.get("new_state", "")),
            reason_for_revisit=str(data.get("reason_for_revisit", "")),
            concepts_before=int(data.get("concepts_before", 0)),
            concepts_after=int(data.get("concepts_after", 0)),
            knowledge_before=int(data.get("knowledge_before", 0)),
            knowledge_after=int(data.get("knowledge_after", 0)),
            confidence_before=float(data.get("confidence_before", 0.0)),
            confidence_after=float(data.get("confidence_after", 0.0)),
            contradictions_detected=list(data.get("contradictions_detected", [])),
            new_relations=int(data.get("new_relations", 0)),
            reinforced_relations=int(data.get("reinforced_relations", 0)),
            learning_delta=float(data.get("learning_delta", 0.0)),
            timestamp=float(data.get("timestamp", _now())),
        )


@dataclass
class SourceRecord:
    source_id: str
    origin: str
    source_type: str = "document"
    provenance: Dict[str, Any] = field(default_factory=dict)
    content_hash: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)
    acquisition_timestamp: float = field(default_factory=_now)
    processing_version: int = 0
    units: List[SourceUnit] = field(default_factory=list)
    processing_history: List[SourceProcessingTrace] = field(default_factory=list)
    status: str = "acquired"
    utility: float = 0.3
    novelty: float = 1.0
    uncertainty: float = 0.0
    revisit_priority: float = 0.0
    last_revisit_at: float = 0.0
    revisit_count: int = 0
    # ── artifact-level lifecycle (source evolution, additive) ───────────
    lifecycle: str = LIFECYCLE_RECEIVED
    lifecycle_updated_at: float = 0.0
    relevance: float = 0.0
    importance: float = 0.0
    confidence: float = 0.0
    parent_source_id: str = ""
    derived_from: str = ""
    reprocess_count: int = 0
    last_reprocessed_at: float = 0.0
    archived_at: float = 0.0
    # ── versioning per origin (additive, source web cycle) ───────────────
    origin_key: str = ""                 # canonical identity of the origin
    source_version: int = 1              # monotonic version within the chain
    previous_source_id: str = ""         # v(n-1) record in the chain
    next_source_id: str = ""             # v(n+1) record in the chain
    last_reingest_decision: str = ""     # new/update/reinforce/obsolete/no-op/conflicting

    @property
    def artifact_id(self) -> str:
        return self.source_id

    @property
    def processing_ratio(self) -> float:
        return self.processing_coverage

    # ── coverage (computed) ───────────────────────────────────────────────
    @property
    def total_units(self) -> int:
        return len(self.units)

    @property
    def processed_units(self) -> int:
        return sum(1 for u in self.units if u.state != STATE_UNSEEN)

    @property
    def unresolved_units(self) -> int:
        return sum(1 for u in self.units if u.state in UNRESOLVED_STATES)

    @property
    def processing_coverage(self) -> float:
        return self.processed_units / self.total_units if self.total_units else 0.0

    @property
    def semantic_coverage(self) -> float:
        if not self.total_units:
            return 0.0
        return sum(1 for u in self.units
                   if u.state not in (STATE_UNSEEN, STATE_EXTRACTED)
                   and u.concepts_hits > 0) / self.total_units

    @property
    def knowledge_coverage(self) -> float:
        if not self.total_units:
            return 0.0
        return sum(1 for u in self.units
                   if u.state in (STATE_VALIDATED, STATE_CONSOLIDATED)) / self.total_units

    # ── serialization ────────────────────────────────────────────────────
    def to_dict(self) -> Dict[str, Any]:
        return {
            "source_id": self.source_id,
            "origin": self.origin,
            "source_type": self.source_type,
            "provenance": self.provenance,
            "content_hash": self.content_hash,
            "metadata": self.metadata,
            "acquisition_timestamp": round(self.acquisition_timestamp, 3),
            "processing_version": self.processing_version,
            "units": [u.to_dict() for u in self.units],
            "processing_history": [t.to_dict() for t in self.processing_history[-200:]],
            "status": self.status,
            "utility": round(self.utility, 4),
            "novelty": round(self.novelty, 4),
            "uncertainty": round(self.uncertainty, 4),
            "revisit_priority": round(self.revisit_priority, 4),
            "last_revisit_at": round(self.last_revisit_at, 3),
            "revisit_count": self.revisit_count,
            "lifecycle": self.lifecycle,
            "lifecycle_updated_at": round(self.lifecycle_updated_at, 3),
            "relevance": round(self.relevance, 4),
            "importance": round(self.importance, 4),
            "confidence": round(self.confidence, 4),
            "parent_source_id": self.parent_source_id,
            "derived_from": self.derived_from,
            "reprocess_count": self.reprocess_count,
            "last_reprocessed_at": round(self.last_reprocessed_at, 3),
            "archived_at": round(self.archived_at, 3),
            "origin_key": self.origin_key,
            "source_version": self.source_version,
            "previous_source_id": self.previous_source_id,
            "next_source_id": self.next_source_id,
            "last_reingest_decision": self.last_reingest_decision,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "SourceRecord":
        return cls(
            source_id=str(data.get("source_id", "")),
            origin=str(data.get("origin", "")),
            source_type=str(data.get("source_type", "document")),
            provenance=dict(data.get("provenance", {})),
            content_hash=str(data.get("content_hash", "")),
            metadata=dict(data.get("metadata", {})),
            acquisition_timestamp=float(data.get("acquisition_timestamp", _now())),
            processing_version=int(data.get("processing_version", 0)),
            units=[SourceUnit.from_dict(u) for u in data.get("units", [])],
            processing_history=[SourceProcessingTrace.from_dict(t)
                                for t in data.get("processing_history", [])],
            status=str(data.get("status", "acquired")),
            utility=float(data.get("utility", 0.3)),
            novelty=float(data.get("novelty", 1.0)),
            uncertainty=float(data.get("uncertainty", 0.0)),
            revisit_priority=float(data.get("revisit_priority", 0.0)),
            last_revisit_at=float(data.get("last_revisit_at", 0.0)),
            revisit_count=int(data.get("revisit_count", 0)),
            lifecycle=str(data.get("lifecycle", LIFECYCLE_RECEIVED))
            if str(data.get("lifecycle", LIFECYCLE_RECEIVED)) in ALL_LIFECYCLES
            else LIFECYCLE_RECEIVED,
            lifecycle_updated_at=float(data.get("lifecycle_updated_at", 0.0)),
            relevance=float(data.get("relevance", 0.0)),
            importance=float(data.get("importance", 0.0)),
            confidence=float(data.get("confidence", 0.0)),
            parent_source_id=str(data.get("parent_source_id", "")),
            derived_from=str(data.get("derived_from", "")),
            reprocess_count=int(data.get("reprocess_count", 0)),
            last_reprocessed_at=float(data.get("last_reprocessed_at", 0.0)),
            archived_at=float(data.get("archived_at", 0.0)),
            origin_key=str(data.get("origin_key", "")),
            source_version=int(data.get("source_version", 1)),
            previous_source_id=str(data.get("previous_source_id", "")),
            next_source_id=str(data.get("next_source_id", "")),
            last_reingest_decision=str(data.get("last_reingest_decision", "")),
        )

    # ── lifecycle derivation (pure function of segment states) ──────────
    def derive_lifecycle(self) -> str:
        """Derive the artifact lifecycle from the segment states. Pure and
        deterministic: archived is the only sticky override; reprocess_required
        resolves into the state implied by the segments once processing runs."""
        if self.lifecycle == LIFECYCLE_ARCHIVED:
            return LIFECYCLE_ARCHIVED
        if not self.units:
            return LIFECYCLE_RECEIVED
        if all(u.state == STATE_UNSEEN for u in self.units):
            return LIFECYCLE_INGESTED
        total = self.total_units
        if self.processing_coverage >= 0.99:
            if self.knowledge_coverage >= 0.95 and self.uncertainty == 0.0:
                return LIFECYCLE_CONSOLIDATED
            if all(u.state == STATE_REJECTED for u in self.units) and total:
                return LIFECYCLE_REJECTED
            if self.uncertainty > 0.0:
                return LIFECYCLE_CONFLICTING
            if self.knowledge_coverage > 0.0:
                return LIFECYCLE_VALIDATED
            return LIFECYCLE_PROCESSED
        if any(u.state == STATE_PENDING for u in self.units):
            return LIFECYCLE_PENDING
        if any(u.state == STATE_CONFLICTING for u in self.units):
            return LIFECYCLE_CONFLICTING
        if self.relevance < 0.15 and self.knowledge_coverage == 0.0 \
                and self.processing_coverage > 0.3:
            return LIFECYCLE_LOW_RELEVANCE
        return LIFECYCLE_PARTIALLY_PROCESSED

    def set_lifecycle(self, new: str, timestamp: float = 0.0) -> str:
        """Transition the artifact lifecycle, recording when it changed."""
        old = self.lifecycle
        if old != new:
            self.lifecycle = new
            self.lifecycle_updated_at = timestamp or _now()
        return old


# ── the Source Continuum ─────────────────────────────────────────────────

@dataclass
class SourceCoverageReport:
    """Aggregate or per-source coverage/health report (I-SOURCE-3)."""
    source_id: str = "*"
    origin: str = ""
    lifecycle: str = LIFECYCLE_RECEIVED
    total_segments: int = 0
    processed_segments: int = 0
    unprocessed_segments: int = 0
    pending_segments: int = 0
    rejected_segments: int = 0
    conflicting_segments: int = 0
    validated_segments: int = 0
    consolidated_segments: int = 0
    obsolete_segments: int = 0
    coverage_ratio: float = 0.0
    knowledge_coverage: float = 0.0
    semantic_coverage: float = 0.0
    knowledge_yield: float = 0.0            # validated segments / 100 processed
    recovery_rate: float = 0.0              # knowledge_coverage / coverage_ratio
    unprocessed_backlog: int = 0            # unseen + extracted segments
    reprocessing_rate: float = 0.0
    timestamp: float = field(default_factory=_now)

    def to_dict(self) -> Dict[str, Any]:
        d = {k: getattr(self, k) for k in self.__dataclass_fields__}
        d["coverage_ratio"] = round(self.coverage_ratio, 4)
        d["knowledge_coverage"] = round(self.knowledge_coverage, 4)
        d["semantic_coverage"] = round(self.semantic_coverage, 4)
        d["knowledge_yield"] = round(self.knowledge_yield, 4)
        d["recovery_rate"] = round(self.recovery_rate, 4)
        d["reprocessing_rate"] = round(self.reprocessing_rate, 4)
        d["timestamp"] = round(self.timestamp, 3)
        return d


@dataclass
class ReprocessingTarget:
    """One unit scheduled for reprocessing by a trigger (I-SOURCE-4)."""
    source_id: str
    unit_index: int
    trigger: str
    reason: str = "reprocess"
    score: float = 0.0
    eig: float = 0.0
    lifecycle: str = LIFECYCLE_REPROCESS_REQUIRED

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source_id": self.source_id,
            "segment_id": "seg_%d" % self.unit_index,
            "unit_index": self.unit_index,
            "trigger": self.trigger,
            "reason": self.reason,
            "score": round(self.score, 4),
            "eig": round(self.eig, 4),
            "lifecycle": self.lifecycle,
        }


class SourceContinuum:
    """Persistent cognitive memory of acquired sources and their revisits.

    The continuum stores the source as a re-elaborable entity (units with
    cognitive state + full text), tracks coverage, plans and executes
    revisits through the canonical KAE pipeline, and records traces.
    """

    def __init__(
        self,
        event_bus: Any = None,
        acquisition: Any = None,
        gap_store: Any = None,
        learning_sink: Optional[Callable[[Dict[str, Any]], None]] = None,
        ledger: Any = None,
        max_sources: int = 200,
        max_units_per_source: int = 5000,
    ) -> None:
        self._sources: Dict[str, SourceRecord] = {}
        self._by_origin: Dict[str, str] = {}   # origin_key -> latest source_id
        self.event_bus = event_bus
        self.acquisition = acquisition
        self.gap_store = gap_store
        self.learning_sink = learning_sink
        self.ledger = ledger
        self.max_sources = max_sources
        self.max_units_per_source = max_units_per_source
        self.total_revisits = 0
        self.total_revisit_units = 0
        self.total_revisit_yield = 0.0

    # ── wiring (additive, used by state_manager) ─────────────────────────
    def attach(self, acquisition: Any = None, gap_store: Any = None,
               learning_sink: Optional[Callable] = None,
               ledger: Any = None) -> None:
        if acquisition is not None:
            self.acquisition = acquisition
        if gap_store is not None:
            self.gap_store = gap_store
        if learning_sink is not None:
            self.learning_sink = learning_sink
        if ledger is not None:
            self.ledger = ledger

    def _publish(self, event_type: str, data: Dict[str, Any]) -> None:
        if self.event_bus is None:
            return
        try:
            self.event_bus.publish(event_type, data, source="source_continuum")
        except Exception:
            log.debug("source_continuum: publish %s failed", event_type, exc_info=True)

    def _publish_evolution(
        self,
        event_type: str,
        *,
        source_id: str = "",
        entity_id: str = "",
        entity_type: str = "",
        previous_state: str = "",
        new_state: str = "",
        confidence: Any = None,
        provenance: Any = None,
        extra: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Publish a canonical source-evolution event (same shape as the
        SSE graph consumers expect) on the shared EventBus. No-op when the
        continuum has no bus; never raises."""
        if self.event_bus is None:
            return
        try:
            from core.source_evolution_events import publish
            publish(
                event_type,
                source_id=source_id,
                entity_id=entity_id,
                entity_type=entity_type,
                previous_state=previous_state,
                new_state=new_state,
                confidence=confidence,
                provenance=provenance,
                extra=extra,
                bus=self.event_bus,
            )
        except Exception:
            log.debug("source_continuum: evolution publish %s failed",
                      event_type, exc_info=True)

    def _emit_consolidation_events(self, rec: SourceRecord, candidate_id: str,
                                   kg: Any, nodes_before: Set[str]) -> None:
        """Emit the canonical downstream events for a candidate that was just
        validated and consolidated into the KG.

        Strictly derived from real runtime state — the KG edge carrying the
        ``validated:<candidate_id>`` rule, the ReasoningMemory entry that
        references the candidate, and the actual nodes created by this
        consolidation. Nothing is fabricated or estimated.
        """
        cand = None
        if self.acquisition is not None and self.acquisition.candidates is not None:
            try:
                cand = self.acquisition.candidates.get(candidate_id)
            except Exception:
                cand = None
        c_conf = getattr(cand, "confidence", None) if cand is not None else None
        c_prov = getattr(cand, "provenance", None) if cand is not None else None

        edge_ids: List[str] = []
        for edge in list(getattr(kg, "edges", []) or []):
            rules = list(getattr(edge, "rules", []) or [])
            if f"validated:{candidate_id}" in rules:
                eid = str(getattr(edge, "id", "") or "")
                if eid:
                    edge_ids.append(eid)
        for eid in edge_ids:
            edge = next((e for e in (getattr(kg, "edges", []) or [])
                         if str(getattr(e, "id", "") or "") == eid), None)
            subj_label = ""
            obj_label = ""
            if edge is not None:
                src_node = (getattr(kg, "nodes", {}) or {}).get(
                    str(getattr(edge, "source_id", "") or ""))
                tgt_node = (getattr(kg, "nodes", {}) or {}).get(
                    str(getattr(edge, "target_id", "") or ""))
                subj_label = getattr(src_node, "label", "") if src_node else ""
                obj_label = getattr(tgt_node, "label", "") if tgt_node else ""
            self._publish_evolution(
                "knowledge.consolidated",
                source_id=rec.source_id, entity_id=eid,
                entity_type="knowledge",
                previous_state="validated", new_state="consolidated",
                confidence=c_conf, provenance=c_prov,
            )
            self._publish_evolution(
                "relation.created",
                source_id=rec.source_id, entity_id=eid,
                entity_type="relation",
                previous_state="", new_state="created",
                confidence=c_conf, provenance=c_prov,
                extra={"edge_id": eid, "candidate_id": candidate_id,
                       "subject": subj_label,
                       "predicate": getattr(edge, "relation_type", "")
                       if edge is not None else "",
                       "object": obj_label},
            )

        inference_id = ""
        rm = getattr(self.acquisition, "_reasoning_memory", None)
        if rm is not None:
            for entry in rm.all():
                content = str(getattr(entry, "content", "") or "")
                if f"(candidate {candidate_id})" in content:
                    inference_id = str(getattr(entry, "id", "") or "")
                    break
        if inference_id:
            self._publish_evolution(
                "inference.created",
                source_id=rec.source_id, entity_id=inference_id,
                entity_type="inference",
                previous_state="", new_state="created",
                confidence=c_conf, provenance=c_prov,
                extra={"candidate_id": candidate_id},
            )

        after = set(getattr(kg, "nodes", {}) or {})
        for nid in sorted(after - nodes_before):
            node = (getattr(kg, "nodes", {}) or {}).get(nid)
            self._publish_evolution(
                "concept.created",
                source_id=rec.source_id, entity_id=nid,
                entity_type="concept",
                previous_state="", new_state="created",
                confidence=getattr(node, "confidence", None),
                provenance=c_prov,
                extra={"label": getattr(node, "label", "")},
            )

    # ── evolution ledger (append-only, I-SOURCE-7) ───────────────────────
    def _record_lifecycle(self, rec: SourceRecord, resulting: str,
                          event_type: str = "SOURCE_LIFECYCLE_CHANGED",
                          reason: str = "lifecycle",
                          previous: str = "") -> Optional[Dict[str, Any]]:
        """Append the lifecycle transition to the shared StateTransitionLedger.

        Reuses the existing append-only ledger (the single source of truth
        for evolution history); the processing_version is embedded in the
        trigger so repeated reprocessing runs never collide with the ledger
        idempotency key. No-op when the ledger is not wired.
        """
        if self.ledger is None:
            return None
        try:
            return self.ledger.record(
                event_type=event_type,
                trigger="%s:v%d" % (reason or "lifecycle", rec.processing_version),
                previous_version=str(previous or rec.lifecycle),
                resulting_version=str(resulting),
                action="source_evolution",
                provenance_refs=[{
                    "source_id": rec.source_id,
                    "origin": rec.origin,
                    "source_type": rec.source_type,
                    "lifecycle": resulting,
                }],
            )
        except Exception:
            log.debug("source_continuum: ledger record failed", exc_info=True)
            return None

    # ── registration ─────────────────────────────────────────────────────
    def _existing_evidence_for(self, kg: Any, subject: str,
                               predicate: str, obj: str) -> str:
        """Best previously consolidated fact on the same subject (evidence A
        for a contradiction). Real KG content, never fabricated."""
        if kg is None:
            return ""
        subject = (subject or "").strip()
        if not subject:
            return ""
        src_node = None
        try:
            if hasattr(kg, "find_node"):
                src_node = kg.find_node(subject)
        except Exception:
            src_node = None
        if src_node is None and hasattr(kg, "nodes"):
            src_node = next(
                (n for n in kg.nodes.values()
                 if (getattr(n, "label", "") or "").lower() == subject.lower()),
                None,
            )
        if src_node is None:
            return ""
        sid = getattr(src_node, "id", "") or ""
        for edge in list(getattr(kg, "edges", []) or []):
            if str(getattr(edge, "source_id", "") or "") != sid:
                continue
            target = (getattr(kg, "nodes", {}) or {}).get(
                str(getattr(edge, "target_id", "") or ""))
            if target is None:
                continue
            return "%s %s %s" % (
                subject, getattr(edge, "relation_type", "related"),
                getattr(target, "label", ""))
        return ""

    def register_source(
        self,
        content: str = "",
        origin: str = "",
        source_type: str = "document",
        units: Optional[List[str]] = None,
        metadata: Optional[Dict[str, Any]] = None,
        provenance: Optional[Dict[str, Any]] = None,
        origin_key: str = "",
        source_version: int = 1,
        previous_source_id: str = "",
        next_source_id: str = "",
        content_hash: Optional[str] = None,
    ) -> SourceRecord:
        """Register a source as a persistent re-elaborable entity.

        The full content is split into units (or ``units`` is used as-is).
        Nothing is extracted here: every unit starts UNSEEN.
        """
        origin = (origin or f"source-{uuid.uuid4().hex[:8]}").strip()
        unit_texts = list(units) if units else chunk_text(content)
        unit_texts = unit_texts[: self.max_units_per_source]
        source_id = "src_" + _sha256(origin + str(time.time()))[:12]
        rec = SourceRecord(
            source_id=source_id,
            origin=origin,
            source_type=source_type,
            provenance=dict(provenance or {}),
            content_hash=content_hash if content_hash is not None else _sha256(content),
            metadata=dict(metadata or {}),
            units=[SourceUnit(index=i, text=t[: _MAX_UNIT_CHARS],
                              content_hash=_sha256(t[: _MAX_UNIT_CHARS]))
                   for i, t in enumerate(unit_texts)],
            utility=0.3,
            novelty=1.0 if unit_texts else 0.0,
            origin_key=origin_key or normalize_origin(origin),
            source_version=source_version,
            previous_source_id=previous_source_id,
            next_source_id=next_source_id,
        )
        self._sources[source_id] = rec
        self._by_origin[rec.origin_key] = source_id
        rec.set_lifecycle(LIFECYCLE_SEGMENTED, _now())
        self._record_lifecycle(rec, LIFECYCLE_SEGMENTED,
                               event_type="SOURCE_SEGMENTED",
                               reason="segmented",
                               previous=LIFECYCLE_RECEIVED)
        self._publish("source.acquired", {
            "source_id": source_id, "origin": origin,
            "source_type": source_type, "total_units": rec.total_units,
            "lifecycle": rec.lifecycle,
        })
        return rec

    # ── coverage helpers ─────────────────────────────────────────────────
    def get_source(self, source_id: str) -> Optional[SourceRecord]:
        return self._sources.get(source_id)

    def list_sources(self) -> List[Dict[str, Any]]:
        out = []
        for rec in self._sources.values():
            d = rec.to_dict()
            d["processing_coverage"] = round(rec.processing_coverage, 4)
            d["semantic_coverage"] = round(rec.semantic_coverage, 4)
            d["knowledge_coverage"] = round(rec.knowledge_coverage, 4)
            d["processed_units"] = rec.processed_units
            d["unresolved_units"] = rec.unresolved_units
            d["total_units"] = rec.total_units
            out.append(d)
        return sorted(out, key=lambda s: s["processing_coverage"])

    def _kg_edges_for(self, source_str: str) -> int:
        kg = getattr(self.acquisition, "_kg", None) if self.acquisition else None
        if kg is None:
            return 0
        s = (source_str or "").lower()
        count = 0
        for edge in list(getattr(kg, "edges", []) or []):
            esrc = str(getattr(edge, "source", "") or "").lower()
            esources = getattr(edge, "sources", None) or []
            if esrc == s or any(str(x.get("source", "")) == s
                                for x in esources if isinstance(x, dict)):
                count += 1
        return count

    # ── versioning per origin (single-origin version chain) ──────────────
    def _index_records(self) -> None:
        """Rebuild the origin index (latest record wins per origin key).
        Legacy records without an explicit key get one derived from origin."""
        self._by_origin.clear()
        for sid, rec in self._sources.items():
            if not rec.origin_key:
                rec.origin_key = normalize_origin(rec.origin)
            self._by_origin[rec.origin_key] = sid

    def _find_latest_for_origin(self, origin_key: str) -> Optional[SourceRecord]:
        sid = self._by_origin.get(origin_key)
        return self.get_source(sid) if sid else None

    def _origin_edge_list(self, source_str: str) -> list:
        kg = getattr(self.acquisition, "_kg", None) if self.acquisition else None
        if kg is None:
            return []
        s = (source_str or "").lower()
        edges = []
        for edge in list(getattr(kg, "edges", []) or []):
            esrc = str(getattr(edge, "source", "") or "").lower()
            esources = getattr(edge, "sources", None) or []
            if esrc == s or any(str(x.get("source", "")) == s
                                for x in esources if isinstance(x, dict)):
                edges.append(edge)
        return edges

    def _origin_facts(self, source_str: str) -> Set[Tuple[str, str, str]]:
        """SPO facts currently attributable to an origin (real KG content)."""
        kg = getattr(self.acquisition, "_kg", None) if self.acquisition else None
        if kg is None:
            return set()
        facts: Set[Tuple[str, str, str]] = set()
        nodes = getattr(kg, "nodes", {}) or {}
        for edge in self._origin_edge_list(source_str):
            src = nodes.get(str(getattr(edge, "source_id", "") or ""))
            tgt = nodes.get(str(getattr(edge, "target_id", "") or ""))
            facts.add((
                getattr(src, "label", "") if src else "",
                str(getattr(edge, "relation_type", "") or ""),
                getattr(tgt, "label", "") if tgt else "",
            ))
        return facts

    def reingest_source(
        self,
        content: str,
        origin: str,
        source_type: str = "document",
        provenance: Optional[Dict[str, Any]] = None,
        initial_process: bool = True,
        max_units: Optional[int] = None,
        reason: str = "reingest",
        units: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Versioned re-ingestion of the SAME origin (web re-fetch, file
        re-upload): the full source web cycle.

        decision (derived from real runtime state, never fabricated):
          * ``source_new``    — first time the origin is seen
          * ``no-op``        — same content hash → no re-extraction
                             (a budgeted revisit still drains unresolved units)
          * ``update``       — new version yielded newly validated knowledge
          * ``reinforce``    — new version only confirmed existing knowledge
          * ``conflicting``  — new version contradicts consolidated knowledge
                             (kept open, nothing overwritten)
          * ``obsolete``     — new version dropped every prior fact and yields
                             none: v(n-1) record is marked obsolete (KG intact)
        """
        origin = (origin or f"source-{uuid.uuid4().hex[:8]}").strip()
        okey = normalize_origin(origin)
        new_hash = _sha256(content)
        prev = self._find_latest_for_origin(okey)

        if prev is None:
            rec = self.register_source(
                content=content, origin=origin, source_type=source_type,
                provenance=dict(provenance or {}),
                origin_key=okey, source_version=1,
                units=units,
            )
            rec.last_reingest_decision = "source_new"
            summary: Dict[str, Any] = {
                "registered": True,
                "source_id": rec.source_id,
                "origin": rec.origin,
                "origin_key": okey,
                "source_type": rec.source_type,
                "source_version": 1,
                "total_units": rec.total_units,
                "lifecycle": rec.lifecycle,
                "changed": True,
                "decision": "source_new",
            }
            if initial_process:
                processed = self.process_source(rec.source_id, max_units=max_units,
                                                reason="initial_acquisition")
                summary["initial_process"] = processed
            self._publish("source.reingest.completed", {
                "source_id": rec.source_id, "origin_key": okey,
                "decision": "source_new", "changed": True,
                "source_version": 1,
            })
            return summary

        if prev.content_hash == new_hash:
            # unchanged: identical content, no re-extraction. A budgeted
            # revisit still drains any never-processed/unresolved material.
            summary = {
                "registered": True,
                "source_id": prev.source_id,
                "origin": prev.origin,
                "origin_key": okey,
                "source_type": prev.source_type,
                "source_version": prev.source_version,
                "total_units": prev.total_units,
                "lifecycle": prev.lifecycle,
                "changed": False,
                "decision": "no-op",
            }
            rev = {"scheduled": False, "reason": "no_revisit_targets"}
            if initial_process:
                rev = self.revisit_source(
                    source_id=prev.source_id, max_units=max_units,
                    reason="reingest:unchanged")
            summary["revisit"] = rev
            prev.last_reingest_decision = "no-op"
            self._publish("source.reingest.completed", {
                "source_id": prev.source_id, "origin_key": okey,
                "decision": "no-op", "changed": False,
                "source_version": prev.source_version,
            })
            return summary

        # CHANGED → version n+1 of the same origin.
        source_str = source_label(prev.source_type, prev.origin)
        old_facts = self._origin_facts(source_str)
        rec = self.register_source(
            content=content, origin=origin, source_type=source_type,
            provenance=dict(provenance or {}),
            origin_key=okey,
            source_version=prev.source_version + 1,
            previous_source_id=prev.source_id,
            content_hash=new_hash,
            units=units,
        )
        prev.next_source_id = rec.source_id
        self._record_lifecycle(rec, LIFECYCLE_SEGMENTED,
                               event_type="SOURCE_VERSIONED",
                               reason="reingest:changed",
                               previous=LIFECYCLE_RECEIVED)
        self._publish_evolution(
            "source.versioned",
            source_id=rec.source_id, entity_id=rec.source_id,
            entity_type="source",
            previous_state=prev.lifecycle, new_state=LIFECYCLE_SEGMENTED,
            extra={"previous_source_id": prev.source_id,
                   "source_version": rec.source_version,
                   "machine": "reingest"},
        )

        processed: Dict[str, Any] = {}
        if initial_process:
            full_budget = max_units if max_units is not None else rec.total_units
            processed = self.process_source(
                rec.source_id, max_units=full_budget,
                reason="reingest:changed")
        new_facts = self._origin_facts(source_str)
        added = new_facts - old_facts
        removed = old_facts - new_facts
        confirmed = old_facts & new_facts

        conflicting_u = int(processed.get("conflicting", 0) or 0)
        validated_u = int(processed.get("validated", 0) or 0)
        knowledge_delta = int(processed.get("knowledge_delta", 0) or 0)
        reinforced_u = sum(1 for tr in rec.processing_history
                           if tr.reason_for_revisit == "reingest:changed"
                           and (tr.reinforced_relations > 0
                                or tr.new_state == STATE_CONSOLIDATED))
        if conflicting_u > 0:
            decision = "conflicting"
        elif validated_u > 0 or knowledge_delta > 0 or added:
            decision = "update"
        elif reinforced_u > 0 or confirmed:
            decision = "reinforce"
        elif old_facts and not new_facts and not added:
            decision = "obsolete"
        else:
            decision = "no-op"
        rec.last_reingest_decision = decision

        if decision == "obsolete" and prev.lifecycle != LIFECYCLE_OBSOLETE:
            self.mark_obsolete(prev.source_id)

        comparison = {
            "prior_facts": len(old_facts),
            "new_facts": len(new_facts),
            "added": sorted(added, key=lambda s: list(s)),
            "removed": sorted(removed, key=lambda s: list(s)),
            "confirmed": sorted(confirmed, key=lambda s: list(s)),
        }
        rec.metadata.setdefault("reingest", []).append({
            "previous_source_id": prev.source_id,
            "source_version": rec.source_version,
            "decision": decision,
            "comparison": comparison,
            "processed": processed,
            "timestamp": _now(),
        })
        self._publish("source.reingest.completed", {
            "source_id": rec.source_id, "origin_key": okey,
            "decision": decision, "changed": True,
            "source_version": rec.source_version,
            "previous_source_id": prev.source_id,
            "comparison": comparison,
        })
        return {
            "registered": True,
            "source_id": rec.source_id,
            "origin": rec.origin,
            "origin_key": okey,
            "source_type": rec.source_type,
            "source_version": rec.source_version,
            "previous_source_id": prev.source_id,
            "total_units": rec.total_units,
            "lifecycle": rec.lifecycle,
            "changed": True,
            "decision": decision,
            "comparison": comparison,
            "initial_process": processed,
        }

    # ── canonical extraction of ONE unit (through the KAE) ───────────────
    def _extract_unit(self, rec: SourceRecord, unit: SourceUnit,
                      reason: str) -> SourceProcessingTrace:
        kg = getattr(self.acquisition, "_kg", None) if self.acquisition else None
        source_str = source_label(rec.source_type, rec.origin)
        concepts_before = len(getattr(kg, "nodes", {}) or {}) if kg else 0
        knowledge_before = self._kg_edges_for(source_str)

        trace = SourceProcessingTrace(
            source_id=rec.source_id,
            region=unit.index,
            previous_state=unit.state,
            new_state=unit.state,
            reason_for_revisit=reason,
            concepts_before=concepts_before,
            concepts_after=concepts_before,
            knowledge_before=knowledge_before,
            knowledge_after=knowledge_before,
            confidence_before=0.0,
            confidence_after=0.0,
        )
        if not unit.text or not unit.text.strip():
            trace.new_state = STATE_EXTRACTED
            return trace

        try:
            from core.knowledge_extraction import extract_knowledge, submit_extracted_knowledge
        except Exception:
            trace.new_state = STATE_EXTRACTED
            return trace

        source_str = source_label(rec.source_type, rec.origin)
        # The validation gate needs the text the fact was extracted FROM, not
        # the label of the region it came from. With "<origin> [unit:N]" as
        # context the document-independence criterion counts zero occurrences
        # of every label and scores a real noun below the 0.55 floor: a fact
        # that is verbatim in the corpus was dropped at submission time
        # ("Il Sole è una stella." -> Sole is_a stella refused, 0.537).
        # This is the sentence the producer already attributes the relation
        # to; no threshold, score or predicate changes.
        unit_context = unit.text
        result = extract_knowledge(unit.text, source=source_str)
        unit.concepts_hits = len(getattr(result, "concepts", []) or []) + \
            len(getattr(result, "entities", []) or [])
        n_relations = len(getattr(result, "relations", []) or [])

        validated = 0
        pending = 0
        rejected = 0
        conflicting = 0
        reinforced = 0
        contradictions: List[str] = []

        if self.acquisition is not None and hasattr(self.acquisition, "submit_candidate"):
            summary = submit_extracted_knowledge(
                self.acquisition,
                result,
                source=source_str,
                context=unit_context,
                confidence_bonus=0.2,  # canonical file-pipeline value (file_knowledge_pipeline.py)
                source_id=rec.source_id,  # propagate continuum source_id into candidate provenance
            )
            candidate_ids = summary.get("candidate_ids", []) if summary else []
            nodes_before: Set[str] = set(getattr(kg, "nodes", {}) or {})
            for cid in summary.get("duplicate_ids", []) or []:
                # Reinforced candidate (independent source confirmation): the
                # candidate already exists in the store and its KG edge is real.
                # We still surface the canonical chain so the live graph shows
                # the reinforced consolidation for THIS source, never fabricated.
                cand = None
                if self.acquisition.candidates is not None:
                    try:
                        cand = self.acquisition.candidates.get(cid)
                    except Exception:
                        cand = None
                c_conf = getattr(cand, "confidence", None) if cand is not None else None
                c_prov = getattr(cand, "provenance", None) if cand is not None else None
                c_state = str(getattr(cand, "state", "") or "validated")
                spo = {
                    "subject": getattr(cand, "subject", "") if cand is not None else "",
                    "predicate": getattr(cand, "predicate", "") if cand is not None else "",
                    "object": getattr(cand, "object", "") if cand is not None else "",
                }
                self._publish_evolution(
                    "candidate.reinforced",
                    source_id=rec.source_id, entity_id=cid,
                    entity_type="candidate",
                    previous_state=c_state, new_state="reinforced",
                    confidence=c_conf, provenance=c_prov,
                    extra={"source": source_str, "region": unit.index,
                           "duplicate": True, **spo},
                )
                self._emit_consolidation_events(rec, cid, kg, nodes_before)
            for cid in candidate_ids:
                # canonical event: a real candidate entered the pipeline
                cand = None
                if self.acquisition.candidates is not None:
                    try:
                        cand = self.acquisition.candidates.get(cid)
                    except Exception:
                        cand = None
                c_conf = getattr(cand, "confidence", None) if cand is not None else None
                c_prov = getattr(cand, "provenance", None) if cand is not None else None
                spo = {
                    "subject": getattr(cand, "subject", "") if cand is not None else "",
                    "predicate": getattr(cand, "predicate", "") if cand is not None else "",
                    "object": getattr(cand, "object", "") if cand is not None else "",
                }
                self._publish_evolution(
                    "candidate.created",
                    source_id=rec.source_id, entity_id=cid,
                    entity_type="candidate",
                    previous_state="", new_state="pending",
                    confidence=c_conf, provenance=c_prov,
                    extra={"source": source_str, "region": unit.index, **spo},
                )
                try:
                    state = self.acquisition.validate_candidate(cid)
                except Exception:
                    log.debug("source_continuum: validate %s failed", cid, exc_info=True)
                    state = "pending"
                if state == "validated":
                    validated += 1
                    self._emit_consolidation_events(rec, cid, kg, nodes_before)
                    nodes_before = set(getattr(kg, "nodes", {}) or {})
                elif state == "pending":
                    pending += 1
                elif state == "conflicting":
                    conflicting += 1
                    if cand is not None and getattr(cand, "state_reason", ""):
                        contradictions.append(str(cand.state_reason)[:120])
                    # ── contradiction.detected (canonical, no overwrite) ──
                    # Evidence A is the previously consolidated fact, evidence B
                    # is the new incompatible candidate. The conflict becomes a
                    # first-class cognitive state; nothing is overwritten.
                    subject = getattr(cand, "subject", "") or ""
                    evidence_b = "%s %s %s" % (
                        subject, getattr(cand, "predicate", ""),
                        getattr(cand, "object", ""))
                    evidence_a = self._existing_evidence_for(
                        kg, subject, getattr(cand, "predicate", ""),
                        getattr(cand, "object", ""))
                    self._publish(
                        "contradiction.detected",
                        {
                            "event_id": str(uuid.uuid4())[:12],
                            "timestamp": time.time(),
                            "concept_label": subject,
                            "evidence_a": evidence_a,
                            "evidence_b": evidence_b,
                            "confidence": c_conf,
                            "provenance_a": c_prov,
                            "provenance_b": c_prov,
                            "resolution_status": "open",
                            "source_id": rec.source_id,
                        },
                    )
                elif state == "rejected":
                    rejected += 1
                self._publish_evolution(
                    f"candidate.{state}",
                    source_id=rec.source_id, entity_id=cid,
                    entity_type="candidate",
                    previous_state="pending", new_state=state,
                    confidence=c_conf, provenance=c_prov,
                    extra={"source": source_str, "region": unit.index},
                )
            reinforced = summary.get("candidates_duplicated", 0)

        # unit outcome — REJECTED is never deleted, only recorded
        if validated > 0:
            new_state = STATE_VALIDATED
        elif conflicting > 0:
            new_state = STATE_CONFLICTING
        elif reinforced > 0 and validated == 0:
            new_state = STATE_CONSOLIDATED
        elif rejected > 0 and validated == 0 and pending == 0:
            new_state = STATE_REJECTED
        elif pending > 0:
            new_state = STATE_PENDING
        elif unit.state == STATE_VALIDATED:
            new_state = STATE_CONSOLIDATED
        else:
            new_state = STATE_EXTRACTED

        trace.previous_state = unit.state
        trace.new_state = new_state
        trace.new_relations = n_relations
        trace.reinforced_relations = reinforced
        trace.contradictions_detected = contradictions
        trace.knowledge_after = self._kg_edges_for(source_str)
        trace.concepts_after = len(getattr(kg, "nodes", {}) or {}) if kg else concepts_before

        unit.state = new_state
        cids = candidate_ids if 'candidate_ids' in locals() else []
        unit.candidates = list(dict.fromkeys(unit.candidates + cids))
        unit.revisit_count += 1
        unit.first_processed_at = unit.first_processed_at or _now()
        unit.last_processed_at = _now()
        if not unit.content_hash:
            unit.content_hash = _sha256(unit.text)
        unit.relevance = round(min(1.0, 0.25 + 0.75 * unit.concepts_hits / max(1, n_relations + 1)), 4)
        unit.knowledge_extracted = max(0, trace.knowledge_after - trace.knowledge_before)
        unit.provenance.append({
            "source": source_str,
            "region": unit.index,
            "reason": reason,
            "relations": n_relations,
            "candidates": len(cids) if 'cids' in locals() else len(candidate_ids) if 'candidate_ids' in locals() else 0,
            "validated": validated,
            "timestamp": _now(),
        })

        knowledge_gain = max(0, trace.knowledge_after - trace.knowledge_before)
        coverage_gain = (1.0 / rec.total_units) if rec.total_units else 0.0
        confidence_after = min(1.0, (validated / max(1, validated + rejected + conflicting)) * 0.6 + 0.4)
        trace.confidence_after = confidence_after
        unit.confidence = round(confidence_after, 4)
        trace.learning_delta = round(
            (0.6 * knowledge_gain + 0.3 * coverage_gain + 0.1 * min(1.0, n_relations / 5.0))
            if (validated > 0 or reinforced > 0) else 0.0,
            4,
        )
        return trace

    # ── processing / revisit ─────────────────────────────────────────────
    def _apply_trace(self, rec: SourceRecord, trace: SourceProcessingTrace,
                     reason: str) -> Dict[str, Any]:
        rec.processing_history.append(trace)
        rec.processing_version += 1
        is_revisit = reason != "initial_acquisition"
        if is_revisit:
            rec.revisit_count += 1
            rec.last_revisit_at = _now()
            self.total_revisits += 1
            self.total_revisit_units += 1
            self.total_revisit_yield += trace.learning_delta

        # source-level signals (adaptive)
        rec.novelty = sum(1 for u in rec.units if u.state == STATE_UNSEEN) / max(1, rec.total_units)
        rec.uncertainty = sum(1 for u in rec.units
                              if u.state in (STATE_PENDING, STATE_CONFLICTING,
                                             STATE_REJECTED, STATE_REVISIT_REQUIRED)) / max(1, rec.total_units)
        rec.utility = min(1.0, 0.3 + 0.7 * rec.knowledge_coverage)
        rec.revisit_priority = self._source_priority(rec)
        rec.status = "fully_processed" if rec.processing_coverage >= 0.99 and rec.uncertainty == 0.0 \
            else "partially_processed"

        # artifact-level lifecycle (source evolution, additive) — derived
        # from segment states and recorded through the shared ledger.
        derived = rec.derive_lifecycle()
        if derived != rec.lifecycle:
            self._record_lifecycle(
                rec, derived,
                event_type="SOURCE_LIFECYCLE_CHANGED",
                reason=reason,
                previous=rec.lifecycle,
            )
            rec.set_lifecycle(derived, _now())

        data = {
            "source_id": rec.source_id,
            "region": trace.region,
            "previous_state": trace.previous_state,
            "new_state": trace.new_state,
            "reason": reason,
            "processing_coverage": round(rec.processing_coverage, 4),
            "semantic_coverage": round(rec.semantic_coverage, 4),
            "knowledge_coverage": round(rec.knowledge_coverage, 4),
            "learning_delta": round(trace.learning_delta, 4),
            "lifecycle": rec.lifecycle,
        }
        self._publish("source.coverage.changed", data)
        if trace.new_state in (STATE_VALIDATED, STATE_CONFLICTING) or trace.reinforced_relations > 0:
            self._publish("source.knowledge.changed", data)
        if trace.contradictions_detected:
            self._publish("knowledge.re_evaluated", data)
        return data

    def process_source(self, source_id: str, max_units: Optional[int] = None,
                       reason: str = "initial_acquisition") -> Dict[str, Any]:
        """Initial bounded acquisition pass over the first unseen units."""
        rec = self.get_source(source_id)
        if rec is None:
            return {"source_id": source_id, "processed": 0, "error": "missing_source"}
        budget = int(max_units) if max_units else max(1, rec.total_units // 10)
        target = [u for u in rec.units if u.state == STATE_UNSEEN][:budget]
        return self._run_units(rec, target, reason=reason)

    def _run_units(self, rec: SourceRecord, target: List[SourceUnit],
                   reason: str) -> Dict[str, Any]:
        results = []
        kg = getattr(self.acquisition, "_kg", None) if self.acquisition else None
        nodes_before = len(getattr(kg, "nodes", {}) or {}) if kg else 0
        source_str = source_label(rec.source_type, rec.origin)
        edges_before = self._kg_edges_for(source_str)
        for unit in target:
            results.append(self._extract_unit(rec, unit, reason))
        knowledge_before = max(edges_before, 0)
        # apply traces
        deltas = []
        for tr in results:
            d = self._apply_trace(rec, tr, reason)
            deltas.append(d)
            self._publish("source.processed", d)
        knowledge_after = self._kg_edges_for(source_str)
        nodes_after = len(getattr(kg, "nodes", {}) or {}) if kg else nodes_before

        delta = knowledge_after - knowledge_before
        learning_delta = sum(t.learning_delta for t in results)
        payload = {
            "source_id": rec.source_id,
            "reason": reason,
            "units_processed": len(target),
            "validated": sum(1 for t in results if t.new_state == STATE_VALIDATED),
            "conflicting": sum(1 for t in results if t.new_state == STATE_CONFLICTING),
            "rejected": sum(1 for t in results if t.new_state == STATE_REJECTED),
            "pending": sum(1 for t in results if t.new_state == STATE_PENDING),
            "extracted": sum(1 for t in results if t.new_state == STATE_EXTRACTED),
            "nodes_delta": nodes_after - nodes_before,
            "knowledge_delta": delta,
            "learning_delta": round(learning_delta, 4),
            "processing_coverage": round(rec.processing_coverage, 4),
            "knowledge_coverage": round(rec.knowledge_coverage, 4),
        }
        if learning_delta > 0 and self.learning_sink is not None:
            try:
                self.learning_sink({
                    "source_id": rec.source_id,
                    "reason": reason,
                    "learning_delta": round(learning_delta, 4),
                    "knowledge_delta": delta,
                    "units_processed": len(target),
                    "error": round(1.0 - rec.processing_coverage, 3),
                    "doubt": round(rec.uncertainty, 3),
                })
            except Exception:
                log.debug("source_continuum: learning sink failed", exc_info=True)
        return payload

    def read_next_unseen(self, max_units: int = 5) -> Dict[str, Any]:
        """Read the next unread units, one document at a time.

        A document registered twice under two names is read once: its second
        copy would count as an independent confirmation of the first.
        """
        seen: Set[str] = set()
        chosen: Optional[SourceRecord] = None
        remaining = 0
        for rec in list(self._sources.values()):
            twin = bool(rec.content_hash) and rec.content_hash in seen
            seen.add(rec.content_hash)
            if twin or rec.lifecycle in (LIFECYCLE_ARCHIVED, LIFECYCLE_OBSOLETE):
                continue
            unread = sum(1 for u in rec.units if u.state == STATE_UNSEEN)
            remaining += unread
            if unread and chosen is None:
                chosen = rec
        if chosen is None:
            return {"units_processed": 0, "remaining": 0}
        out = self.process_source(chosen.source_id, max_units=max_units,
                                  reason="background_reading")
        return {**out, "remaining": remaining - out.get("units_processed", 0)}

    # ── revisit planner ──────────────────────────────────────────────────
    def _source_priority(self, rec: SourceRecord) -> float:
        return round(
            0.45 * (1.0 - rec.processing_coverage)
            + 0.20 * rec.uncertainty
            + 0.20 * rec.novelty
            + 0.15 * rec.utility,
            4,
        )

    def plan_revisit(self, budget_units: Optional[int] = None,
                     context_concepts: Optional[List[str]] = None,
                     max_sources: int = 3) -> List[Dict[str, Any]]:
        """Adaptive, budget-aware, provenance-aware revisit plan.

        Returns an ordered list of {source_id, unit_index, score, reason}
        limited to ``budget_units`` total units. Sources with high coverage
        AND low novelty are deprioritized (never re-read indiscriminately).
        """
        context_tokens = []
        for c in context_concepts or []:
            context_tokens.extend(re.findall(r"[a-zà-ü0-9]+", (c or "").lower()))
        context_tokens = [t for t in context_tokens if len(t) > 2]
        ctx_set = set(context_tokens)
        budget = int(budget_units) if budget_units is not None else 8

        targets: List[Dict[str, Any]] = []
        for rec in self._sources.values():
            # I-SRC-4: near-total coverage with no remaining novelty → skip
            if rec.processing_coverage >= 0.95 and rec.novelty < 0.05:
                continue
            pool = [u for u in rec.units if u.state in UNRESOLVED_STATES
                    or u.state in (STATE_EXTRACTED,)]
            for unit in pool:
                gap = 0.0
                if self.gap_store is not None and hasattr(self.gap_store, "match_document"):
                    try:
                        gap = 1.0 if self.gap_store.match_document(unit.text) else 0.0
                    except Exception:
                        gap = 0.0
                if ctx_set and unit.state == STATE_UNSEEN:
                    u_tokens = set(re.findall(r"[a-zà-ü0-9]+", unit.text.lower()))
                    ctx_rel = len(u_tokens & ctx_set) / max(1, len(ctx_set))
                else:
                    ctx_rel = 0.0
                novelty = 1.0 if unit.state == STATE_UNSEEN else (
                    0.5 if unit.state in (STATE_EXTRACTED, STATE_REJECTED) else
                    0.2 if unit.state == STATE_PENDING else 0.05)
                doubt = 0.6 if unit.state in (STATE_PENDING, STATE_CONFLICTING) else (
                    0.4 if unit.state == STATE_REJECTED else 0.1)
                score = (
                    0.45 * (1.0 - rec.processing_coverage)
                    + 0.15 * doubt
                    + 0.15 * novelty
                    + 0.05 * rec.utility
                    + 0.10 * gap
                    + 0.10 * ctx_rel
                )
                targets.append({
                    "source_id": rec.source_id,
                    "unit_index": unit.index,
                    "score": round(score, 4),
                    "reason": "revisit",
                    "state": unit.state,
                    "gap_relevance": gap,
                    "context_relevance": ctx_rel,
                })
        targets.sort(key=lambda t: (-t["score"], t["source_id"], t["unit_index"]))
        return targets[:budget]

    def revisit_source(self, source_id: Optional[str] = None,
                       max_units: Optional[int] = None,
                       context_concepts: Optional[List[str]] = None,
                       reason: str = "revisit") -> Dict[str, Any]:
        """Run a budgeted revisit: the planner selects the regions."""
        plan = self.plan_revisit(
            budget_units=max_units,
            context_concepts=context_concepts,
            max_sources=3,
        )
        if source_id is not None:
            plan = [t for t in plan if t["source_id"] == source_id]
        if not plan:
            return {"scheduled": False, "reason": "no_revisit_targets"}
        self._publish("source.revisit.scheduled", {
            "targets": len(plan), "context_concepts": context_concepts or [],
        })
        by_source: Dict[str, List[SourceUnit]] = {}
        order: List[str] = []
        for t in plan:
            rec = self.get_source(t["source_id"])
            if rec is None:
                continue
            unit = rec.units[t["unit_index"]] if t["unit_index"] < len(rec.units) else None
            if unit is None:
                continue
            by_source.setdefault(rec.source_id, []).append(unit)
            if rec.source_id not in order:
                order.append(rec.source_id)
        payloads = []
        for sid in order:
            rec = self.get_source(sid)
            if rec is None:
                continue
            payloads.append(self._run_units(rec, by_source[sid], reason=reason))
        self._publish("source.revisit.completed", {
            "sources": len(payloads),
            "units": sum(p.get("units_processed", 0) for p in payloads),
            "knowledge_delta": sum(p.get("knowledge_delta", 0) for p in payloads),
            "learning_delta": round(sum(p.get("learning_delta", 0.0) for p in payloads), 4),
        })
        return {"scheduled": True, "sources": payloads}

    # ── self-training extension (SOURCE_REVISIT) ────────────────────────
    def self_train_activity(self, context_concepts: Optional[List[str]] = None) -> Dict[str, Any]:
        """Propose a SOURCE_REVISIT self-training activity when a source
        deserves re-elaboration (I-SRC-12)."""
        plan = self.plan_revisit(budget_units=1, context_concepts=context_concepts)
        if not plan:
            return {
                "activity": "SOURCE_REVISIT",
                "scheduled": False,
                "reason": "no_revisit_targets",
            }
        t = plan[0]
        rec = self.get_source(t["source_id"])
        snippet = rec.units[t["unit_index"]].text[:120] if rec else ""
        return {
            "activity": "SOURCE_REVISIT",
            "scheduled": True,
            "source_id": t["source_id"],
            "region": t["unit_index"],
            "topic": snippet,
            "question": (f"Rielabora la regione [{t['unit_index']}] della fonte "
                         f"{t['source_id']} ({rec.origin if rec else '?'}) e valuta se "
                         f"produce nuova conoscenza."),
            "score": t["score"],
            "reason": t["reason"],
            "context_concepts": context_concepts or [],
        }

    def run_self_train(self, max_units: Optional[int] = None,
                       context_concepts: Optional[List[str]] = None) -> List[Dict[str, Any]]:
        """Execute the SOURCE_REVISIT self-training activity (planner →
        revisit → learning). Returns activity traces."""
        activity = self.self_train_activity(context_concepts)
        if not activity.get("scheduled"):
            return [activity]
        result = self.revisit_source(
            source_id=activity["source_id"],
            max_units=max_units or 4,
            context_concepts=context_concepts,
            reason="self_training_revisit",
        )
        return [{
            "activity": "SOURCE_REVISIT",
            "source_id": activity["source_id"],
            "region": activity["region"],
            "question": activity["question"],
            "topic": activity["topic"],
            "result": result,
        }]

    # ── Expected Information Gain (I-SOURCE-5) ───────────────────────────
    @staticmethod
    def _normalize_weights(weights: Optional[Dict[str, float]]) -> Dict[str, float]:
        merged = dict(EIG_WEIGHTS)
        if weights:
            for k, v in weights.items():
                if k in merged:
                    merged[k] = max(0.0, float(v))
        total = sum(merged.values()) or 1.0
        return {k: v / total for k, v in merged.items()}

    def _unit_eig_components(self, rec: SourceRecord, unit: SourceUnit,
                             demand: float,
                             gap_match: Optional[Any] = None) -> Dict[str, float]:
        if unit.state == STATE_UNSEEN:
            novelty = 1.0
            doubt = 0.1
        elif unit.state in (STATE_EXTRACTED, STATE_REJECTED):
            novelty = 0.5
            doubt = 0.4
        elif unit.state == STATE_PENDING:
            novelty = 0.2
            doubt = 0.6
        elif unit.state == STATE_CONFLICTING:
            novelty = 0.2
            doubt = 0.6
        elif unit.state == STATE_REVISIT_REQUIRED:
            novelty = 0.3
            doubt = 0.5
        else:
            novelty = 0.05
            doubt = 0.1
        gap = 0.0
        if self.gap_store is not None and hasattr(self.gap_store, "match_document"):
            try:
                matcher = gap_match if gap_match is not None else self.gap_store.match_document
                gap = 1.0 if matcher(unit.text) else 0.0
            except Exception:
                gap = 0.0
        return {
            "relevance": max(unit.relevance, rec.utility),
            "novelty": novelty,
            "uncertainty": max(doubt, rec.uncertainty),
            "knowledge_gap": gap,
            "demand": max(0.0, min(1.0, float(demand))),
        }

    def _corpus_gap_match(self) -> Optional[Callable[[str], bool]]:
        """Gap lookup answered for every unit at once, or None if unsupported."""
        if not hasattr(self.gap_store, "texts_matching_gaps"):
            return None
        matching = self.gap_store.texts_matching_gaps(
            u.text for rec in self._sources.values() for u in rec.units)
        return lambda text: (text or "") in matching

    def expected_information_gain(
        self,
        source_id: Optional[str] = None,
        unit_index: Optional[int] = None,
        weights: Optional[Dict[str, float]] = None,
        demand: float = 0.0,
        gap_match: Optional[Any] = None,
        eig_cache: Optional[Dict[Tuple[str, int], Dict[str, float]]] = None,
    ) -> Dict[str, Any]:
        """Expected Information Gain with configurable, normalized weights.

        Defaults (documented, I-SOURCE-5): relevance .25, novelty .20,
        uncertainty .20, knowledge_gap .20, demand .15. Custom weights are
        normalized so the sum is 1.0; the scoring never blocks processing —
        it only orders the reprocessing plan.

        ``gap_match`` and ``eig_cache`` are the per-evaluation seams used by
        ``evaluate_triggers``: a shared matcher memoises gap lookups per text,
        and the cache reuses components already computed for the same unit in
        this evaluation. Defaults (None) reproduce the original behaviour
        exactly, including one gap lookup per unit per call.
        """
        w = self._normalize_weights(weights)
        if gap_match is None and source_id is None:
            gap_match = self._corpus_gap_match()
        results: List[Dict[str, Any]] = []
        for rec in self._sources.values():
            if source_id is not None and rec.source_id != source_id:
                continue
            targets = ([rec.units[unit_index]] if unit_index is not None
                       else rec.units)
            for unit in targets:
                cached = None
                if eig_cache is not None:
                    cached = eig_cache.get((rec.source_id, unit.index))
                if cached is None:
                    cached = self._unit_eig_components(rec, unit, demand, gap_match)
                    if eig_cache is not None:
                        eig_cache[(rec.source_id, unit.index)] = cached
                comps = cached
                eig = round(sum(w[k] * v for k, v in comps.items()), 4)
                results.append({
                    "source_id": rec.source_id,
                    "segment_id": unit.segment_id,
                    "unit_index": unit.index,
                    "state": unit.state,
                    "eig": eig,
                    "components": {k: round(v, 4) for k, v in comps.items()},
                    "weights": {k: round(v, 4) for k, v in w.items()},
                })
        results.sort(key=lambda r: (-r["eig"], r["source_id"], r["unit_index"]))
        return {"weights": {k: round(v, 4) for k, v in w.items()},
                "targets": results}

    # ── coverage reports (I-SOURCE-3) ────────────────────────────────────
    def coverage_report(self, source_id: Optional[str] = None) -> SourceCoverageReport:
        """Per-source or aggregate SourceCoverageReport. No fake data:
        every figure is derived from the persisted segment states."""
        if source_id is not None:
            rec = self.get_source(source_id)
            if rec is None:
                return SourceCoverageReport(source_id=source_id)
            return self._report_for(rec)
        if not self._sources:
            return SourceCoverageReport()
        recs = list(self._sources.values())
        agg = SourceCoverageReport(source_id="*")
        for rec in recs:
            r = self._report_for(rec)
            for f in ("total_segments", "processed_segments", "unprocessed_segments",
                      "pending_segments", "rejected_segments", "conflicting_segments",
                      "validated_segments", "consolidated_segments", "obsolete_segments"):
                setattr(agg, f, getattr(agg, f) + getattr(r, f))
        agg.coverage_ratio = sum(self._report_for(r).coverage_ratio
                                 for r in recs) / max(1, len(recs))
        agg.knowledge_coverage = sum(self._report_for(r).knowledge_coverage
                                     for r in recs) / max(1, len(recs))
        agg.semantic_coverage = sum(self._report_for(r).semantic_coverage
                                    for r in recs) / max(1, len(recs))
        agg.recovery_rate = (agg.knowledge_coverage / agg.coverage_ratio
                             if agg.coverage_ratio > 0 else 0.0)
        agg.knowledge_yield = (agg.validated_segments + agg.consolidated_segments) \
            / max(1, agg.processed_segments) * 100.0
        agg.unprocessed_backlog = sum(r.unprocessed_backlog for r in
                                      map(self._report_for, recs))
        agg.reprocessing_rate = sum(r.reprocessing_rate for r in
                                    map(self._report_for, recs)) / max(1, len(recs))
        agg.lifecycle = LIFECYCLE_CONSOLIDATED if agg.coverage_ratio >= 0.99 else \
            LIFECYCLE_PARTIALLY_PROCESSED if agg.total_segments else LIFECYCLE_RECEIVED
        agg.timestamp = _now()
        return agg

    @staticmethod
    def _report_for(rec: SourceRecord) -> SourceCoverageReport:
        total = rec.total_units
        rep = SourceCoverageReport(
            source_id=rec.source_id,
            origin=rec.origin,
            lifecycle=rec.lifecycle,
            total_segments=total,
            processed_segments=rec.processed_units,
            unprocessed_segments=rec.total_units - rec.processed_units,
            coverage_ratio=rec.processing_coverage,
            knowledge_coverage=rec.knowledge_coverage,
            semantic_coverage=rec.semantic_coverage,
            timestamp=rec.lifecycle_updated_at or _now(),
        )
        rep.recovery_rate = (rep.knowledge_coverage / rep.coverage_ratio
                             if rep.coverage_ratio > 0 else 0.0)
        rep.knowledge_yield = (rep.validated_segments + rep.consolidated_segments) \
            / max(1, rep.processed_segments) * 100.0
        for u in rec.units:
            if u.state == STATE_PENDING:
                rep.pending_segments += 1
            elif u.state == STATE_REJECTED:
                rep.rejected_segments += 1
            elif u.state == STATE_CONFLICTING:
                rep.conflicting_segments += 1
            elif u.state == STATE_VALIDATED:
                rep.validated_segments += 1
            elif u.state == STATE_CONSOLIDATED:
                rep.consolidated_segments += 1
            elif u.state == STATE_OBSOLETE:
                rep.obsolete_segments += 1
        rep.unprocessed_backlog = sum(1 for u in rec.units
                                      if u.state in (STATE_UNSEEN, STATE_EXTRACTED))
        rep.reprocessing_rate = rec.reprocess_count / max(1, rec.processing_version)
        return rep

    # ── reprocessing engine (triggers → plan → canonical execution) ─────
    def _publish_reprocessing_requested(self, rec: SourceRecord, trigger: str,
                                        reason: str, scope: str = "source") -> None:
        """Canonical ``reprocessing.requested`` event (real decision, real
        source): emitted when a trigger selects the source for re-elaboration.
        Carries event_id/timestamp/source_id/reason/trigger/scope + current
        cognitive state of the source so the timeline is fully derived."""
        unresolved = rec.unresolved_units
        self._publish_evolution(
            "reprocessing.requested",
            source_id=rec.source_id, entity_id=rec.source_id,
            entity_type="source",
            previous_state=rec.lifecycle, new_state=LIFECYCLE_REPROCESS_REQUIRED,
            confidence=rec.confidence,
            extra={"reason": reason, "trigger": trigger, "scope": scope,
                   "unresolved_units": unresolved,
                   "total_units": rec.total_units,
                   "coverage": round(rec.processing_coverage, 4)},
        )

    def _mark_reprocess_required(self, rec: SourceRecord, trigger: str,
                                 reason: str) -> None:
        if rec.lifecycle in (LIFECYCLE_ARCHIVED, LIFECYCLE_REPROCESSING):
            return
        if rec.lifecycle != LIFECYCLE_REPROCESS_REQUIRED:
            self._record_lifecycle(rec, LIFECYCLE_REPROCESS_REQUIRED,
                                   event_type="SOURCE_REPROCESS_REQUIRED",
                                   reason="trigger:%s" % trigger,
                                   previous=rec.lifecycle)
            rec.set_lifecycle(LIFECYCLE_REPROCESS_REQUIRED, _now())
        self._publish("source.reprocess.required", {
            "source_id": rec.source_id, "trigger": trigger, "reason": reason,
        })

    def evaluate_triggers(self, demand_topics: Optional[List[str]] = None,
                          context_concepts: Optional[List[str]] = None,
                          scheduled_interval: Optional[float] = None,
                          budget_units: Optional[int] = None,
                          weights: Optional[Dict[str, float]] = None,
                          demand: float = 0.0) -> Dict[str, Any]:
        """Evaluate demand/curiosity/error/concept/scheduled triggers and
        produce a unified reprocessing plan (I-SOURCE-4).

        No knowledge is re-extracted here: the plan only SELECTS segments;
        execution happens through reprocess() → canonical KAE pipeline.
        """
        w = self._normalize_weights(weights)
        fired: List[Dict[str, Any]] = []
        sources_seen: Dict[str, str] = {}

        # Per-evaluation caches. They are local to this call on purpose: the
        # gap store and the continuum are live objects, so a cache that
        # outlived the evaluation could answer with a stale gap set. Measured
        # before: 9,815 EIG unit scores and 9,843 gap matches for 4,911 units
        # (the same work paid in the curiosity scan, the fired loop and the
        # plan loop) — 12.5 s of a 14.8 s weak /ask request.
        eig_cache: Dict[Tuple[str, int], Dict[str, float]] = {}
        gap_memo: Dict[str, bool] = {}
        corpus_match = self._corpus_gap_match()

        def _gap_match(text: str) -> bool:
            if corpus_match is not None:
                return corpus_match(text)
            key = text or ""
            if key not in gap_memo:
                gap_memo[key] = bool(self.gap_store.match_document(key))
            return gap_memo[key]

        def _eig(source_id: Optional[str] = None, unit_index: Optional[int] = None):
            return self.expected_information_gain(
                source_id=source_id, unit_index=unit_index, weights=w,
                demand=demand,
                gap_match=_gap_match if self.gap_store is not None else None,
                eig_cache=eig_cache,
            )

        # demand trigger
        if demand > 0.0 or demand_topics:
            for rec in self._sources.values():
                if rec.lifecycle in (LIFECYCLE_ARCHIVED,):
                    continue
                if rec.lifecycle == LIFECYCLE_REPROCESS_REQUIRED:
                    continue
                if demand_topics:
                    haystack = (rec.origin + " " +
                                " ".join(u.text for u in rec.units)).lower()
                    if not any(tok.lower() in haystack
                               for tok in demand_topics):
                        continue
                sources_seen[rec.source_id] = TRIGGER_DEMAND

        # curiosity trigger: any gap-matched segment, low coverage
        if self.gap_store is not None:
            for rec in self._sources.values():
                if rec.lifecycle in (LIFECYCLE_ARCHIVED, LIFECYCLE_CONSOLIDATED):
                    continue
                for u in rec.units:
                    if u.state in (STATE_UNSEEN, STATE_EXTRACTED, STATE_REJECTED):
                        try:
                            if _gap_match(u.text):
                                sources_seen.setdefault(
                                    rec.source_id, TRIGGER_CURIOSITY)
                                break
                        except Exception as exc:
                            log.debug("source_continuum: curiosity match failed: %s",
                                      exc)

        # error trigger: conflicting / re-evaluated segments unresolved
        for rec in self._sources.values():
            if rec.lifecycle in (LIFECYCLE_ARCHIVED,):
                continue
            if any(u.state == STATE_CONFLICTING for u in rec.units):
                sources_seen.setdefault(rec.source_id, TRIGGER_ERROR)

        # concept trigger
        if context_concepts:
            for rec in self._sources.values():
                if rec.lifecycle in (LIFECYCLE_ARCHIVED, LIFECYCLE_CONSOLIDATED):
                    continue
                for u in rec.units:
                    if u.state in (STATE_UNSEEN, STATE_EXTRACTED, STATE_REJECTED,
                                   STATE_PENDING, STATE_CONFLICTING):
                        ul = u.text.lower()
                        if any(c.lower() in ul for c in context_concepts):
                            sources_seen.setdefault(rec.source_id, TRIGGER_CONCEPT)
                            break

        # scheduled trigger: elapsed since last reprocess ≥ interval
        if scheduled_interval is not None and scheduled_interval > 0:
            now = _now()
            for rec in self._sources.values():
                if rec.lifecycle in (LIFECYCLE_ARCHIVED,):
                    continue
                if rec.total_units == 0:
                    continue
                last = rec.last_reprocessed_at or rec.acquisition_timestamp
                if now - last >= scheduled_interval and rec.processing_coverage > 0.3:
                    sources_seen.setdefault(rec.source_id, TRIGGER_SCHEDULED)

        for sid, trigger in sources_seen.items():
            rec = self.get_source(sid)
            if rec is None:
                continue
            self._publish_reprocessing_requested(rec, trigger, "evaluate_triggers")
            self._mark_reprocess_required(rec, trigger, "evaluate_triggers")
            eig = 0.0
            eig_targets = _eig(source_id=sid)["targets"]
            if eig_targets:
                eig = eig_targets[0]["eig"]
            fired.append(ReprocessingTarget(
                source_id=sid,
                unit_index=-1,
                trigger=trigger,
                reason="trigger:%s" % trigger,
                score=rec.revisit_priority,
                eig=eig,
                lifecycle=rec.lifecycle,
            ))

        # build the execution plan from the fired sources
        plan: List[Dict[str, Any]] = []
        budget = int(budget_units) if budget_units else 8
        for rec in self._sources.values():
            if rec.lifecycle != LIFECYCLE_REPROCESS_REQUIRED:
                continue
            eig_map = {
                t["unit_index"]: t["eig"]
                for t in _eig(source_id=rec.source_id)["targets"]
            }
            pool = [u for u in rec.units if u.state in UNRESOLVED_STATES
                    or u.state in (STATE_EXTRACTED,)]
            pool.sort(key=lambda u: -eig_map.get(u.index, 0.0))
            for u in pool[:budget]:
                plan.append({
                    "source_id": rec.source_id,
                    "segment_id": u.segment_id,
                    "unit_index": u.index,
                    "trigger": sources_seen.get(rec.source_id, TRIGGER_SCHEDULED),
                    "eig": eig_map.get(u.index, 0.0),
                    "lifecycle": rec.lifecycle,
                })
        plan.sort(key=lambda t: -t["eig"])
        return {
            "triggers_fired": [f.to_dict() for f in fired],
            "plan": plan[:budget],
            "budget": budget,
        }

    def reprocess(self, source_id: str, unit_index: Optional[int] = None,
                  max_units: Optional[int] = None,
                  reason: str = "trigger:reprocess",
                  trigger: str = TRIGGER_MANUAL) -> Dict[str, Any]:
        """Execute a reprocessing pass over selected segments.

        The segment(s) flow through the canonical KAE pipeline exactly like
        any revisit — no KAE duplication, no direct KG writes, and rejected
        material is never deleted. Marked REPROCESS_REQUIRED sources are
        returned to the processing flow automatically.
        """
        rec = self.get_source(source_id)
        if rec is None:
            return {"source_id": source_id, "reprocessed": 0,
                    "error": "missing_source"}
        if rec.lifecycle == LIFECYCLE_ARCHIVED:
            return {"source_id": source_id, "reprocessed": 0,
                    "error": "archived"}
        if rec.lifecycle == LIFECYCLE_REPROCESSING:
            return {"source_id": source_id, "reprocessed": 0,
                    "error": "already_reprocessing"}

        if rec.lifecycle != LIFECYCLE_REPROCESSING:
            self._record_lifecycle(rec, LIFECYCLE_REPROCESSING,
                                   event_type="SOURCE_REPROCESSING",
                                   reason=reason, previous=rec.lifecycle)
            rec.set_lifecycle(LIFECYCLE_REPROCESSING, _now())
        self._publish_evolution(
            "reprocessing.started",
            source_id=source_id, entity_id=source_id,
            entity_type="source",
            previous_state=str(rec.lifecycle), new_state="reprocessing",
            confidence=rec.confidence,
            extra={"reason": reason, "trigger": trigger},
        )
        try:
            if unit_index is not None:
                target = [rec.units[unit_index]] \
                    if unit_index < len(rec.units) else []
            else:
                target = [u for u in rec.units
                          if u.state in UNRESOLVED_STATES
                          or u.state in (STATE_EXTRACTED,)]
                target = target[:int(max_units) if max_units else 8]
            if not target:
                return {"source_id": source_id, "reprocessed": 0,
                        "reason": "no_segments_to_reprocess"}
            result = self._run_units(rec, target, reason=reason)
            rec.reprocess_count += 1
            rec.last_reprocessed_at = _now()
            derived = rec.derive_lifecycle()
            if derived != rec.lifecycle:
                self._record_lifecycle(rec, derived,
                                       event_type="SOURCE_LIFECYCLE_CHANGED",
                                       reason=reason, previous=rec.lifecycle)
                rec.set_lifecycle(derived, _now())
            self._publish("source.reprocessed", {
                "source_id": source_id, "trigger": trigger, **result,
            })
            knowledge_gain = int(result.get("knowledge_delta", 0) or 0)
            self._publish_evolution(
                "reprocessing.completed",
                source_id=source_id, entity_id=source_id,
                entity_type="source",
                previous_state="reprocessing", new_state=str(rec.lifecycle),
                confidence=rec.confidence,
                extra={"reason": reason, "trigger": trigger,
                       "knowledge_delta": knowledge_gain},
            )
            if knowledge_gain > 0:
                self._publish_evolution(
                    "knowledge.evolved",
                    source_id=source_id, entity_id=source_id,
                    entity_type="source",
                    previous_state=str(rec.lifecycle),
                    new_state=str(rec.lifecycle),
                    confidence=rec.confidence,
                    extra={"trigger": trigger, "knowledge_delta": knowledge_gain},
                )
            return {"source_id": source_id, "trigger": trigger, "reprocessed": 1,
                    "result": result, "lifecycle": rec.lifecycle}
        finally:
            pass

    def archive_source(self, source_id: str) -> Dict[str, Any]:
        rec = self.get_source(source_id)
        if rec is None:
            return {"source_id": source_id, "error": "missing_source"}
        if rec.lifecycle != LIFECYCLE_ARCHIVED:
            self._record_lifecycle(rec, LIFECYCLE_ARCHIVED,
                                   event_type="SOURCE_ARCHIVED",
                                   reason="archived", previous=rec.lifecycle)
            rec.set_lifecycle(LIFECYCLE_ARCHIVED, _now())
            rec.archived_at = _now()
        return {"source_id": source_id, "lifecycle": rec.lifecycle}

    def restore_source(self, source_id: str) -> Dict[str, Any]:
        rec = self.get_source(source_id)
        if rec is None:
            return {"source_id": source_id, "error": "missing_source"}
        if rec.lifecycle == LIFECYCLE_ARCHIVED:
            self._record_lifecycle(rec, LIFECYCLE_PARTIALLY_PROCESSED,
                                   event_type="SOURCE_RESTORED",
                                   reason="restored", previous=rec.lifecycle)
            rec.set_lifecycle(LIFECYCLE_PARTIALLY_PROCESSED, _now())
            rec.archived_at = 0.0
        return {"source_id": source_id, "lifecycle": rec.lifecycle}

    def mark_obsolete(self, source_id: str) -> Dict[str, Any]:
        rec = self.get_source(source_id)
        if rec is None:
            return {"source_id": source_id, "error": "missing_source"}
        if rec.lifecycle != LIFECYCLE_OBSOLETE:
            self._record_lifecycle(rec, LIFECYCLE_OBSOLETE,
                                   event_type="KNOWLEDGE_OBSOLETED",
                                   reason="obsoleted", previous=rec.lifecycle)
            rec.set_lifecycle(LIFECYCLE_OBSOLETE, _now())
        return {"source_id": source_id, "lifecycle": rec.lifecycle}

    # ── CEI contribution (documented, non-destructive) ───────────────────
    def cei_contribution(self) -> Dict[str, float]:
        """Source-evolution quality factors offered as OPTIONAL inputs for
        the Knowledge (K) component of the Cognitive Evolution Index.

        compute_cei() semantics in cognitive_validation_framework.py are
        untouched: this method only reports how well source material was
        turned into consolidated knowledge (acquisition quality) and how
        much of it was recovered from the source (recovery rate). Integrators
        MAY combine them with verified_knowledge/total — documented, not
        enforced, to preserve retrocompatibility.
        """
        report = self.coverage_report()
        _recs = list(self._sources.values())
        yield_ratio = report.knowledge_yield / 100.0
        recovery = report.recovery_rate
        efficiency = self.total_revisit_yield / max(1, self.total_revisit_units) \
            if self.total_revisit_units else 0.0
        return {
            "knowledge_acquisition_quality": round(min(1.0, yield_ratio), 4),
            "knowledge_recovery": round(recovery, 4),
            "learning_efficiency": round(min(1.0, efficiency), 4),
        }

    # ── self-training chain: gap → discovery → reprocess → experience ───
    def run_source_discovery(self, max_units: Optional[int] = None,
                             demand: float = 0.0) -> Dict[str, Any]:
        """Select a source whose unresolved segments best match open gaps."""
        best = None
        best_score = -1.0
        for rec in self._sources.values():
            if rec.lifecycle in (LIFECYCLE_ARCHIVED, LIFECYCLE_CONSOLIDATED):
                continue
            eig = self.expected_information_gain(
                source_id=rec.source_id, demand=demand)["targets"]
            if not eig:
                continue
            top = eig[0]["eig"]
            gap_boost = 0.2 if any(t["components"]["knowledge_gap"] > 0
                                   for t in eig[:5]) else 0.0
            score = top + gap_boost
            if score > best_score:
                best_score = score
                best = (rec, eig)
        if best is None:
            return {"scheduled": False, "reason": "no_discoverable_source"}
        rec, eig = best
        return {
            "scheduled": True,
            "source_id": rec.source_id,
            "origin": rec.origin,
            "lifecycle": rec.lifecycle,
            "best_eig": eig[0]["eig"],
            "top_segments": [t["segment_id"] for t in eig[:5]],
        }

    def run_knowledge_evolution_chain(self, max_units: Optional[int] = None,
                                      context_concepts: Optional[List[str]] = None,
                                      demand: float = 0.0) -> Dict[str, Any]:
        """The full source→knowledge evolution chain:
        memory→knowledge gap→source discovery→segment selection→
        reprocessing→validation→consolidation→experience (learning sink).
        """
        discovery = self.run_source_discovery(max_units=max_units, demand=demand)
        if not discovery.get("scheduled"):
            return {"scheduled": False, "reason": discovery.get("reason", "")}
        result = self.reprocess(
            source_id=discovery["source_id"],
            max_units=max_units or 4,
            reason="knowledge_evolution_chain",
            trigger=TRIGGER_CURIOSITY,
        )
        return {
            "scheduled": True,
            "discovery": discovery,
            "reprocessing": result,
            "cei_contribution": self.cei_contribution(),
        }

    # ── metrics ──────────────────────────────────────────────────────────
    def metrics(self) -> Dict[str, Any]:
        sources = list(self._sources.values())
        n = len(sources)
        processing = [s.processing_coverage for s in sources]
        semantic = [s.semantic_coverage for s in sources]
        knowledge = [s.knowledge_coverage for s in sources]
        unresolved_mass = sum(s.unresolved_units for s in sources)
        total_units = sum(s.total_units for s in sources)
        util = []
        for s in sources:
            p = s.processing_coverage
            util.append(s.knowledge_coverage / p if p > 0 else 0.0)
        revisit_traces = [t for s in sources for t in s.processing_history
                          if t.reason_for_revisit != "initial_acquisition"]
        refined = [t for t in revisit_traces
                   if t.reinforced_relations > 0
                   or t.new_state in (STATE_VALIDATED, STATE_CONFLICTING)
                   or t.contradictions_detected]
        revisit_cost = self.total_revisit_units or 1
        report = self.coverage_report()
        backlog = report.unprocessed_backlog
        lifecycle_dist: Dict[str, int] = {}
        for s in sources:
            lifecycle_dist[s.lifecycle] = lifecycle_dist.get(s.lifecycle, 0) + 1
        return {
            "sources_count": n,
            "units_total": total_units,
            "source_coverage": round(sum(processing) / n, 4) if n else 0.0,
            "semantic_coverage": round(sum(semantic) / n, 4) if n else 0.0,
            "knowledge_coverage": round(sum(knowledge) / n, 4) if n else 0.0,
            "revisit_rate": round(self.total_revisits / n, 4) if n else 0.0,
            "revisit_yield": round(self.total_revisit_yield / revisit_cost, 4),
            "knowledge_refinement_rate": round(len(refined) / max(1, len(revisit_traces)), 4),
            "source_utilization": round(sum(util) / n, 4) if n else 0.0,
            "unresolved_source_mass": unresolved_mass,
            "total_revisits": self.total_revisits,
            "traces_count": sum(len(s.processing_history) for s in sources),
            # ── source evolution metrics (I-SOURCE-3 / observatory) ─────
            "knowledge_yield": round(report.knowledge_yield, 4),
            "recovery_rate": round(report.recovery_rate, 4),
            "reprocessing_rate": round(report.reprocessing_rate, 4),
            "unprocessed_backlog": backlog,
            "reprocess_count": sum(s.reprocess_count for s in sources),
            "coverage_ratio": round(report.coverage_ratio, 4),
            "lifecycle_distribution": lifecycle_dist,
        }

    # ── longitudinal source learning (LSL) ───────────────────────────────
    def _graph_counts_for_source(self, source_id: str) -> Dict[str, int]:
        """Per-source concept/relation/inference/candidate counts computed
        from the canonical cognitive graph (same data the frontend renders).
        Never fabricated: nodes carry real ``sourceId`` provenance."""
        from core.cognitive_graph_builder import build_cognitive_graph
        try:
            graph = build_cognitive_graph(
                continuum=self,
                acquisition=self.acquisition,
                reasoning_memory=getattr(self.acquisition, "_reasoning_memory", None),
                source_filter=source_id,
            )
        except Exception:
            log.debug("source_continuum: graph counts failed", exc_info=True)
            return {"concepts": 0, "relations": 0, "inferences": 0,
                    "candidates": 0, "chunks": 0}
        counts = {"concepts": 0, "relations": 0, "inferences": 0,
                  "candidates": 0, "chunks": 0}
        type_key = {"CONCEPT": "concepts", "RELATION": "relations",
                    "INFERENCE": "inferences", "CANDIDATE": "candidates",
                    "CHUNK": "chunks"}
        for node in graph.get("nodes", []) or []:
            sid = str(node.get("sourceId", "") or "")
            if sid != source_id:
                continue
            key = type_key.get(str(node.get("type", "")))
            if key in counts:
                counts[key] += 1
        return counts

    def source_state_snapshot(self, source_id: str) -> Dict[str, Any]:
        """Real SOURCE_STATE snapshot (Cycle-0/1/2): every figure derived
        from the persisted SourceRecord, the candidate store and the KG."""
        rec = self.get_source(source_id)
        if rec is None:
            return {"source_id": source_id, "found": False}
        unit_states: Dict[str, int] = {}
        for u in rec.units:
            unit_states[u.state] = unit_states.get(u.state, 0) + 1
        graph = self._graph_counts_for_source(source_id)
        coverage = self.coverage_report(source_id=source_id).to_dict()
        cand = getattr(self.acquisition, "candidates", None)
        cand_total = cand.count() if cand is not None and hasattr(cand, "count") else 0
        return {
            "source_id": rec.source_id,
            "found": True,
            "origin": rec.origin,
            "source_type": rec.source_type,
            "content_hash": rec.content_hash,
            "source_size": len(rec.units),
            "chunks": rec.total_units,
            "timestamp": _now(),
            "lifecycle": rec.lifecycle,
            "acquisition_timestamp": round(rec.acquisition_timestamp, 3),
            "units": unit_states,
            "extracted": unit_states.get(STATE_EXTRACTED, 0),
            "candidate": unit_states.get(STATE_PENDING, 0),
            "validated": unit_states.get(STATE_VALIDATED, 0),
            "rejected": unit_states.get(STATE_REJECTED, 0),
            "pending": unit_states.get(STATE_PENDING, 0),
            "conflicting": unit_states.get(STATE_CONFLICTING, 0),
            "consolidated": unit_states.get(STATE_CONSOLIDATED, 0),
            "unprocessed": (unit_states.get(STATE_UNSEEN, 0)
                            + unit_states.get(STATE_EXTRACTED, 0)),
            "candidates_total": cand_total,
            "concepts": graph["concepts"],
            "relations": graph["relations"],
            "inferences": graph["inferences"],
            "processing_coverage": round(rec.processing_coverage, 4),
            "knowledge_coverage": round(rec.knowledge_coverage, 4),
            "semantic_coverage": round(rec.semantic_coverage, 4),
            "recovery_rate": round(coverage.get("recovery_rate", 0.0), 4),
            "knowledge_yield": round(coverage.get("knowledge_yield", 0.0), 4),
            "reprocessing_count": rec.reprocess_count,
            "processing_version": rec.processing_version,
            "revisit_count": rec.revisit_count,
            "utilization": round(rec.utility, 4),
            "confidence": round(rec.confidence, 4),
            "unresolved_units": rec.unresolved_units,
        }

    def longitudinal_metrics(self, source_id: str,
                             baseline: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Growth metrics: ΔKG(t+1) − KG(t). ``baseline`` is an optional
        earlier snapshot (SOURCE_STATE_0) — all deltas are real."""
        snap = self.source_state_snapshot(source_id)
        if not snap.get("found"):
            return {"source_id": source_id, "found": False}
        knowledge = snap["concepts"] + snap["relations"] + snap["inferences"]
        base = baseline or snap
        k0 = int(base.get("concepts", 0) or 0) + int(base.get("relations", 0) or 0) \
            + int(base.get("inferences", 0) or 0)
        metrics = {
            "source_id": source_id,
            "found": True,
            "knowledge": knowledge,
            "concepts": snap["concepts"],
            "relations": snap["relations"],
            "inferences": snap["inferences"],
            "consolidated": snap["consolidated"],
            "unprocessed": snap["unprocessed"],
            "coverage": round(snap["processing_coverage"], 4),
            "utilization": round(snap["utilization"], 4),
            "reprocessing_count": snap["reprocessing_count"],
            "KnowledgeGrowth": knowledge - k0,
            "ConceptGrowth": snap["concepts"] - int(base.get("concepts", 0) or 0),
            "RelationGrowth": snap["relations"] - int(base.get("relations", 0) or 0),
            "InferenceGrowth": snap["inferences"] - int(base.get("inferences", 0) or 0),
            "ConsolidationGrowth": (snap["consolidated"]
                                    - int(base.get("consolidated", 0) or 0)),
            "CoverageGrowth": round(snap["processing_coverage"]
                                    - float(base.get("processing_coverage", 0.0)), 4),
            "UnprocessedDelta": (int(base.get("unprocessed", 0) or 0)
                                 - snap["unprocessed"]),
            "SourceUtilization": round(snap["utilization"], 4),
            "SourceCoverage": round(snap["processing_coverage"], 4),
        }
        return metrics

    def timeline(self, source_id: str) -> Dict[str, Any]:
        """Real longitudinal timeline derived from persisted traces and the
        evolution ledger — no invented stages."""
        rec = self.get_source(source_id)
        if rec is None:
            return {"source_id": source_id, "found": False}
        events: List[Dict[str, Any]] = []
        events.append({
            "stage": "T0", "label": "SOURCE ACQUIRED",
            "event": "source.acquired",
            "timestamp": round(rec.acquisition_timestamp, 3),
            "lifecycle": LIFECYCLE_SEGMENTED,
        })
        initial = [t for t in rec.processing_history
                   if t.reason_for_revisit == "initial_acquisition"]
        if initial:
            events.append({
                "stage": "T1", "label": "INITIAL PROCESSING",
                "event": "processing.completed",
                "timestamp": round(initial[-1].timestamp, 3),
                "units": len(initial),
                "validated": sum(1 for t in initial if t.new_state == STATE_VALIDATED),
            })
        if rec.units:
            if any(u.state == STATE_CONSOLIDATED for u in rec.units):
                events.append({
                    "stage": "T2", "label": "PARTIAL CONSOLIDATION",
                    "event": "knowledge.consolidated",
                    "timestamp": round(rec.lifecycle_updated_at, 3),
                    "consolidated": sum(1 for u in rec.units
                                        if u.state == STATE_CONSOLIDATED),
                })
            if rec.unresolved_units > 0:
                events.append({
                    "stage": "T3", "label": "KNOWLEDGE GAP DETECTED",
                    "event": "knowledge.gap",
                    "timestamp": round(rec.last_reprocessed_at or
                                       rec.lifecycle_updated_at, 3),
                    "unresolved_units": rec.unresolved_units,
                })
        revisits = [t for t in rec.processing_history
                    if t.reason_for_revisit != "initial_acquisition"]
        requested = [t for t in revisits if t.timestamp <= (rec.last_reprocessed_at or 0)]
        if requested:
            first_r = requested[0]
            events.append({
                "stage": "T4", "label": "QUESTION / TRIGGER",
                "event": "reprocessing.requested",
                "timestamp": round(first_r.timestamp, 3),
                "reason": first_r.reason_for_revisit,
            })
        repro_done = [t for t in revisits]
        if repro_done:
            last = repro_done[-1]
            events.append({
                "stage": "T5", "label": "REPROCESSING REQUESTED",
                "event": "reprocessing.started",
                "timestamp": round(last.timestamp, 3),
                "units": len(repro_done),
            })
            events.append({
                "stage": "T6", "label": "REPROCESSING",
                "event": "reprocessing.completed",
                "timestamp": round(last.timestamp, 3),
                "new_concepts": last.concepts_after - last.concepts_before,
                "new_knowledge": last.knowledge_after - last.knowledge_before,
            })
            c0 = initial[-1].concepts_after if initial else 0
            r0 = initial[-1].knowledge_after if initial else 0
            events.append({
                "stage": "T7", "label": "NEW CONCEPTS",
                "event": "concept.created",
                "timestamp": round(last.timestamp, 3),
                "delta": last.concepts_after - c0,
            })
            events.append({
                "stage": "T8", "label": "NEW RELATIONS",
                "event": "relation.created",
                "timestamp": round(last.timestamp, 3),
                "delta": last.knowledge_after - r0,
            })
            events.append({
                "stage": "T9", "label": "NEW INFERENCES",
                "event": "inference.created",
                "timestamp": round(last.timestamp, 3),
                "inferences": sum(1 for t in repro_done if t.new_state == STATE_VALIDATED),
            })
            if rec.units and any(u.state == STATE_CONSOLIDATED for u in rec.units):
                events.append({
                    "stage": "T10", "label": "CONSOLIDATION",
                    "event": "knowledge.consolidated",
                    "timestamp": round(rec.lifecycle_updated_at, 3),
                    "consolidated": sum(1 for u in rec.units
                                        if u.state == STATE_CONSOLIDATED),
                })
        if rec.reprocess_count >= 2:
            events.append({
                "stage": "T11", "label": "REFLECTION",
                "event": "reflection.completed",
                "timestamp": round(rec.last_reprocessed_at, 3),
                "reprocessing_count": rec.reprocess_count,
            })
            events.append({
                "stage": "T12", "label": "SECOND REPROCESSING",
                "event": "reprocessing.completed",
                "timestamp": round(rec.last_reprocessed_at, 3),
                "reprocessing_count": rec.reprocess_count,
            })
        return {"source_id": source_id, "found": True, "events": events,
                "timestamp": _now()}

    def reprocess_for_question(self, question: str,
                               max_units: int = 4) -> Dict[str, Any]:
        """Question → knowledge availability → gap → source selection →
        targeted reprocessing (Cycle-1). No file reload: the source stays
        resident and only the pertinent unresolved segments are re-run
        through the canonical KAE pipeline."""
        topics = [t.strip().lower() for t in re.split(r"[\s\?\.,;:!]+", question or "")
                  if len(t.strip()) >= 4][:6]
        if not topics:
            topics = [str(question or "").strip()[:60].lower()]
        plan = self.evaluate_triggers(
            demand_topics=topics,
            demand=float(max(0.6, min(1.0, 1.0 - 0.1))),
            budget_units=max_units,
        )
        target = (plan.get("plan") or [{}])[0]
        source_id = target.get("source_id", "")
        if not source_id:
            return {"question": question, "topics": topics,
                    "triggers_fired": plan.get("triggers_fired", []),
                    "reprocessed": 0, "reason": "no_matching_source"}
        out = self.reprocess(
            source_id=source_id,
            unit_index=target.get("unit_index"),
            max_units=max_units,
            reason="question_driven",
            trigger=target.get("trigger", TRIGGER_DEMAND),
        )
        return {
            "question": question,
            "topics": topics,
            "triggers_fired": plan.get("triggers_fired", []),
            "source_id": source_id,
            "segment_id": target.get("segment_id"),
            "eig": round(float(target.get("eig", 0.0)), 4),
            "reprocessed": out.get("reprocessed", 0),
            "result": out.get("result", out),
        }

    def reflect(self, source_id: str, max_units: int = 4) -> Dict[str, Any]:
        """Reflection cycle (Cycle-2): inspect residual gaps, report real
        findings, and — if a genuine gap exists — request + run a second
        reprocessing pass over the still-unassimilated content."""
        rec = self.get_source(source_id)
        if rec is None:
            return {"source_id": source_id, "found": False}
        unseen = sum(1 for u in rec.units if u.state == STATE_UNSEEN)
        rejected = sum(1 for u in rec.units if u.state == STATE_REJECTED)
        conflicting = sum(1 for u in rec.units if u.state == STATE_CONFLICTING)
        pending = sum(1 for u in rec.units if u.state == STATE_PENDING)
        unresolved = rec.unresolved_units
        low_conf = [u.index for u in rec.units
                    if 0.0 < u.confidence < 0.4]
        findings = {
            "knowledge_gap": unresolved > 0,
            "unseen_units": unseen,
            "rejected_units": rejected,
            "conflicting_units": conflicting,
            "pending_units": pending,
            "low_confidence_segments": low_conf,
            "coverage": round(rec.processing_coverage, 4),
            "consolidated": sum(1 for u in rec.units if u.state == STATE_CONSOLIDATED),
        }
        self._publish_evolution(
            "reflection.completed",
            source_id=rec.source_id, entity_id=rec.source_id,
            entity_type="source",
            previous_state=rec.lifecycle, new_state=rec.lifecycle,
            confidence=rec.confidence,
            extra={"findings": findings},
        )
        result: Dict[str, Any] = {"reflection": findings, "reprocessed": 0}
        if unresolved > 0 or conflicting > 0 or rejected > 0:
            self._publish_reprocessing_requested(
                rec, "reflection", "reflect", scope="residual_gap")
            # target the highest-EIG residual segments (knowledge-bearing
            # unresolved content first — never raw index order)
            eig_targets = self.expected_information_gain(
                source_id=source_id, demand=0.0).get("targets", [])
            pool = [
                t for t in eig_targets
                if int(t.get("unit_index", -1)) < len(rec.units)
                and rec.units[int(t.get("unit_index", -1))].state in UNRESOLVED_STATES
            ][:max_units]
            reprocessed = 0
            for t in pool:
                out = self.reprocess(
                    source_id=source_id,
                    unit_index=int(t.get("unit_index", -1)),
                    max_units=1,
                    reason="reflection",
                    trigger="reflection",
                )
                reprocessed += 1 if out.get("reprocessed", 0) else 0
            result = {"reflection": findings,
                      "reprocessed": reprocessed,
                      "targeted": len(pool),
                      "trigger": "reflection"}
        return result

    def get_state(self) -> Dict[str, Any]:
        m = self.metrics()
        return {
            "sources": self.list_sources(),
            "metrics": m,
            "total_revisits": self.total_revisits,
        }

    def get_traces(self, source_id: Optional[str] = None,
                   limit: int = 100) -> List[Dict[str, Any]]:
        traces = []
        for rec in self._sources.values():
            if source_id is not None and rec.source_id != source_id:
                continue
            traces.extend(t.to_dict() for t in rec.processing_history)
        traces.sort(key=lambda t: t["timestamp"], reverse=True)
        return traces[:limit]

    # ── persistence ──────────────────────────────────────────────────────
    def to_dict(self) -> Dict[str, Any]:
        return {
            "sources": {sid: rec.to_dict() for sid, rec in self._sources.items()},
            "total_revisits": self.total_revisits,
            "total_revisit_units": self.total_revisit_units,
            "total_revisit_yield": round(self.total_revisit_yield, 4),
        }

    def restore(self, data: Dict[str, Any]) -> None:
        if not data:
            return
        self._sources.clear()
        for sid, sd in (data.get("sources") or {}).items():
            self._sources[sid] = SourceRecord.from_dict(sd)
        self._index_records()
        self.total_revisits = int(data.get("total_revisits", 0))
        self.total_revisit_units = int(data.get("total_revisit_units", 0))
        self.total_revisit_yield = float(data.get("total_revisit_yield", 0.0))


class SourceReprocessingEngine:
    """Thin, canonical facade over the Source Continuum.

    Vocabulary-level entry point for the source→knowledge evolution
    milestones: it exposes trigger evaluation, Expected Information Gain,
    coverage reporting, budget handling and segment reprocessing while
    delegating EVERY execution to the continuum (→ canonical KAE pipeline).
    There is exactly one source of truth and one KG write path.
    """

    def __init__(self, continuum: SourceContinuum) -> None:
        self._continuum = continuum

    @property
    def continuum(self) -> SourceContinuum:
        return self._continuum

    # budget evolutivo — deterministic and documented (I-SOURCE-4/§12)
    def compute_budget(self, base_budget: float, t_ref: float,
                       r_min: float = 0.0, dt_ref: float = 3600.0,
                       a: float = 0.5, t: Optional[float] = None) -> Dict[str, float]:
        """Ch(t): cognitive-hourly budget growing with processing deficit.
        B(t) = units per session; Be(t) = planning effort.
        """
        t = _now() if t is None else float(t)
        elapsed = max(0.0, (t - float(t_ref)) / max(1.0, float(dt_ref)))
        deficit = max(0.0, 1.0 - float(r_min))
        growth = (1.0 + float(a) * deficit) ** elapsed
        ch = base_budget * growth
        b = max(1, int(ch))
        be = max(1.0, round(ch * 0.25, 2))
        return {"Ch_t": round(ch, 4), "B_t": float(b), "Be_t": be,
                "elapsed_cycles": round(elapsed, 4)}

    def plan(self, budget_units: Optional[int] = None,
             context_concepts: Optional[List[str]] = None,
             max_sources: int = 3) -> List[Dict[str, Any]]:
        return self._continuum.plan_revisit(
            budget_units=budget_units,
            context_concepts=context_concepts,
            max_sources=max_sources,
        )

    def eig(self, source_id: Optional[str] = None,
            unit_index: Optional[int] = None,
            weights: Optional[Dict[str, float]] = None,
            demand: float = 0.0) -> Dict[str, Any]:
        return self._continuum.expected_information_gain(
            source_id=source_id, unit_index=unit_index,
            weights=weights, demand=demand,
        )

    def coverage(self, source_id: Optional[str] = None) -> Dict[str, Any]:
        return self._continuum.coverage_report(source_id=source_id).to_dict()

    def evaluate(self, demand_topics: Optional[List[str]] = None,
                 context_concepts: Optional[List[str]] = None,
                 scheduled_interval: Optional[float] = None,
                 budget_units: Optional[int] = None,
                 weights: Optional[Dict[str, float]] = None,
                 demand: float = 0.0) -> Dict[str, Any]:
        return self._continuum.evaluate_triggers(
            demand_topics=demand_topics,
            context_concepts=context_concepts,
            scheduled_interval=scheduled_interval,
            budget_units=budget_units,
            weights=weights,
            demand=demand,
        )

    def reprocess(self, source_id: str, unit_index: Optional[int] = None,
                  max_units: Optional[int] = None,
                  reason: str = "trigger:reprocess",
                  trigger: str = TRIGGER_MANUAL) -> Dict[str, Any]:
        return self._continuum.reprocess(
            source_id=source_id, unit_index=unit_index,
            max_units=max_units, reason=reason, trigger=trigger,
        )
