from __future__ import annotations

import logging
from typing import Dict, List, Optional

from core.relevance.models import SemanticRelevanceResult

log = logging.getLogger("aeon")


class RelevanceScoreEngine:
    def __init__(self, weights: Optional[Dict[str, float]] = None):
        self._weights = weights or {
            "domain_alignment": 0.30,
            "semantic_similarity": 0.25,
            "concept_overlap": 0.20,
            "ontology_similarity": 0.15,
            "intent_match": 0.10,
        }

    @property
    def weights(self) -> Dict[str, float]:
        return dict(self._weights)

    def set_weights(self, weights: Dict[str, float]) -> None:
        total = sum(weights.values())
        if abs(total - 1.0) > 0.01:
            raise ValueError(f"weights must sum to 1.0, got {total}")
        self._weights = dict(weights)

    def compute(
        self,
        domain_score: float,
        semantic_score: float,
        concept_overlap: float,
        ontology_similarity: float,
        intent_match: float,
    ) -> float:
        raw = (
            self._weights["domain_alignment"] * domain_score
            + self._weights["semantic_similarity"] * semantic_score
            + self._weights["concept_overlap"] * concept_overlap
            + self._weights["ontology_similarity"] * ontology_similarity
            + self._weights["intent_match"] * intent_match
        )
        return max(0.0, min(1.0, raw))

    def finalize_result(self, result: SemanticRelevanceResult) -> SemanticRelevanceResult:
        result.overall_score = self.compute(
            domain_score=result.domain_score,
            semantic_score=result.semantic_score,
            concept_overlap=result.concept_overlap,
            ontology_similarity=result.ontology_similarity,
            intent_match=result.intent_bias,
        )
        return result
