from __future__ import annotations

import logging
import time
from typing import Any, Dict, List, Optional

from core.utils import safe_confidence

from .context_analyzer import ContextAnalyzer
from .models import (
    RejectedItem,
    RelevanceIntent,
    RelevanceScore,
    RelevantKnowledgeResult,
)
from .relevance_scorer import RelevanceScorer

log = logging.getLogger("aeon")

_REJECTION_THRESHOLD = 0.35
_LOW_CONFIDENCE_THRESHOLD = 0.20


class RelevanceFilter:
    """Knowledge Retrieval Relevance Filter.

    Sits between Memory Retrieval and Reasoning Engine.
    Scores each retrieved item across multiple dimensions and
    rejects items that are semantically unrelated to the query.

    Pipeline:
        Query → Embedding → Memory Retrieval
            → RelevanceFilter.score_and_filter()
                → Reasoning Engine
    """

    def __init__(self, context_analyzer: Optional[ContextAnalyzer] = None,
                 scorer: Optional[RelevanceScorer] = None):
        self._analyzer = context_analyzer or ContextAnalyzer()
        self._scorer = scorer or RelevanceScorer(self._analyzer)

    def filter(self, query: str, items: List[Any],
               intent: RelevanceIntent = RelevanceIntent.UNKNOWN,
               context: Optional[Dict] = None) -> RelevantKnowledgeResult:
        """Score and filter retrieved items.

        Args:
            query: The original user query.
            items: Retrieved memory/knowledge items.
            intent: Pre-classified intent if available.
            context: Optional conversation or user context.

        Returns:
            RelevantKnowledgeResult with selected and rejected items.
        """
        start = time.time()

        query_signals = self._analyzer.get_relevance_signals(query)
        q_intent = query_signals.get("intent", RelevanceIntent.UNKNOWN)

        selected: List[Any] = []
        rejected: List[RejectedItem] = []
        scores: Dict[str, RelevanceScore] = {}

        for item in items:
            item_id = getattr(item, 'id', str(id(item)))
            content = getattr(item, 'content', '') or ''
            source = getattr(item, 'source', '') or ''
            item_conf = safe_confidence(getattr(item, 'confidence', 0.5))

            score = self._scorer.score(
                item=item,
                query=query,
                query_signals=query_signals,
                intent=q_intent,
            )
            scores[item_id] = score
            final = score.final

            if final >= _REJECTION_THRESHOLD:
                selected.append(item)
            else:
                reason = self._compute_rejection_reason(
                    score, content, q_intent, query_signals)
                rejected.append(RejectedItem(
                    item_id=item_id,
                    content=content,
                    source=source,
                    reason=reason,
                    confidence=item_conf,
                    score=score,
                ))

        elapsed = time.time() - start
        total = len(items)
        noise_ratio = len(rejected) / max(total, 1)
        avg_rel = (
            sum(s.final for s in scores.values()) / max(len(scores), 1)
            if scores else 0.0
        )

        explanation = self._build_explanation(
            q_intent, query_signals.get("topic", ""), selected, rejected,
        )

        result = RelevantKnowledgeResult(
            selected_items=selected,
            rejected_items=rejected,
            relevance_scores=scores,
            query_intent=q_intent,
            query_topic=query_signals.get("topic", ""),
            noise_ratio=noise_ratio,
            avg_relevance=avg_rel,
            explanation=explanation,
        )

        log.debug(
            f"RelevanceFilter: intent={q_intent.value}, "
            f"topic={query_signals.get('topic', '')}, "
            f"selected={len(selected)}/{total}, "
            f"noise_ratio={noise_ratio:.2f}, "
            f"avg_relevance={avg_rel:.2f}, "
            f"elapsed={elapsed*1000:.1f}ms"
        )

        return result

    def _compute_rejection_reason(self, score: RelevanceScore,
                                   content: str,
                                   intent: RelevanceIntent,
                                   signals: Dict) -> str:
        """Determine why an item was rejected."""
        reasons = []
        if score.semantic_similarity < 0.2:
            reasons.append("semantic_mismatch")
        if score.intent_match < 0.2:
            reasons.append("intent_mismatch")
        if score.topic_alignment < 0.2:
            reasons.append("topic_mismatch")
        if score.noise_penalty > 0.3:
            reasons.append("noise_pattern_detected")
        if score.source_quality < 0.3:
            reasons.append("low_source_quality")
        if score.contextual_fit < 0.2:
            reasons.append("contextual_mismatch")

        if not reasons:
            reasons.append("low_overall_relevance")

        return "; ".join(reasons)

    def _build_explanation(self, intent: RelevanceIntent, topic: str,
                            selected: List, rejected: List) -> str:
        """Build human-readable explanation of filter decisions."""
        parts = []
        if intent != RelevanceIntent.UNKNOWN:
            parts.append(f"query intent classified as {intent.value}")
        if topic:
            parts.append(f"topic domain: {topic}")
        if selected:
            parts.append(f"{len(selected)} items selected")
        if rejected:
            parts.append(f"{len(rejected)} items rejected as irrelevant")
        return " | ".join(parts) if parts else "no filter decisions"
