from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class EpistemicKind(str, Enum):
    """Epistemic status of a knowledge item, from pure data to contested belief.

    FACT requires multiple independent external sources and no open conflict;
    a prediction is a falsifiable statement with measured error against reality.
    """
    OBSERVATION = "observation"
    CLAIM = "claim"
    HYPOTHESIS = "hypothesis"
    INFERENCE = "inference"
    FACT = "fact"
    PREDICTION = "prediction"
    CONFLICT = "conflict"
    UNKNOWN = "unknown"


class ProvenanceSource(str, Enum):
    """Where a statement comes from. INTERNAL_* can never, by themselves,
    certify a FACT (anti-self-confirmation rule)."""
    USER = "user"
    WEB = "web"
    FILE = "file"
    SENSOR = "sensor"
    INTERNAL_INFERENCE = "internal_inference"
    INTERNAL_HYPOTHESIS = "internal_hypothesis"

    @property
    def is_external(self) -> bool:
        return self in (ProvenanceSource.USER, ProvenanceSource.WEB,
                        ProvenanceSource.FILE, ProvenanceSource.SENSOR)


EXTERNAL_SOURCES = {s for s in ProvenanceSource if s.is_external}


@dataclass
class BeliefRecord:
    belief_id: str
    content: str
    kind: EpistemicKind
    status: str
    confidence: float
    provenance: str
    source: str
    context: str = ""
    rationale: str = ""
    evidence_sources: List[str] = field(default_factory=list)
    independent_sources: List[str] = field(default_factory=list)
    conflict_ids: List[str] = field(default_factory=list)
    version: int = 1
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "belief_id": self.belief_id,
            "content": self.content,
            "kind": self.kind.value,
            "status": self.status,
            "confidence": self.confidence,
            "provenance": self.provenance,
            "source": self.source,
            "context": self.context,
            "rationale": self.rationale,
            "evidence_sources": list(self.evidence_sources),
            "independent_sources": list(self.independent_sources),
            "conflict_ids": list(self.conflict_ids),
            "version": self.version,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "BeliefRecord":
        return cls(
            belief_id=data["belief_id"],
            content=data["content"],
            kind=EpistemicKind(data["kind"]),
            status=data["status"],
            confidence=float(data["confidence"]),
            provenance=data["provenance"],
            source=data["source"],
            context=data.get("context", ""),
            rationale=data.get("rationale", ""),
            evidence_sources=list(data.get("evidence_sources", [])),
            independent_sources=list(data.get("independent_sources", [])),
            conflict_ids=list(data.get("conflict_ids", [])),
            version=int(data.get("version", 1)),
            created_at=float(data.get("created_at", time.time())),
            updated_at=float(data.get("updated_at", time.time())),
        )


@dataclass
class BeliefRevision:
    """A traceable belief transition. Records v1 -> evidence -> v2 so the
    reasoning behind a change is inspectable, not a silent overwrite."""
    revision_id: str
    belief_id: str
    content: str
    previous_belief: str
    new_belief: str
    conflict_id: Optional[str]
    evidence: str
    rationale: str
    provenance: str
    confidence_old: float
    confidence_new: float
    status_old: str
    status_new: str
    correct: Optional[bool] = None
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "revision_id": self.revision_id,
            "belief_id": self.belief_id,
            "content": self.content,
            "previous_belief": self.previous_belief,
            "new_belief": self.new_belief,
            "conflict_id": self.conflict_id,
            "evidence": self.evidence,
            "rationale": self.rationale,
            "provenance": self.provenance,
            "confidence_old": self.confidence_old,
            "confidence_new": self.confidence_new,
            "status_old": self.status_old,
            "status_new": self.status_new,
            "correct": self.correct,
            "timestamp": self.timestamp,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "BeliefRevision":
        return cls(
            revision_id=data["revision_id"],
            belief_id=data["belief_id"],
            content=data["content"],
            previous_belief=data["previous_belief"],
            new_belief=data["new_belief"],
            conflict_id=data.get("conflict_id"),
            evidence=data.get("evidence", ""),
            rationale=data.get("rationale", ""),
            provenance=data.get("provenance", ""),
            confidence_old=float(data["confidence_old"]),
            confidence_new=float(data["confidence_new"]),
            status_old=data["status_old"],
            status_new=data["status_new"],
            correct=data.get("correct"),
            timestamp=float(data.get("timestamp", time.time())),
        )


@dataclass
class PredictionResult:
    """The predicted next state, with a confidence/uncertainty estimate and
    the model version that produced it."""
    prediction: Any
    uncertainty: float
    timestamp: float = field(default_factory=time.time)
    model_version: int = 1
    prediction_id: str = ""

    def to_dict(self) -> Dict[str, Any]:
        p = self.prediction
        if hasattr(p, "tolist"):
            p = p.tolist()
        return {
            "prediction": p,
            "uncertainty": self.uncertainty,
            "timestamp": self.timestamp,
            "model_version": self.model_version,
            "prediction_id": self.prediction_id,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PredictionResult":
        return cls(
            prediction=data["prediction"],
            uncertainty=float(data["uncertainty"]),
            timestamp=float(data.get("timestamp", time.time())),
            model_version=int(data.get("model_version", 1)),
            prediction_id=data.get("prediction_id", ""),
        )


@dataclass
class PredictionError:
    """Quantified divergence between a prediction and the observed state."""
    magnitude: float
    normalized: float
    surprise: float
    prediction_id: str = ""
    observation_id: str = ""
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "magnitude": self.magnitude,
            "normalized": self.normalized,
            "surprise": self.surprise,
            "prediction_id": self.prediction_id,
            "observation_id": self.observation_id,
            "timestamp": self.timestamp,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PredictionError":
        return cls(
            magnitude=float(data["magnitude"]),
            normalized=float(data["normalized"]),
            surprise=float(data["surprise"]),
            prediction_id=data.get("prediction_id", ""),
            observation_id=data.get("observation_id", ""),
            timestamp=float(data.get("timestamp", time.time())),
        )


@dataclass
class CognitiveCycleResult:
    """Full, inspectable output of one cognitive cycle step."""
    step_id: str
    observation_id: str
    text: str
    source: str
    embedded: bool
    prediction_error: Optional[PredictionError] = None
    memory_hits: int = 0
    belief: Optional[Dict[str, Any]] = None
    revision: Optional[Dict[str, Any]] = None
    curiosity: Optional[float] = None
    alignment: Optional[float] = None
    next_prediction: Optional[PredictionResult] = None
    air: Optional[Dict[str, Any]] = None
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "step_id": self.step_id,
            "observation_id": self.observation_id,
            "text": self.text,
            "source": self.source,
            "embedded": self.embedded,
            "prediction_error": self.prediction_error.to_dict() if self.prediction_error else None,
            "memory_hits": self.memory_hits,
            "belief": self.belief,
            "revision": self.revision,
            "curiosity": self.curiosity,
            "alignment": self.alignment,
            "next_prediction": self.next_prediction.to_dict() if self.next_prediction else None,
            "air": self.air,
            "timestamp": self.timestamp,
        }
