from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Tuple

from core.relevance.models import (
    KnowledgeGap,
    RetrievalValidationReport,
    SemanticRelevanceResult,
)

log = logging.getLogger("aeon")

_DEFAULT_THRESHOLD = 0.35
_MAX_RETRIES = 2


class RetrievalValidator:
    def __init__(self, threshold: float = _DEFAULT_THRESHOLD):
        self._threshold = threshold

    @property
    def threshold(self) -> float:
        return self._threshold

    def set_threshold(self, value: float) -> None:
        self._threshold = max(0.0, min(1.0, value))

    def validate(
        self, results: List[SemanticRelevanceResult]
    ) -> RetrievalValidationReport:
        accepted: List[SemanticRelevanceResult] = []
        rejected: List[SemanticRelevanceResult] = []

        for r in results:
            if r.overall_score >= self._threshold:
                r.accepted = True
                r.reason = f"score={r.overall_score:.2f} >= threshold={self._threshold}"
                accepted.append(r)
            else:
                r.accepted = False
                r.reason = (
                    f"score={r.overall_score:.2f} < threshold={self._threshold}"
                )
                rejected.append(r)

        all_scores = [r.overall_score for r in results]
        avg_score = float(sum(all_scores)) / max(len(all_scores), 1)

        if not results:
            retrieval_quality = 0.0
        elif not accepted:
            retrieval_quality = 0.0
        else:
            retrieval_quality = avg_score * (len(accepted) / max(len(results), 1))

        if len(accepted) == 0 and len(rejected) > 0:
            recommended_action = "retry"
        elif retrieval_quality < 0.3:
            recommended_action = "retry"
        elif len(accepted) >= len(rejected):
            recommended_action = "proceed"
        else:
            recommended_action = "proceed_with_caution"

        return RetrievalValidationReport(
            validated_documents=accepted,
            rejected_documents=rejected,
            average_score=avg_score,
            retrieval_quality=retrieval_quality,
            recommended_action=recommended_action,
        )

    def build_knowledge_gap(
        self,
        query: str,
        query_domain: str,
        retrieved_domains: List[str],
        report: RetrievalValidationReport,
    ) -> KnowledgeGap:
        return KnowledgeGap(
            reason=(
                f"La domanda riguarda {query_domain}. "
                f"Sono stati recuperati {len(retrieved_domains)} documenti "
                f"dei domini {', '.join(set(retrieved_domains))}. "
                f"Nessun documento supera la soglia di rilevanza ({self._threshold})."
            ),
            expected_domain=query_domain,
            retrieved_domains=list(set(retrieved_domains)),
            suggested_actions=[
                f"Rieseguire il retrieval vincolando il dominio a {query_domain}",
                "Utilizzare i concetti risolti per espandere la query",
                "Consultare l'ontologia per relazioni di dominio",
            ],
            confidence=report.average_score,
        )
