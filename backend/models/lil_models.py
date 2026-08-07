from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class AIRKind(str, Enum):
    ENTITY = "entity"
    EVENT = "event"
    RELATION = "relation"
    PROPOSITION = "proposition"


class SupportStatus(str, Enum):
    SUPPORTED = "supported"
    HYPOTHESIS = "hypothesis"
    CONFLICT = "conflict"
    UNKNOWN = "unknown"


class UncertaintyCategory(str, Enum):
    CERTAIN = "certain"
    CONFIDENT = "confident"
    PROBABLE = "probable"
    UNCERTAIN = "uncertain"
    DOUBTFUL = "doubtful"
    IGNORANT = "ignorant"


class CommunicationGoal(str, Enum):
    INFORM = "inform"
    ASK = "ask"
    CONFIRM = "confirm"
    EXPLAIN = "explain"
    SUGGEST = "suggest"
    EXPRESS_IGNORANCE = "express_ignorance"
    PRESENT_ALTERNATIVES = "present_alternatives"


class LinguisticFeedbackType(str, Enum):
    GOOD = "good"
    MISUNDERSTOOD = "misunderstood"
    TOO_COMPLEX = "too_complex"
    TOO_VAGUE = "too_vague"
    TOO_LONG = "too_long"
    HALLUCINATED = "hallucinated"
    OFF_TOPIC = "off_topic"


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


@dataclass
class AirEntity:
    entity_id: str
    label: str
    kind: str = "entity"
    attributes: Dict[str, Any] = field(default_factory=dict)
    created_at: float = field(default_factory=time.time)
    provenance: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "entity_id": self.entity_id,
            "label": self.label,
            "kind": self.kind,
            "attributes": self.attributes,
            "created_at": self.created_at,
            "provenance": self.provenance[:120],
        }


@dataclass
class AirRelation:
    relation_id: str
    source: str
    relation_type: str
    target: str
    strength: float = 0.5
    certainty: float = 0.5
    temporal_scope: Optional[str] = None
    sources: List[str] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "relation_id": self.relation_id,
            "source": self.source,
            "relation_type": self.relation_type,
            "target": self.target,
            "strength": round(float(self.strength), 4),
            "certainty": round(float(self.certainty), 4),
            "temporal_scope": self.temporal_scope,
            "sources": self.sources[:10],
            "created_at": self.created_at,
        }


@dataclass
class AirEvent:
    event_id: str
    action: str
    agent: str = ""
    objects: List[str] = field(default_factory=list)
    place: str = ""
    time_scope: Optional[str] = None
    causal_sources: List[str] = field(default_factory=list)
    causal_targets: List[str] = field(default_factory=list)
    confidence: float = 0.5
    created_at: float = field(default_factory=time.time)
    provenance: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "event_id": self.event_id,
            "action": self.action,
            "agent": self.agent,
            "objects": self.objects[:10],
            "place": self.place,
            "time_scope": self.time_scope,
            "causal_sources": self.causal_sources[:10],
            "causal_targets": self.causal_targets[:10],
            "confidence": round(float(self.confidence), 4),
            "created_at": self.created_at,
            "provenance": self.provenance[:120],
        }


@dataclass
class AirProposition:
    proposition_id: str
    subject: str
    predicate: str
    obj: str
    truth_value: float = 0.5
    confidence: float = 0.5
    uncertainty: str = "uncertain"
    status: SupportStatus = SupportStatus.UNKNOWN
    temporal_validity: Optional[str] = None
    sources: List[str] = field(default_factory=list)
    context: str = ""
    alternatives: List[str] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)

    @property
    def text(self) -> str:
        return f"{self.subject} {self.predicate} {self.obj}".strip()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "proposition_id": self.proposition_id,
            "subject": self.subject,
            "predicate": self.predicate,
            "object": self.obj,
            "text": self.text,
            "truth_value": round(float(self.truth_value), 4),
            "confidence": round(float(self.confidence), 4),
            "uncertainty": self.uncertainty,
            "status": self.status.value,
            "temporal_validity": self.temporal_validity,
            "sources": self.sources[:10],
            "context": self.context[:200],
            "alternatives": self.alternatives[:10],
            "created_at": self.created_at,
        }


@dataclass
class CommunicationIntent:
    intent_id: str
    goal: CommunicationGoal
    audience: str = "user"
    language: str = "it"
    concepts: List[str] = field(default_factory=list)
    propositions: List[AirProposition] = field(default_factory=list)
    priority: float = 0.5
    evidence: List[str] = field(default_factory=list)
    certainty: float = 0.5
    tone: str = "neutral"
    constraints: Dict[str, Any] = field(default_factory=dict)
    created_at: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "intent_id": self.intent_id,
            "goal": self.goal.value,
            "audience": self.audience,
            "language": self.language,
            "concepts": self.concepts[:20],
            "propositions": [p.to_dict() for p in self.propositions[:20]],
            "priority": round(float(self.priority), 4),
            "evidence": self.evidence[:10],
            "certainty": round(float(self.certainty), 4),
            "tone": self.tone,
            "created_at": self.created_at,
        }


@dataclass
class LinguisticStrategy:
    strategy_id: str
    feedback_type: LinguisticFeedbackType
    language: str
    action: str
    description: str = ""
    times_used: int = 0
    effectiveness: float = 0.5
    last_used: float = field(default_factory=time.time)
    variants: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "strategy_id": self.strategy_id,
            "feedback_type": self.feedback_type.value,
            "language": self.language,
            "action": self.action,
            "description": self.description,
            "times_used": self.times_used,
            "effectiveness": round(float(self.effectiveness), 4),
            "last_used": self.last_used,
            "variants": self.variants[:10],
        }


@dataclass
class LilContradictionObject:
    contradiction_id: str
    claim_a: str
    claim_b: str
    source_a: str = ""
    source_b: str = ""
    evidence_a: List[str] = field(default_factory=list)
    evidence_b: List[str] = field(default_factory=list)
    context: str = ""
    detected_at: float = field(default_factory=time.time)
    contradiction_type: str = "unresolved"
    severity: str = "medium"
    status: str = "open"
    resolution_strategy: str = ""
    explanation: str = ""
    related_conflict_ids: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "contradiction_id": self.contradiction_id,
            "claim_a": self.claim_a,
            "claim_b": self.claim_b,
            "source_a": self.source_a[:120],
            "source_b": self.source_b[:120],
            "evidence_a": self.evidence_a[:10],
            "evidence_b": self.evidence_b[:10],
            "context": self.context[:200],
            "detected_at": self.detected_at,
            "contradiction_type": self.contradiction_type,
            "severity": self.severity,
            "status": self.status,
            "resolution_strategy": self.resolution_strategy,
            "explanation": self.explanation,
            "related_conflict_ids": self.related_conflict_ids[:10],
        }
