from __future__ import annotations

import logging
import math
from typing import Any, Dict, List, Optional

import numpy as np

from core.utils import safe_confidence

log = logging.getLogger("aeon")


class DynamicThresholds:
    """Adaptive confidence thresholds that adjust based on context.

    Thresholds shift based on:
    - Domain of the question (technical vs general)
    - Amount of available sources
    - Quality of retrieval
    - User history (experience accumulated)
    - Novelty of the question
    """

    def __init__(
        self,
        base_high: float = 0.70,
        base_medium: float = 0.40,
        base_low: float = 0.15,
    ):
        self._base_high = base_high
        self._base_medium = base_medium
        self._base_low = base_low
        self._interaction_count = 0
        self._avg_confidence_history: List[float] = []

    def get_thresholds(
        self,
        n_sources: int = 0,
        retrieval_quality: float = 0.0,
        domain_complexity: float = 0.5,
        question_novelty: float = 0.5,
    ) -> Dict[str, float]:
        source_adjustment = self._source_adjustment(n_sources)
        experience_adjustment = self._experience_adjustment()
        quality_adjustment = self._quality_adjustment(retrieval_quality)
        complexity_adjustment = self._complexity_adjustment(domain_complexity)

        total_adjustment = (
            source_adjustment
            + experience_adjustment
            + quality_adjustment
            + complexity_adjustment
        )

        high = max(0.3, min(0.95, self._base_high + total_adjustment))
        medium = max(0.15, min(0.80, self._base_medium + total_adjustment * 0.7))
        low = max(0.05, min(0.50, self._base_low + total_adjustment * 0.4))

        return {
            "high": round(high, 4),
            "medium": round(medium, 4),
            "low": round(low, 4),
        }

    def record_interaction(self, confidence: float) -> None:
        self._interaction_count += 1
        self._avg_confidence_history.append(confidence)
        if len(self._avg_confidence_history) > 50:
            self._avg_confidence_history = self._avg_confidence_history[-50:]

    def _source_adjustment(self, n_sources: int) -> float:
        if n_sources >= 10:
            return -0.10
        elif n_sources >= 5:
            return -0.05
        elif n_sources >= 2:
            return 0.0
        elif n_sources == 1:
            return 0.05
        else:
            return 0.10

    def _experience_adjustment(self) -> float:
        if self._interaction_count < 10:
            return 0.05
        elif self._interaction_count < 50:
            return 0.0
        elif self._interaction_count < 200:
            return -0.03
        else:
            return -0.05

    def _quality_adjustment(self, retrieval_quality: float) -> float:
        if retrieval_quality > 0.8:
            return -0.08
        elif retrieval_quality > 0.5:
            return -0.03
        elif retrieval_quality > 0.2:
            return 0.0
        else:
            return 0.05

    def _complexity_adjustment(self, complexity: float) -> float:
        if complexity > 0.8:
            return -0.05
        elif complexity < 0.2:
            return 0.03
        return 0.0

    def get_state(self) -> Dict[str, Any]:
        thresholds = self.get_thresholds()
        return {
            "base_thresholds": {
                "high": self._base_high,
                "medium": self._base_medium,
                "low": self._base_low,
            },
            "current_thresholds": thresholds,
            "interaction_count": self._interaction_count,
            "avg_recent_confidence": (
                round(float(np.mean(self._avg_confidence_history)), 4)
                if self._avg_confidence_history
                else 0.0
            ),
        }
