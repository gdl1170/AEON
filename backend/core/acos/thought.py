"""Thought Generation Engine.

Separates internal thought (connections, hypotheses, inferences,
explanations) from response generation (language, format, clarity). The
response pipeline consumes the internal thought and renders it.
"""

from __future__ import annotations

import logging
import time
import uuid
from typing import Any, Dict, List, Optional

from core.error_handling import log_silent_error

log = logging.getLogger(__name__)


class ThoughtGenerationEngine:
    def __init__(self, hypothesis_fn=None):
        self.hypothesis_fn = hypothesis_fn
        self.thoughts: List[Dict[str, Any]] = []
        self.max_thoughts = 50

    def generate_internal(
        self, query: str, concepts: List[str],
        evidence: List[Dict[str, Any]],
        relations: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        thought_id = str(uuid.uuid4())[:8]
        connections = []
        for concept in concepts:
            related = [
                rel for rel in (relations or [])
                if rel.get("source") == concept or rel.get("target") == concept
            ]
            if related:
                connections.append(
                    {
                        "concept": concept,
                        "linked": [
                            rel.get("target") if rel.get("source") == concept
                            else rel.get("source")
                            for rel in related[:4]
                        ],
                    }
                )
        hypotheses = []
        if self.hypothesis_fn is not None and concepts:
            try:
                hypothesis = self.hypothesis_fn(concepts[0])
                if hypothesis:
                    hypotheses.append(
                        {"content": getattr(hypothesis, "content", str(hypothesis))}
                    )
            except Exception as exc:
                log_silent_error("thought", "internal", exc=exc)
        inferences = self._draw_inferences(evidence, concepts)
        explanations = self._build_explanations(query, evidence, concepts)

        thought = {
            "id": thought_id,
            "query": query,
            "connections": connections,
            "hypotheses": hypotheses,
            "inferences": inferences,
            "explanations": explanations,
            "time": time.time(),
        }
        self.thoughts.append(thought)
        if len(self.thoughts) > self.max_thoughts:
            self.thoughts = self.thoughts[-self.max_thoughts:]
        return thought

    def _draw_inferences(self, evidence: List[Dict[str, Any]],
                         concepts: List[str]) -> List[str]:
        if not evidence:
            return []
        sources = [
            e.get("source", "memory")
            for e in evidence[:3]
            if e.get("content")
        ]
        if not sources:
            return []
        return [
            f"{concepts[0] if concepts else 'topic'} supported by "
            f"{len(sources)} knowledge source(s)"
        ]

    def _build_explanations(self, query: str, evidence: List[Dict[str, Any]],
                            concepts: List[str]) -> List[str]:
        if not evidence:
            return []
        top = evidence[0].get("content", "")[:120]
        return [f"Most relevant knowledge: {top}..."]

    def generate_response(self, internal_thought: Dict[str, Any],
                          answer: str, confidence: float,
                          limitations: List[str]) -> Dict[str, Any]:
        return {
            "thought_id": internal_thought.get("id"),
            "text": answer,
            "confidence": round(float(confidence), 4),
            "limitations": list(limitations),
            "clarity": self._clarity_score(answer),
            "language": "it",
        }

    def _clarity_score(self, text: str) -> float:
        if not text:
            return 0.0
        sentences = [s for s in text.replace("?", ".").replace("!", ".").split(".") if s.strip()]
        if not sentences:
            return 0.5
        avg_len = sum(len(s.split()) for s in sentences) / len(sentences)
        if avg_len <= 0:
            return 0.5
        return round(max(0.0, min(1.0, 1.0 / (1.0 + abs(avg_len - 15) / 15))), 3)

    def get_state(self) -> dict:
        return {
            "thought_count": len(self.thoughts),
            "recent": self.thoughts[-5:],
        }
