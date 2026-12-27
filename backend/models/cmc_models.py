from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import TYPE_CHECKING, Any, Dict, List, Optional

if TYPE_CHECKING:  # annotation-only names; no runtime import
    from models.epistemic_models import EpistemicKind


class MemoryType(str, Enum):
    WORKING = "working"
    EPISODIC = "episodic"
    SEMANTIC = "semantic"
    PROCEDURAL = "procedural"
    CONCEPT = "concept"


class KnowledgeStatus(str, Enum):
    VALIDATED = "validated"
    HYPOTHESIS = "hypothesis"
    UNCERTAIN = "uncertain"
    DEPRECATED = "deprecated"
    CONTRADICTED = "contradicted"
    OBSOLETE = "obsolete"


class MemoryActivationLevel(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INACTIVE = "inactive"


class MemoryActivationState(str, Enum):
    """Temporal memory state: memory is not binary (present/absent).

    STRONG → WEAK → LATENT → INACTIVE

    A weakened memory must never be destroyed outright: it becomes LATENT
    and can be reactivated by new information (section 4/13/15 of the
    temporal memory prompt).
    """
    STRONG = "strong"
    WEAK = "weak"
    LATENT = "latent"
    INACTIVE = "inactive"

    @classmethod
    def from_strength(cls, strength: float) -> "MemoryActivationState":
        if strength >= 0.7:
            return cls.STRONG
        if strength >= 0.45:
            return cls.WEAK
        if strength >= 0.2:
            return cls.LATENT
        return cls.INACTIVE


class EpistemicStatus(str, Enum):
    """Operational epistemic classification of a user-provided statement.

    An interlocutor must never be treated as an infallible source. Each
    statement is classified and, when necessary, confirmation is requested.
    OBSERVATION and HYPOTHESIS intentionally share their string values with
    the canonical EpistemicKind (models.epistemic_models); use
    to_epistemic_kind() to convert a status into the belief-store enum.
    """
    OBSERVATION = "observation"
    OPINION = "opinion"
    PREFERENCE = "preference"
    HYPOTHESIS = "hypothesis"
    VERIFIED = "verified"
    UNVERIFIED = "unverified"

    @classmethod
    def requires_confirmation(cls, status: "EpistemicStatus") -> bool:
        return status in (cls.OPINION, cls.HYPOTHESIS, cls.UNVERIFIED)

    def to_epistemic_kind(self) -> "EpistemicKind":
        from models.epistemic_models import EpistemicKind
        return {
            EpistemicStatus.OBSERVATION: EpistemicKind.OBSERVATION,
            EpistemicStatus.OPINION: EpistemicKind.CLAIM,
            EpistemicStatus.PREFERENCE: EpistemicKind.CLAIM,
            EpistemicStatus.HYPOTHESIS: EpistemicKind.HYPOTHESIS,
            EpistemicStatus.VERIFIED: EpistemicKind.FACT,
            EpistemicStatus.UNVERIFIED: EpistemicKind.UNKNOWN,
        }[self]


class ConflictType(str, Enum):
    APPARENT = "apparent"
    TEMPORAL = "temporal"
    CONTEXTUAL = "contextual"
    SOURCE = "source"
    UNRESOLVED = "unresolved"


class CognitiveTemporalRelation(str, Enum):
    """Rich cognitive/relational time relations (section 12 of the prompt)."""
    PRECEDES = "precedes"
    FOLLOWS = "follows"
    CONCURRENT = "concurrent"
    FREQUENTLY_ASSOCIATED = "frequently_associated"
    BEFORE_CHANGE = "before_change"
    AFTER_CHANGE = "after_change"


class ConflictResolutionType(str, Enum):
    KEEP_EXISTING = "keep_existing"
    OVERWRITE = "overwrite"
    MERGE = "merge"
    CREATE_HYPOTHESIS = "create_hypothesis"
    PREFER_HIGHER_CONFIDENCE = "prefer_higher_confidence"


class KnowledgeOperation(str, Enum):
    CONFIRM = "confirm"
    UPDATE = "update"
    MERGE = "merge"
    REJECT = "reject"
    CREATE_HYPOTHESIS = "create_hypothesis"


@dataclass
class SourceProvenance:
    source_id: str = ""
    source_type: str = ""  # document, web, user, experience, reasoning, simulation
    original_location: str = ""
    author: str = ""
    timestamp: float = field(default_factory=time.time)
    reliability: float = 0.5
    evidence_chain: List[str] = field(default_factory=list)
    parent_source: Optional[str] = None

    def to_dict(self) -> Dict:
        return {
            "source_id": self.source_id,
            "source_type": self.source_type,
            "original_location": self.original_location[:100] if self.original_location else "",
            "author": self.author,
            "timestamp": self.timestamp,
            "reliability": round(float(self.reliability), 4),
            "evidence_chain": self.evidence_chain[:10],
            "parent_source": self.parent_source,
        }


@dataclass
class MemoryEntry:
    entry_id: str
    content: str
    memory_type: MemoryType
    confidence: float = 0.5
    importance: float = 0.5
    status: KnowledgeStatus = KnowledgeStatus.UNCERTAIN
    source: Optional[SourceProvenance] = None
    created_at: float = field(default_factory=time.time)
    last_accessed: float = field(default_factory=time.time)
    access_count: int = 0
    version: int = 1
    relations: List[str] = field(default_factory=list)
    embedding_id: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)
    decay_rate: float = 0.01
    # ── Temporal memory state (section 4/13/15) ──
    activation_state: MemoryActivationState = MemoryActivationState.STRONG
    last_state_change: float = field(default_factory=time.time)
    reactivation_count: int = 0
    latent_since: Optional[float] = None
    decayed_to_latent: bool = False
    # ── Knowledge → origin question traceability (section 16) ──
    origin_question: str = ""
    contexts: List[str] = field(default_factory=list)
    # ── F5: non-destructive archival (never deleted, provenance preserved) ──
    archived: bool = False
    archived_at: Optional[float] = None

    def to_dict(self) -> Dict:
        return {
            "entry_id": self.entry_id[:12],
            "content": self.content[:200],
            "memory_type": self.memory_type.value,
            "confidence": round(float(self.confidence), 4),
            "importance": round(float(self.importance), 4),
            "status": self.status.value,
            "source": self.source.to_dict() if self.source else None,
            "created_at": self.created_at,
            "last_accessed": self.last_accessed,
            "access_count": self.access_count,
            "version": self.version,
            "relations": self.relations[:10],
            "decay_rate": round(float(self.decay_rate), 4),
            "activation_state": self.activation_state.value,
            "last_state_change": self.last_state_change,
            "reactivation_count": self.reactivation_count,
            "latent_since": self.latent_since,
            "decayed_to_latent": self.decayed_to_latent,
            "origin_question": self.origin_question[:200],
            "contexts": self.contexts[:10],
            "archived": self.archived,
            "archived_at": self.archived_at,
        }


