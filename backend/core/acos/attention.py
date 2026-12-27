"""Global Cognitive Attention.

Pipeline: input -> concept analysis -> relevant knowledge activation ->
noise inhibition -> thought construction. Ensures answers are built from
deliberate cognitive context rather than random memory fragments.
"""

from __future__ import annotations

import logging
import time
from typing import Any, Dict, List

import numpy as np

from core.error_handling import log_silent_error

log = logging.getLogger(__name__)

_DEFAULT_STOPWORDS = {
    "il", "lo", "la", "i", "gli", "le", "un", "uno", "una", "e", "ed", "di",
    "a", "da", "in", "con", "su", "per", "tra", "fra", "che", "come", "dove",
    "quando", "perché", "cosa", "quale", "qual", "al", "della", "dello",
    "nel", "nella", "what", "which", "where", "when", "how", "why", "the",
    "is", "are", "was", "of", "to", "and", "or", "for", "on", "with", "in",
}


class GlobalCognitiveAttention:
    def __init__(self, embed_fn=None, retrieval_fn=None, concept_fn=None):
        self.embed_fn = embed_fn or (lambda t: np.zeros(64))
        self.retrieval_fn = retrieval_fn
        self.concept_fn = concept_fn
        self.salience_threshold = 0.30
        self.noise_threshold = 0.25
        self._last = None
        self.stats = {"processed": 0, "inhibited": 0, "activated": 0}

    def set_thresholds(self, salience: float, noise: float) -> None:
        self.salience_threshold = max(0.0, min(1.0, salience))
        self.noise_threshold = max(0.0, min(1.0, noise))

    def extract_concepts(self, text: str) -> List[str]:
        tokens = []
        for raw in (text or "").lower().split():
            token = raw.strip(".,!?;:'\"()[]{}<>")
            if token and token not in _DEFAULT_STOPWORDS:
                tokens.append(token)
        seen, ordered = set(), []
        for token in tokens:
            if token not in seen:
                seen.add(token)
                ordered.append(token)
        return ordered[:8]

    def activate_knowledge(
        self, query_embedding: np.ndarray, top_k: int = 5
    ) -> List[Dict[str, Any]]:
        if self.retrieval_fn is None:
            return []
        try:
            items = self.retrieval_fn(query_embedding, top_k)
        except Exception:
            log.exception("attention retrieval failed")
            return []
        activated = []
        for item in items:
            score = float(getattr(item, "confidence", 0.5))
            activated.append(
                {
                    "item_id": getattr(item, "id", ""),
                    "content": getattr(item, "content", ""),
                    "confidence": score,
                    "source": getattr(item, "source", "memory"),
                    "verified": bool(getattr(item, "verified", False)),
                }
            )
        return activated

    def inhibit_noise(
        self, activated: List[Dict[str, Any]], query_embedding: np.ndarray
    ) -> List[Dict[str, Any]]:
        kept, inhibited = [], 0
        for entry in activated:
            if entry.get("confidence", 0.0) < self.noise_threshold:
                inhibited += 1
                continue
            kept.append(entry)
        self.stats["inhibited"] += inhibited
        return kept

    def construct_thought(self, query: str, concepts: List[str],
                          knowledge: List[Dict[str, Any]]) -> Dict[str, Any]:
        draft = {
            "query": query,
            "concepts": concepts,
            "knowledge_pieces": len(knowledge),
            "salience": round(
                sum(k.get("confidence", 0.0) for k in knowledge)
                / max(1, len(knowledge)), 4
            ),
        }
        self._last = draft
        return draft

    def process(self, query: str, query_embedding: np.ndarray,
                top_k: int = 5) -> Dict[str, Any]:
        t0 = time.time()
        concepts = self.extract_concepts(query)
        if self.concept_fn is not None:
            try:
                formed = self.concept_fn(query_embedding)
                if formed:
                    concepts = concepts[:4] + formed[:4]
            except Exception as exc:
                log_silent_error("attention", "internal", exc=exc)
        knowledge = self.activate_knowledge(query_embedding, top_k)
        self.stats["activated"] += len(knowledge)
        filtered = self.inhibit_noise(knowledge, query_embedding)
        thought = self.construct_thought(query, concepts, filtered)
        self.stats["processed"] += 1
        return {
            "concepts": concepts,
            "activated_knowledge": filtered,
            "thought": thought,
            "duration_ms": round((time.time() - t0) * 1000, 2),
        }

    def get_state(self) -> dict:
        return {
            "salience_threshold": self.salience_threshold,
            "noise_threshold": self.noise_threshold,
            "stats": dict(self.stats),
            "last": self._last,
        }
