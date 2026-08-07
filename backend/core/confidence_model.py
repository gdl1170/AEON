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
from typing import Dict, List, Optional

from core.candidate_knowledge import source_reliability

# Time (seconds) after which a knowledge item's recency factor halves.
RECENCY_HALF_LIFE = 30 * 24 * 3600  # 30 days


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
    return _clamp(0.85 * base + 0.15 * rec)


@dataclass
class ConfidenceFactor:
    name: str
    value: float
    weight: float
    note: str = ""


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