@dataclass
class WorkingMemorySlot:
    slot_id: str
    content: str
    context: str = ""
    confidence: float = 0.5
    created_at: float = field(default_factory=time.time)
    ttl: float = 300.0

    def is_expired(self) -> bool:
        return time.time() - self.created_at > self.ttl

    def to_dict(self) -> Dict:
        return {
            "slot_id": self.slot_id[:12],
            "content": self.content[:200],
            "context": self.context[:100] if self.context else "",
            "confidence": round(float(self.confidence), 4),
            "created_at": self.created_at,
            "expired": self.is_expired(),
        }


@dataclass
class KnowledgeGapResult:
    gap_id: str
    missing_information: List[str] = field(default_factory=list)
    contradictions: List[Dict] = field(default_factory=list)
    low_confidence_areas: List[str] = field(default_factory=list)
    obsolete_knowledge: List[str] = field(default_factory=list)
    recommended_action: str = ""
    knowledge_score: float = 0.0
    detection_time: float = field(default_factory=time.time)

    def to_dict(self) -> Dict:
        return {
            "gap_id": self.gap_id[:12],
            "has_gap": self.knowledge_score < 0.6,
            "knowledge_score": round(float(self.knowledge_score), 4),
            "missing_information": self.missing_information[:10],
            "contradictions": self.contradictions[:5],
            "low_confidence_areas": self.low_confidence_areas[:10],
            "obsolete_knowledge": self.obsolete_knowledge[:10],
            "recommended_action": self.recommended_action,
            "detection_time": self.detection_time,
        }


