from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import numpy as np

from core.error_handling import log_silent_error
from core.utils import safe_confidence

log = logging.getLogger("aeon")


@dataclass
class LearningEvent:
    query: str
    confidence: float
    response_mode: str
    timestamp: float
    memory_items_used: int = 0
    knowledge_gaps: List[str] = field(default_factory=list)
    follow_up_needed: bool = False
    learning_priority: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "query": self.query[:100],
            "confidence": round(self.confidence, 4),
            "response_mode": self.response_mode,
            "timestamp": self.timestamp,
            "memory_items_used": self.memory_items_used,
            "knowledge_gaps": self.knowledge_gaps,
            "follow_up_needed": self.follow_up_needed,
            "learning_priority": round(self.learning_priority, 4),
        }


class AutoLearningEngine:
    """Self-improvement feedback loop.

    After each interaction:
    1. Analyzes confidence level
    2. Identifies knowledge gaps
    3. Prioritizes learning needs
    4. Generates internal learning questions
    5. Triggers memory consolidation when appropriate
    """

    def __init__(
        self,
        memory: Optional[Any] = None,
        curiosity_engine: Optional[Any] = None,
        thought_engine: Optional[Any] = None,
        event_bus: Optional[Any] = None,
    ):
        self._memory = memory
        self._curiosity = curiosity_engine
        self._thought_engine = thought_engine
        self._event_bus = event_bus
        self._recent_events: List[LearningEvent] = []
        self._max_events = 100

    def analyze_and_learn(
        self,
        query: str,
        query_embedding: np.ndarray,
        confidence: float,
        response_mode: str,
        memory_items: Optional[List[Any]] = None,
        knowledge_gaps: Optional[List[str]] = None,
        concepts: Optional[List[str]] = None,
    ) -> LearningEvent:
        event = LearningEvent(
            query=query,
            confidence=confidence,
            response_mode=response_mode,
            timestamp=time.time(),
            memory_items_used=len(memory_items) if memory_items else 0,
            knowledge_gaps=knowledge_gaps or [],
        )

        event.learning_priority = self._compute_priority(
            confidence, response_mode, event.knowledge_gaps
        )
        event.follow_up_needed = event.learning_priority > 0.5

        self._record_event(event)

        if event.follow_up_needed:
            self._trigger_learning(query, query_embedding, concepts, event)

        if confidence < 0.3 and memory_items:
            self._consolidate_weak_items(memory_items)

        self._publish_learning_event(event)

        return event

    def _compute_priority(
        self, confidence: float, mode: str, gaps: List[str]
    ) -> float:
        conf_priority = max(0.0, 1.0 - confidence) * 0.5

        mode_priorities = {
            "no_knowledge": 1.0,
            "exploratory": 0.8,
            "low_confidence": 0.6,
            "medium_confidence": 0.3,
            "high_confidence": 0.0,
        }
        mode_priority = mode_priorities.get(mode, 0.5) * 0.3

        gap_priority = min(len(gaps) / 5.0, 1.0) * 0.2

        return float(np.clip(conf_priority + mode_priority + gap_priority, 0.0, 1.0))

    def _trigger_learning(
        self,
        query: str,
        embedding: np.ndarray,
        concepts: Optional[List[str]],
        event: LearningEvent,
    ) -> None:
        if self._curiosity is not None:
            try:
                self._curiosity.identify_knowledge_gaps(embedding, query)
            except Exception as e:
                log.debug(f"Curiosity engine failed: {e}", exc_info=True)

        if self._thought_engine is not None:
            try:
                self._thought_engine.generate_thought(
                    content=f"Learning opportunity: {query[:200]}",
                    category="learning",
                    confidence=0.5,
                )
            except Exception as e:
                log.debug(f"Thought engine failed: {e}", exc_info=True)

    def _consolidate_weak_items(self, memory_items: List[Any]) -> None:
        if self._memory is None:
            return

        for item in memory_items[:3]:
            conf = safe_confidence(getattr(item, 'confidence', 0.5))
            if conf < 0.4 and not getattr(item, 'verified', False):
                try:
                    item.confidence = min(conf + 0.05, 0.95)
                    log.debug(f"Boosted confidence for weak item: {item.id}")
                except Exception as exc:
                    log_silent_error("auto_learning", "internal", exc=exc)

    def _record_event(self, event: LearningEvent) -> None:
        self._recent_events.append(event)
        if len(self._recent_events) > self._max_events:
            self._recent_events = self._recent_events[-self._max_events:]

    def _publish_learning_event(self, event: LearningEvent) -> None:
        if self._event_bus is None:
            return
        try:
            self._event_bus.publish("cognitive.learned", event.to_dict())
        except Exception as e:
            log.debug(f"Failed to publish learning event: {e}", exc_info=True)

    def get_learning_stats(self) -> Dict[str, Any]:
        if not self._recent_events:
            return {"total_events": 0, "avg_confidence": 0.0, "avg_priority": 0.0}

        confidences = [e.confidence for e in self._recent_events]
        priorities = [e.learning_priority for e in self._recent_events]
        high_priority = sum(1 for p in priorities if p > 0.5)

        return {
            "total_events": len(self._recent_events),
            "avg_confidence": float(np.mean(confidences)),
            "avg_priority": float(np.mean(priorities)),
            "high_priority_count": high_priority,
            "follow_ups_needed": sum(1 for e in self._recent_events if e.follow_up_needed),
            "unique_gaps": list(set(
                gap for e in self._recent_events for gap in e.knowledge_gaps
            ))[:10],
        }
