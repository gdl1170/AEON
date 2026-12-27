"""Dynamic confidence model (Architecture: separation of learning and response).

Confidence of a knowledge item is recomputed whenever the underlying
evidence changes:

    confidence = source_reliability * extraction_confidence
                 * independent_sources_factor * consistency
                 * conflict_penalty
                 * (recency as a bounded time modifier)

Every factor is bounded away from 0 so a single weak signal cannot
destroy the score, and away from 1 so confidence never reaches
certainty without evidence.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from core.candidate_knowledge import source_reliability

# Time (seconds) after which a knowledge item's recency factor halves.
RECENCY_HALF_LIFE = 30 * 24 * 3600  # 30 days

# Never 0, never 1: no evidence is worth nothing and none is certainty.
CONFIDENCE_FLOOR = 0.1
CONFIDENCE_CAP = 0.999

# F2 — Confidence semantics contract.
# Confidence is a bounded dynamic score measuring how much the available
# evidence supports a claim. It is NOT any of:
#   * validation status      (candidate.state / pipeline outcome)
#   * verified flag          (only the KAE chain produces verification)
#   * knowledge              (the KG is written only inside authorized_write)
#   * provenance             (source / evidence / provenance are separate)
# A high confidence alone can NEVER:
#   * create consolidated knowledge
#   * set verified=True
#   * write directly into the KG
#   * bypass Candidate -> Validation -> KAE
CONFIDENCE_CONTRACT: Dict[str, Dict[str, str]] = {
    "confidence": {
        "definition": (
            "bounded dynamic score of evidence support (0..1), computed by "
            "ConfidenceModel from source_reliability, extraction_confidence, "
            "independent_sources, consistency, conflict_penalty and recency"
        ),
        "is_not": "validation_status, verified, knowledge, provenance",
    },
    "validation_status": {
        "definition": "pipeline outcome of a candidate (pending/validated/rejected/conflicting/obsolete)",
        "is_not": "confidence",
    },
    "verified": {
        "definition": "flag produced exclusively by the KAE consolidation chain",
        "is_not": "high confidence",
    },
    "source_reliability": {
        "definition": "static reliability class of the source type (SOURCE_RELIABILITY)",
        "is_not": "confidence",
    },
    "evidence_strength": {
        "definition": "independent_sources / evidence list / provenance count",
        "is_not": "confidence",
    },
    "knowledge": {
        "definition": "consolidated state written to the KG inside authorized_write",
        "is_not": "confidence, memory, retrieval result",
    },
}

# Semantic bands for observability/reporting only. NEVER used as a write gate.
CONFIDENCE_BANDS: Dict[str, float] = {
    "low": 0.34,
    "medium": 0.60,
    "high": 0.80,
}


def confidence_band(value: float) -> str:
    """Observability-only band label for a confidence score."""
    v = _clamp(value, 0.0, 1.0)
    if v < CONFIDENCE_BANDS["low"]:
        return "low"
    if v < CONFIDENCE_BANDS["medium"]:
        return "medium"
    if v < CONFIDENCE_BANDS["high"]:
        return "high"
    return "high"


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def independent_sources_factor(n: int) -> float:
    """More independent sources raise the factor toward 1 (never reach it)."""
    return min(1.0, 0.5 + 0.15 * max(0, int(n)))


def recency_factor(age_seconds: float) -> float:
    """Exponential decay: recent evidence is worth more (floor 0.1)."""
    return max(0.1, math.exp(-max(0.0, age_seconds) / RECENCY_HALF_LIFE))


def consistency_factor(consistency_score: float) -> float:
    """Consistency against consolidated knowledge: 1.0 consistent, low when
    the statement contradicts verified knowledge."""
    return _clamp(consistency_score, 0.1, 1.0)


def conflict_penalty(conflict_count: int) -> float:
    """Each open conflict halves a share of the confidence (floor 0.1)."""
    return max(0.1, 1.0 - 0.5 * max(0, int(conflict_count)))


def dynamic_confidence(
    source: str = "default",
    extraction_confidence: float = 0.5,
    independent_sources: int = 1,
    age_seconds: float = 0.0,
    consistency_score: float = 1.0,
    conflict_count: int = 0,
    source_reliability_value: Optional[float] = None,
) -> float:
    """Compute the dynamic confidence of a candidate knowledge item."""
    r_s = _clamp(
        source_reliability_value if source_reliability_value is not None
        else source_reliability(source),
        0.1, 1.0,
    )
    e = _clamp(extraction_confidence, 0.1, 1.0)
    n_f = independent_sources_factor(independent_sources)
    rec = recency_factor(age_seconds)
    cons = consistency_factor(consistency_score)
    c_p = conflict_penalty(conflict_count)

    base = r_s * e * n_f * cons * c_p
    return _clamp(0.85 * base + 0.15 * rec, CONFIDENCE_FLOOR, CONFIDENCE_CAP)


@dataclass
class ConfidenceFactor:
    name: str
    value: float
    weight: float
    note: str = ""


@dataclass
class ConfidenceSemantics:
    """F2 — read-only, observable view of the semantic dimensions of a
    knowledge item.

    Deliberately separates the dimensions that are often conflated with
    confidence:

      * ``confidence``          — dynamic evidence-support score (0..1)
      * ``source_reliability``  — static reliability class of the source type
      * ``evidence_strength``   — independent sources / evidence list size
      * ``validation_status``   — pipeline outcome (pending/validated/…)
      * ``contradiction_state`` — F1 classified conflicts (CONFIRM/…)
      * ``provenance``          — provenance records (separate from confidence)
      * ``knowledge_state``     — hint about consolidated knowledge, if any

    This object NEVER writes anywhere: it is a pure read-only snapshot used
    for observability and tracing. It cannot set ``verified``, cannot create
    consolidated knowledge and cannot bypass Candidate → Validation → KAE.
    """

    confidence: float
    confidence_band: str
    source_reliability: float
    extraction_confidence: float
    independent_sources: int
    evidence_count: int
    provenance_count: int
    validation_status: str
    contradiction_state: Dict[str, Any]
    knowledge_state: str
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "confidence": round(float(self.confidence), 3),
            "confidence_band": self.confidence_band,
            "source_reliability": round(float(self.source_reliability), 3),
            "extraction_confidence": round(float(self.extraction_confidence), 3),
            "independent_sources": int(self.independent_sources),
            "evidence_strength": {
                "evidence_count": int(self.evidence_count),
                "independent_sources": int(self.independent_sources),
                "independent_sources_factor": round(
                    independent_sources_factor(int(self.independent_sources)), 3),
            },
            "validation_status": self.validation_status,
            "contradiction_state": dict(self.contradiction_state or {}),
            "provenance_count": int(self.provenance_count),
            "knowledge_state": self.knowledge_state,
            "timestamp": round(float(self.timestamp), 3),
        }


class ConfidenceModel:
    """Stateless helper computing and recomputing confidence scores."""

    def compute(
        self,
        source: str = "default",
        extraction_confidence: float = 0.5,
        independent_sources: int = 1,
        age_seconds: float = 0.0,
        consistency_score: float = 1.0,
        conflict_count: int = 0,
        source_reliability_value: Optional[float] = None,
    ) -> float:
        return dynamic_confidence(
            source=source,
            extraction_confidence=extraction_confidence,
            independent_sources=independent_sources,
            age_seconds=age_seconds,
            consistency_score=consistency_score,
            conflict_count=conflict_count,
            source_reliability_value=source_reliability_value,
        )

    def breakdown(self, **kwargs) -> List[ConfidenceFactor]:
        r_s = _clamp(
            kwargs.get("source_reliability_value")
            if kwargs.get("source_reliability_value") is not None
            else source_reliability(kwargs.get("source", "default")),
            0.1, 1.0,
        )
        e = _clamp(kwargs.get("extraction_confidence", 0.5), 0.1, 1.0)
        n_f = independent_sources_factor(kwargs.get("independent_sources", 1))
        rec = recency_factor(kwargs.get("age_seconds", 0.0))
        cons = consistency_factor(kwargs.get("consistency_score", 1.0))
        c_p = conflict_penalty(kwargs.get("conflict_count", 0))
        return [
            ConfidenceFactor("source_reliability", r_s, 0.85),
            ConfidenceFactor("extraction_confidence", e, 0.85),
            ConfidenceFactor("independent_sources", n_f, 0.85),
            ConfidenceFactor("consistency", cons, 0.85),
            ConfidenceFactor("conflict_penalty", c_p, 0.85),
            ConfidenceFactor("recency", rec, 0.15),
        ]

    def recency_for_timestamp(self, created_at: float) -> float:
        return recency_factor(time.time() - created_at)

    def semantics(
        self,
        *,
        source: str = "default",
        extraction_confidence: float = 0.5,
        independent_sources: int = 1,
        age_seconds: float = 0.0,
        consistency_score: float = 1.0,
        conflict_count: int = 0,
        source_reliability_value: Optional[float] = None,
        evidence_count: int = 0,
        provenance_count: int = 0,
        validation_status: str = "pending",
        contradiction_state: Optional[Dict[str, Any]] = None,
        knowledge_state: str = "",
    ) -> ConfidenceSemantics:
        """Compose the F2 observable semantics view of a knowledge item.

        Read-only: computes the dynamic confidence from the given evidence
        inputs and bundles it with the OTHER dimensions (validation status,
        contradiction state, provenance count, knowledge-state hint) that are
        deliberately kept separate from confidence. This method never writes
        to the candidate, the KG or any memory.
        """
        confidence = self.compute(
            source=source,
            extraction_confidence=extraction_confidence,
            independent_sources=independent_sources,
            age_seconds=age_seconds,
            consistency_score=consistency_score,
            conflict_count=conflict_count,
            source_reliability_value=source_reliability_value,
        )
        rel = (
            _clamp(source_reliability_value, 0.0, 1.0)
            if source_reliability_value is not None
            else source_reliability(source)
        )
        return ConfidenceSemantics(
            confidence=confidence,
            confidence_band=confidence_band(confidence),
            source_reliability=round(rel, 3),
            extraction_confidence=_clamp(extraction_confidence, 0.0, 1.0),
            independent_sources=int(independent_sources),
            evidence_count=int(evidence_count),
            provenance_count=int(provenance_count),
            validation_status=validation_status,
            contradiction_state=contradiction_state or {},
            knowledge_state=knowledge_state,
        )