@dataclass
class ConflictRecord:
    conflict_id: str
    entry_a_id: str
    entry_a_content: str
    entry_b_id: str
    entry_b_content: str
    conflict_reason: str = ""
    detected_at: float = field(default_factory=time.time)
    resolution: Optional[ConflictResolutionType] = None
    resolved_at: Optional[float] = None
    preferred_entry: Optional[str] = None
    # ── Dated, sourced contradiction (section 8) ──
    entry_a_source: str = ""
    entry_b_source: str = ""
    entry_a_reliability: float = 0.5
    entry_b_reliability: float = 0.5
    entry_a_timestamp: Optional[float] = None
    entry_b_timestamp: Optional[float] = None
    contradiction_type: str = "unresolved"

    def to_dict(self) -> Dict:
        return {
            "conflict_id": self.conflict_id[:12],
            "entry_a_id": self.entry_a_id[:12],
            "entry_a_content": self.entry_a_content[:100],
            "entry_b_id": self.entry_b_id[:12],
            "entry_b_content": self.entry_b_content[:100],
            "conflict_reason": self.conflict_reason[:200],
            "detected_at": self.detected_at,
            "resolution": self.resolution.value if self.resolution else None,
            "resolved_at": self.resolved_at,
            "preferred_entry": self.preferred_entry[:12] if self.preferred_entry else None,
            "entry_a_source": self.entry_a_source[:60],
            "entry_b_source": self.entry_b_source[:60],
            "entry_a_reliability": round(float(self.entry_a_reliability), 4),
            "entry_b_reliability": round(float(self.entry_b_reliability), 4),
            "entry_a_timestamp": self.entry_a_timestamp,
            "entry_b_timestamp": self.entry_b_timestamp,
            "contradiction_type": self.contradiction_type,
        }


@dataclass
class ValidationResult:
    operation: KnowledgeOperation
    confidence: float = 0.5
    conflicts: List[ConflictRecord] = field(default_factory=list)
    updated_entries: List[str] = field(default_factory=list)
    new_hypotheses: List[str] = field(default_factory=list)
    status: str = "completed"

    def to_dict(self) -> Dict:
        return {
            "operation": self.operation.value,
            "confidence": round(float(self.confidence), 4),
            "conflicts": [c.to_dict() for c in self.conflicts],
            "updated_entries": [e[:12] for e in self.updated_entries],
            "new_hypotheses": [h[:12] for h in self.new_hypotheses],
            "status": self.status,
        }


@dataclass
class CMCMetrics:
    total_entries: int = 0
    working_slots: int = 0
    episodic_count: int = 0
    semantic_count: int = 0
    procedural_count: int = 0
    concept_count: int = 0
    conflicts_detected: int = 0
    conflicts_resolved: int = 0
    validations_performed: int = 0
    consolidations_performed: int = 0
    forget_operations: int = 0
    external_retrievals: int = 0
    avg_confidence: float = 0.0
    avg_importance: float = 0.0
    hit_rate: float = 0.0
    query_count: int = 0
    memory_first_hits: int = 0
    reactivation_count: int = 0
    latent_entries: int = 0
    epistemic_classifications: int = 0
    confirmations_requested: int = 0

    def to_dict(self) -> Dict:
        return {
            "total_entries": self.total_entries,
            "working_slots": self.working_slots,
            "episodic_count": self.episodic_count,
            "semantic_count": self.semantic_count,
            "procedural_count": self.procedural_count,
            "concept_count": self.concept_count,
            "conflicts_detected": self.conflicts_detected,
            "conflicts_resolved": self.conflicts_resolved,
            "validations_performed": self.validations_performed,
            "consolidations_performed": self.consolidations_performed,
            "forget_operations": self.forget_operations,
            "external_retrievals": self.external_retrievals,
            "avg_confidence": round(float(self.avg_confidence), 4),
            "avg_importance": round(float(self.avg_importance), 4),
            "hit_rate": round(float(self.hit_rate), 4),
            "query_count": self.query_count,
            "memory_first_hits": self.memory_first_hits,
            "reactivation_count": self.reactivation_count,
            "latent_entries": self.latent_entries,
            "epistemic_classifications": self.epistemic_classifications,
            "confirmations_requested": self.confirmations_requested,
        }
