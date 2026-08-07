from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class RelevanceIntent(str, Enum):
    DEFINITION = "definition"
    EXPLANATION = "explanation"
    REASONING = "reasoning"
    METACOGNITION = "metacognition"
    COMPARISON = "comparison"
    PLANNING = "planning"
    CREATIVE = "creative"
    LEARNING = "learning"
    REFLECTION = "reflection"
    COUNT = "count"
    LIST = "list"
    GENERAL = "general"
    UNKNOWN = "unknown"


class RelevanceVerdict(str, Enum):
    SELECTED = "selected"
    REJECTED = "rejected"
    LOW_CONFIDENCE = "low_confidence"


@dataclass
class RelevanceScore:
    semantic_similarity: float = 0.0
    intent_match: float = 0.0
    topic_alignment: float = 0.0
    source_quality: float = 0.0
    contextual_fit: float = 0.0
    noise_penalty: float = 0.0

    @property
    def final(self) -> float:
        raw = (
            self.semantic_similarity * 0.30
            + self.intent_match * 0.25
            + self.topic_alignment * 0.20
            + self.source_quality * 0.10
            + self.contextual_fit * 0.10
            - self.noise_penalty * 0.05
        )
        return max(0.0, min(1.0, raw))

    def to_dict(self) -> Dict[str, float]:
        return {
            "semantic_similarity": round(self.semantic_similarity, 4),
            "intent_match": round(self.intent_match, 4),
            "topic_alignment": round(self.topic_alignment, 4),
            "source_quality": round(self.source_quality, 4),
            "contextual_fit": round(self.contextual_fit, 4),
            "noise_penalty": round(self.noise_penalty, 4),
            "final": round(self.final, 4),
        }


@dataclass
class RejectedItem:
    item_id: str
    content: str
    source: str
    reason: str
    confidence: float
    score: RelevanceScore

    def to_dict(self) -> Dict[str, Any]:
        return {
            "item_id": self.item_id,
            "content": self.content[:200],
            "source": self.source,
            "reason": self.reason,
            "confidence": round(self.confidence, 4),
            "score": self.score.to_dict(),
        }


@dataclass
class RelevantKnowledgeResult:
    selected_items: List = field(default_factory=list)
    rejected_items: List[RejectedItem] = field(default_factory=list)
    relevance_scores: Dict[str, RelevanceScore] = field(default_factory=dict)
    query_intent: RelevanceIntent = RelevanceIntent.UNKNOWN
    query_topic: str = ""
    noise_ratio: float = 0.0
    avg_relevance: float = 0.0
    explanation: str = ""

    @property
    def has_selected(self) -> bool:
        return len(self.selected_items) > 0

    @property
    def rejection_count(self) -> int:
        return len(self.rejected_items)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "selected_count": len(self.selected_items),
            "rejected_count": len(self.rejected_items),
            "query_intent": self.query_intent.value,
            "query_topic": self.query_topic,
            "noise_ratio": round(self.noise_ratio, 4),
            "avg_relevance": round(self.avg_relevance, 4),
            "explanation": self.explanation[:300],
            "rejected": [r.to_dict() for r in self.rejected_items[:10]],
        }
