from __future__ import annotations

import logging
from typing import List

from core.relevance.models import (
    KnowledgeGap,
    RetrievalValidationReport,
    SemanticRelevanceResult,
)

log = logging.getLogger("aeon")

_DEFAULT_THRESHOLD = 0.35
_MAX_RETRIES = 2



# Same opening as every other honest abstention (core.knowledge_explanation
# .ABSTENTION_LEAD); kept literal here so this module stays import-light.
GAP_LEAD = (
    "Non lo so. Non ho evidenze sufficienti nel mio grafo per rispondere, "
    "e non invento."
)

# The domain classifier speaks internal English codes; an answer must not.
_DOMAIN_LABELS_IT = {
    "astronomy": "astronomia", "biology": "biologia", "chemistry": "chimica",
    "computer_science": "informatica", "economics": "economia",
    "geography": "geografia", "history": "storia", "literature": "letteratura",
    "mathematics": "matematica", "medicine": "medicina", "philosophy": "filosofia",
    "physics": "fisica", "technology": "tecnologia", "art": "arte",
    "music": "musica", "sport": "sport", "politics": "politica",
    "unknown": "dominio non classificato", "general": "conoscenza generale",
}


def _is_unclassified(code: str) -> bool:
    return str(code or "unknown").strip().lower() in ("", "unknown", "general")


def gap_reason_text(query_domain: str, n_docs: int, domains: List[str],
                    threshold: float) -> str:
    """The honest abstention for a retrieval with no pertinent document."""
    labels = ", ".join(domain_label(d) for d in domains)
    subject = ("Per questa domanda" if _is_unclassified(query_domain)
               else f"La domanda riguarda {domain_label(query_domain)}, ma")
    if n_docs == 1:
        docs = f"l'unico documento recuperato ({labels}) non supera"
    else:
        docs = f"nessuno dei {n_docs} documenti recuperati ({labels}) supera"
    return f"{GAP_LEAD} {subject} {docs} la soglia di pertinenza ({threshold})."


def consolidation_hint(query_domain: str) -> str:
    if _is_unclassified(query_domain):
        return "Per consolidare: fornire fonti pertinenti alla domanda."
    return (f"Per consolidare: fornire fonti di {domain_label(query_domain)} "
            f"pertinenti alla domanda.")


def domain_label(code: str) -> str:
    """Italian name of a domain code; unmapped codes keep underscores out."""
    key = str(code or "unknown").strip().lower()
    return _DOMAIN_LABELS_IT.get(key, key.replace("_", " "))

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
        # Deduplicate while preserving first-occurrence order.  A ``set`` here
        # made the rendered reason depend on ``PYTHONHASHSEED``: the same
        # knowledge produced "astronomy, technology, unknown" in one process
        # and "technology, astronomy, unknown" in another (measured on the
        # RC-10 FASE 0 benchmark, q010).  Order is not a property of the data,
        # so it must never leak into the answer text.
        domains = list(dict.fromkeys(retrieved_domains))
        return KnowledgeGap(
            reason=gap_reason_text(
                query_domain, len(retrieved_domains), domains, self._threshold),
            expected_domain=query_domain,
            retrieved_domains=domains,
            suggested_actions=[
                f"Rieseguire il retrieval vincolando il dominio a {domain_label(query_domain)}",
                "Utilizzare i concetti risolti per espandere la query",
                "Consultare l'ontologia per relazioni di dominio",
            ],
            confidence=report.average_score,
        )
