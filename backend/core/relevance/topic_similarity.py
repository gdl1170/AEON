from __future__ import annotations

import logging
from typing import Callable, List, Optional

import numpy as np

log = logging.getLogger("aeon")


class TopicSimilarity:
    def __init__(self, embed_fn: Optional[Callable] = None):
        self._embed_fn = embed_fn

    def compute(self, query: str, document_text: str) -> float:
        if not self._embed_fn or not query or not document_text:
            return 0.0
        try:
            q_emb = self._embed_fn(query)
            d_emb = self._embed_fn(document_text[:2000])
            return self._cosine_similarity(q_emb, d_emb)
        except Exception as e:
            log.debug(f"topic similarity error: {e}", exc_info=True)
            return 0.0

    def _cosine_similarity(self, a: np.ndarray, b: np.ndarray) -> float:
        norm_a = np.linalg.norm(a)
        norm_b = np.linalg.norm(b)
        if norm_a < 1e-8 or norm_b < 1e-8:
            return 0.0
        return float(np.dot(a, b) / (norm_a * norm_b))

    def batch_compute(self, query: str, documents: List[str]) -> List[float]:
        return [self.compute(query, doc) for doc in documents]
