from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import numpy as np


@dataclass
class AlignmentScore:
    score: float = 0.0
    compatible: bool = False
    explanation: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "score": round(self.score, 4),
            "compatible": self.compatible,
            "explanation": self.explanation[:200],
        }


@dataclass
class SemanticRelevanceResult:
    query: str = ""
    query_domain: str = "unknown"
    document_content: str = ""
    document_domain: str = "unknown"
    domain_score: float = 0.0
    semantic_score: float = 0.0
    concept_overlap: float = 0.0
    ontology_similarity: float = 0.0
    intent_bias: float = 0.0
    overall_score: float = 0.0
    accepted: bool = False
    reason: str = ""
    alternative_domains: List[str] = field(default_factory=list)

    @property
    def rejected(self) -> bool:
        return not self.accepted

    def to_dict(self) -> Dict[str, Any]:
        return {
            "query": self.query[:100],
            "query_domain": self.query_domain,
            "document_domain": self.document_domain,
            "domain_score": round(self.domain_score, 4),
            "semantic_score": round(self.semantic_score, 4),
            "concept_overlap": round(self.concept_overlap, 4),
            "ontology_similarity": round(self.ontology_similarity, 4),
            "intent_bias": round(self.intent_bias, 4),
            "overall_score": round(self.overall_score, 4),
            "accepted": self.accepted,
            "reason": self.reason[:300],
            "alternative_domains": self.alternative_domains[:5],
        }


@dataclass
class RetrievalValidationReport:
    validated_documents: List[SemanticRelevanceResult] = field(default_factory=list)
    rejected_documents: List[SemanticRelevanceResult] = field(default_factory=list)
    average_score: float = 0.0
    retrieval_quality: float = 0.0
    recommended_action: str = "proceed"
    retry_count: int = 0

    @property
    def all_rejected(self) -> bool:
        return len(self.validated_documents) == 0 and len(self.rejected_documents) > 0

    @property
    def all_accepted(self) -> bool:
        return len(self.rejected_documents) == 0 and len(self.validated_documents) > 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "accepted_count": len(self.validated_documents),
            "rejected_count": len(self.rejected_documents),
            "average_score": round(self.average_score, 4),
            "retrieval_quality": round(self.retrieval_quality, 4),
            "recommended_action": self.recommended_action,
            "retry_count": self.retry_count,
            "accepted": [r.to_dict() for r in self.validated_documents[:10]],
            "rejected": [r.to_dict() for r in self.rejected_documents[:10]],
        }


@dataclass
class KnowledgeGap:
    reason: str = ""
    expected_domain: str = ""
    retrieved_domains: List[str] = field(default_factory=list)
    suggested_actions: List[str] = field(default_factory=list)
    confidence: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "reason": self.reason[:300],
            "expected_domain": self.expected_domain,
            "retrieved_domains": self.retrieved_domains[:10],
            "suggested_actions": self.suggested_actions[:5],
            "confidence": round(self.confidence, 4),
        }


@dataclass
class SemanticValidationTrace:
    query: str = ""
    resolved_domain: str = "unknown"
    retrieved_domains: List[str] = field(default_factory=list)
    accepted_documents: List[str] = field(default_factory=list)
    rejected_documents: List[str] = field(default_factory=list)
    scores: List[float] = field(default_factory=list)
    decision: str = "accepted"
    timestamp: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "query": self.query[:100],
            "resolved_domain": self.resolved_domain,
            "retrieved_domains": self.retrieved_domains[:5],
            "accepted_count": len(self.accepted_documents),
            "rejected_count": len(self.rejected_documents),
            "avg_score": round(float(np.mean(self.scores)), 4) if self.scores else 0.0,
            "decision": self.decision,
            "timestamp": self.timestamp or time.time(),
        }
