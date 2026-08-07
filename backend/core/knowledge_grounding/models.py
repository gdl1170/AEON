from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class AnswerType(str, Enum):
    NUMBER = "number"
    DEFINITION = "definition"
    EXPLANATION = "explanation"
    LIST = "list"
    COMPARISON = "comparison"
    REASONING = "reasoning"
    PROCEDURE = "procedure"
    LOCATION = "location"
    DATE = "date"
    PERSON = "person"
    DESCRIPTION = "description"
    UNKNOWN = "unknown"


class GroundingDomain(str, Enum):
    ASTRONOMY = "astronomy"
    TECHNOLOGY = "technology"
    BIOLOGY = "biology"
    PHYSICS = "physics"
    CHEMISTRY = "chemistry"
    HISTORY = "history"
    GEOGRAPHY = "geography"
    LANGUAGE = "language"
    MUSIC = "music"
    MEDICINE = "medicine"
    PSYCHOLOGY = "psychology"
    PHILOSOPHY = "philosophy"
    METACOGNITION = "metacognition"
    GENERAL = "general"
    UNKNOWN = "unknown"


class CoherenceVerdict(str, Enum):
    COHERENT = "coherent"
    DOMAIN_MISMATCH = "domain_mismatch"
    TYPE_MISMATCH = "type_mismatch"
    CONTRADICTION = "contradiction"
    IMPOSSIBLE_VALUE = "impossible_value"
    OUT_OF_CONTEXT = "out_of_context"
    INSUFFICIENT = "insufficient"


@dataclass
class RelevanceScore:
    semantic_similarity: float = 0.0
    intent_alignment: float = 0.0
    topic_match: float = 0.0
    source_quality: float = 0.0
    temporal_fit: float = 0.0
    answer_usefulness: float = 0.0

    @property
    def final(self) -> float:
        raw = (
            self.semantic_similarity * 0.25
            + self.intent_alignment * 0.25
            + self.topic_match * 0.20
            + self.source_quality * 0.10
            + self.temporal_fit * 0.05
            + self.answer_usefulness * 0.15
        )
        return max(0.0, min(1.0, raw))

    def to_dict(self) -> Dict[str, float]:
        return {
            "semantic_similarity": round(self.semantic_similarity, 4),
            "intent_alignment": round(self.intent_alignment, 4),
            "topic_match": round(self.topic_match, 4),
            "source_quality": round(self.source_quality, 4),
            "temporal_fit": round(self.temporal_fit, 4),
            "answer_usefulness": round(self.answer_usefulness, 4),
            "final": round(self.final, 4),
        }


@dataclass
class AnswerTypeValidation:
    expected: AnswerType = AnswerType.UNKNOWN
    detected: AnswerType = AnswerType.UNKNOWN
    domain: str = ""
    valid: bool = False
    reason: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "expected": self.expected.value,
            "detected": self.detected.value,
            "domain": self.domain,
            "valid": self.valid,
            "reason": self.reason,
        }


@dataclass
class CoherenceResult:
    valid: bool = True
    verdict: CoherenceVerdict = CoherenceVerdict.COHERENT
    confidence: float = 1.0
    reasons: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "valid": self.valid,
            "verdict": self.verdict.value,
            "confidence": round(self.confidence, 4),
            "reasons": self.reasons[:5],
        }


@dataclass
class GroundedItem:
    item: Any = None
    relevance_score: RelevanceScore = field(default_factory=RelevanceScore)
    coherence: CoherenceResult = field(default_factory=CoherenceResult)
    grounded_confidence: float = 0.0
    accepted: bool = True
    rejection_reason: str = ""

    def to_dict(self) -> Dict[str, Any]:
        content = getattr(self.item, 'content', '') if self.item else ''
        source = getattr(self.item, 'source', '') if self.item else ''
        return {
            "content": content[:200],
            "source": source,
            "relevance": self.relevance_score.to_dict(),
            "coherence": self.coherence.to_dict(),
            "grounded_confidence": round(self.grounded_confidence, 4),
            "accepted": self.accepted,
            "rejection_reason": self.rejection_reason,
        }


@dataclass
class GroundingResult:
    grounded_items: List[GroundedItem] = field(default_factory=list)
    accepted_items: List = field(default_factory=list)
    rejected_items: List[GroundedItem] = field(default_factory=list)
    answer_type: AnswerTypeValidation = field(default_factory=AnswerTypeValidation)
    grounding_confidence: float = 0.0
    hallucination_risk: float = 0.0
    knowledge_retrieval_precision: float = 0.0
    rejected_ratio: float = 0.0
    fact_coherence_score: float = 0.0
    source_relevance_score: float = 0.0
    explanation: str = ""

    @property
    def has_accepted(self) -> bool:
        return len(self.accepted_items) > 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "accepted_count": len(self.accepted_items),
            "rejected_count": len(self.rejected_items),
            "answer_type": self.answer_type.to_dict(),
            "grounding_confidence": round(self.grounding_confidence, 4),
            "hallucination_risk": round(self.hallucination_risk, 4),
            "knowledge_retrieval_precision": round(self.knowledge_retrieval_precision, 4),
            "rejected_ratio": round(self.rejected_ratio, 4),
            "fact_coherence_score": round(self.fact_coherence_score, 4),
            "source_relevance_score": round(self.source_relevance_score, 4),
            "explanation": self.explanation[:400],
            "rejected": [r.to_dict() for r in self.rejected_items[:10]],
        }
