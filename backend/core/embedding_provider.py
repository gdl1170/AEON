from __future__ import annotations

from typing import Any, Callable, Optional

import numpy as np


class EmbeddingProvider:
    """Abstract embedding provider so the cognitive cycle does not depend on
    the heavyweight CognitiveEngine. The real app binds it to
    `engine.embed_text`; tests bind a deterministic function."""

    def __init__(self, embed_fn: Optional[Callable[[str], Any]] = None):
        self.embed_fn = embed_fn

    def encode(self, text: str) -> Any:
        if self.embed_fn is None:
            return np.array([], dtype=float)
        vec = self.embed_fn(text)
        return np.asarray(vec, dtype=float).reshape(-1)

    @property
    def available(self) -> bool:
        return self.embed_fn is not None


class CallableEmbeddingProvider(EmbeddingProvider):
    """Thin wrapper around a plain callable (the existing embed_text)."""
