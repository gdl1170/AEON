from __future__ import annotations

import logging
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from core.error_handling import log_silent_error
from core.relevance.domain_alignment import DomainAlignment
from core.relevance.models import (
    KnowledgeGap,
    RetrievalValidationReport,
    SemanticRelevanceResult,
    SemanticValidationTrace,
)
from core.relevance.relevance_score import RelevanceScoreEngine
from core.relevance.retrieval_validator import RetrievalValidator
from core.relevance.topic_similarity import TopicSimilarity

log = logging.getLogger("aeon")


class SemanticRelevanceValidator:
    def __init__(
        self,
        embed_fn: Optional[Callable] = None,
        domain_alignment: Optional[DomainAlignment] = None,
        topic_similarity: Optional[TopicSimilarity] = None,
        score_engine: Optional[RelevanceScoreEngine] = None,
        retrieval_validator: Optional[RetrievalValidator] = None,
        ontology=None,
        knowledge_graph=None,
        threshold: float = 0.35,
        max_retries: int = 2,
    ):
        self._embed_fn = embed_fn
        self._ontology = ontology
        self._knowledge_graph = knowledge_graph
        self._domain_alignment = domain_alignment or DomainAlignment(
            ontology=ontology, knowledge_graph=knowledge_graph
        )
        self._topic_similarity = topic_similarity or TopicSimilarity(
            embed_fn=embed_fn
        )
        self._score_engine = score_engine or RelevanceScoreEngine()
        self._retrieval_validator = retrieval_validator or RetrievalValidator(
            threshold=threshold
        )
        self._max_retries = max_retries
        self._traces: List[SemanticValidationTrace] = []

    @property
    def traces(self) -> List[SemanticValidationTrace]:
        return list(self._traces)

    def validate(
        self,
        query: str,
        resolved_concepts: List[str],
        retrieved_chunks: List[Any],
    ) -> Tuple[RetrievalValidationReport, Optional[KnowledgeGap]]:
        if not retrieved_chunks:
            report = RetrievalValidationReport(
                validated_documents=[],
                rejected_documents=[],
                average_score=0.0,
                retrieval_quality=0.0,
                recommended_action="retry",
            )
            gap = KnowledgeGap(
                reason="Nessun documento recuperato.",
                expected_domain="unknown",
                retrieved_domains=[],
                suggested_actions=["Rieseguire il retrieval"],
                confidence=0.0,
            )
            return report, gap

        query_domain, query_domain_conf = self._domain_alignment.classify(query)

        results: List[SemanticRelevanceResult] = []
        all_domains: List[str] = []

        for chunk in retrieved_chunks:
            content = self._get_content(chunk)
            doc_domain, doc_domain_conf = self._domain_alignment.classify(content)
            all_domains.append(doc_domain)

            alignment = self._domain_alignment.align(query_domain, doc_domain)

            semantic_score = self._topic_similarity.compute(query, content)

            concept_overlap = self._compute_concept_overlap(
                resolved_concepts, content
            )

            ontology_sim = self._compute_ontology_similarity(
                resolved_concepts, content
            )

            intent_match = self._compute_intent_consistency(
                query, content, doc_domain, query_domain
            )

            result = SemanticRelevanceResult(
                query=query,
                query_domain=query_domain,
                document_content=content[:500],
                document_domain=doc_domain,
                domain_score=alignment.score,
                semantic_score=semantic_score,
                concept_overlap=concept_overlap,
                ontology_similarity=ontology_sim,
                intent_bias=intent_match,
            )
            result = self._score_engine.finalize_result(result)
            results.append(result)

        report = self._retrieval_validator.validate(results)

        gap = None
        if report.all_rejected:
            gap = self._retrieval_validator.build_knowledge_gap(
                query=query,
                query_domain=query_domain,
                retrieved_domains=all_domains,
                report=report,
            )
        elif report.recommended_action == "proceed_with_caution":
            gap = KnowledgeGap(
                reason=(
                    f"Rilevanza bassa per alcuni documenti. "
                    f"Media score={report.average_score:.2f}"
                ),
                expected_domain=query_domain,
                retrieved_domains=list(dict.fromkeys(all_domains)),
                suggested_actions=["Verificare la qualità del retrieval"],
                confidence=report.average_score,
            )

        self._record_trace(query, query_domain, all_domains, results, report)

        return report, gap

    def _compute_concept_overlap(
        self, query_concepts: List[str], document_text: str
    ) -> float:
        if not query_concepts or not document_text:
            return 0.0
        doc_lower = document_text.lower()
        matches = sum(1 for c in query_concepts if c.lower() in doc_lower)
        return matches / max(len(query_concepts), 1)

    def _compute_ontology_similarity(
        self, query_concepts: List[str], document_text: str
    ) -> float:
        if not self._ontology or not query_concepts:
            return 0.0
        doc_lower = document_text.lower()
        related = 0
        total = 0
        for c in query_concepts[:5]:
            total += 1
            try:
                if hasattr(self._ontology, "get_relations"):
                    rels = self._ontology.get_relations(c)
                    if rels:
                        for r in rels[:3]:
                            target = getattr(r, "target", getattr(r, "concept", None))
                            if target and str(target).lower() in doc_lower:
                                related += 1
                                break
            except Exception as exc:
                log_silent_error("semantic_relevance_validator", "internal", exc=exc)
        if total == 0:
            return 0.0
        return related / total

    def _compute_intent_consistency(
        self, query: str, document_text: str, doc_domain: str, query_domain: str
    ) -> float:
        if query_domain == doc_domain:
            return 0.8
        q_words = set(
            w.lower().strip(".,!?;:()[]{}\"'") for w in query.split() if len(w) > 2
        )
        d_words = set(
            w.lower().strip(".,!?;:()[]{}\"'")
            for w in document_text.split()
            if len(w) > 2
        )
        if not q_words:
            return 0.0
        overlap = len(q_words & d_words) / max(len(q_words), 1)
        return min(1.0, overlap * 1.5)

    def _get_content(self, chunk: Any) -> str:
        if isinstance(chunk, str):
            return chunk
        if hasattr(chunk, "content"):
            return getattr(chunk, "content", "")
        if hasattr(chunk, "text"):
            return getattr(chunk, "text", "")
        return str(chunk)

    def _record_trace(
        self,
        query: str,
        query_domain: str,
        retrieved_domains: List[str],
        results: List[SemanticRelevanceResult],
        report: RetrievalValidationReport,
    ) -> None:
        trace = SemanticValidationTrace(
            query=query,
            resolved_domain=query_domain,
            # First-occurrence order, never ``set`` order: the trace is an
            # observable artifact and its domain list must not depend on
            # ``PYTHONHASHSEED`` (same defect class as the gap payload above).
            retrieved_domains=list(dict.fromkeys(retrieved_domains)),
            accepted_documents=[
                r.document_content[:100] for r in report.validated_documents
            ],
            rejected_documents=[
                r.document_content[:100] for r in report.rejected_documents
            ],
            scores=[r.overall_score for r in results],
            decision=report.recommended_action,
            timestamp=time.time(),
        )
        self._traces.append(trace)
        if len(self._traces) > 1000:
            self._traces = self._traces[-500:]

        log.info(
            f"SRV | query_domain={query_domain} | "
            f"accepted={len(report.validated_documents)} | "
            f"rejected={len(report.rejected_documents)} | "
            f"avg_score={report.average_score:.3f} | "
            f"action={report.recommended_action}"
        )

    def get_state(self) -> Dict[str, Any]:
        return {
            "total_validations": len(self._traces),
            "threshold": self._retrieval_validator.threshold,
            "weights": self._score_engine.weights,
            "recent_traces": [t.to_dict() for t in self._traces[-5:]],
        }
