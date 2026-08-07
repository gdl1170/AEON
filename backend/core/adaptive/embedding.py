"""Adaptive embedding strategies.

Provides three representations:
- ``full``    : sentence-transformer dense embeddings (best quality)
- ``medium``  : full embeddings projected to a smaller fixed dimension
- ``legacy``  : deterministic hashing fallback that needs no models or network

``project_embedding`` converts between representations so the same concept
keeps a comparable vector across runtime profile switches.
"""

from __future__ import annotations

import hashlib
import math
from typing import List, Optional, Sequence, Union

LEGACY_DIM = 256


def hash_embed(text: str, dim: int = LEGACY_DIM) -> List[float]:
    """Deterministic, model-free embedding for the legacy/offline profile."""
    tokens = (text or "").lower().split()
    vector = [0.0] * dim
    for token in tokens:
        digest = hashlib.blake2b(token.encode("utf-8", "replace"), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "little") % dim
        sign = 1.0 if digest[4] % 2 == 0 else -1.0
        vector[idx] += sign
    norm = math.sqrt(sum(v * v for v in vector)) or 1.0
    return [v / norm for v in vector]


def project_embedding(emb: Sequence[float], target_dim: int) -> List[float]:
    """Resize an embedding to ``target_dim`` (truncate or zero-pad), then L2 normalize."""
    src = list(emb)
    if target_dim == len(src):
        norm = math.sqrt(sum(v * v for v in src)) or 1.0
        return [v / norm for v in src]
    if target_dim < len(src):
        out = src[:target_dim]
    else:
        out = src + [0.0] * (target_dim - len(src))
    norm = math.sqrt(sum(v * v for v in out)) or 1.0
    return [v / norm for v in out]


class LegacyEmbeddingFallback:
    """No-model embedding: never downloads, never needs network or torch."""

    dim = LEGACY_DIM

    def __init__(self, dim: int = LEGACY_DIM):
        self.dim = dim

    def encode(self, texts: Union[str, Sequence[str]]) -> List[List[float]]:
        single = isinstance(texts, str)
        items = [texts] if single else list(texts)
        result = [hash_embed(t, self.dim) for t in items]
        return result[0] if single else result


class AdaptiveEmbedding:
    """Runtime switchable embedding facade used by the performance engine."""

    def __init__(self, mode: str = "auto", dim: int = 384):
        self.mode = mode
        self.dim = dim
        self._full = None

    def _resolve_mode(self) -> str:
        mode = self.mode
        if mode == "auto":
            if self._full_available():
                mode = "full"
            else:
                mode = "legacy"
        return mode

    def _full_available(self) -> bool:
        try:
            from core.cognitive_engine import _SENTENCE_MODEL, _model_loadable

            return bool(_SENTENCE_MODEL) or _model_loadable()
        except Exception:
            return False

    def _get_full(self):
        if self._full is None:
            from core.cognitive_engine import _get_sentence_model

            self._full = _get_sentence_model()
        return self._full

    def encode(self, texts: Union[str, Sequence[str]]) -> List[List[float]]:
        single = isinstance(texts, str)
        items = [texts] if single else list(texts)
        mode = self._resolve_mode()
        if mode == "legacy":
            result = [hash_embed(t, self.dim) for t in items]
        else:
            model = self._get_full()
            if model is None:
                result = [hash_embed(t, self.dim) for t in items]
            else:
                encoded = model.encode(items, convert_to_numpy=False, normalize_embeddings=True)
                result = [
                    [float(v) for v in emb] for emb in encoded
                ] if encoded is not None else [hash_embed(t, self.dim) for t in items]
        if self.dim and mode != "legacy":
            result = [project_embedding(emb, self.dim) for emb in result]
        return result[0] if single else result

    def to_dict(self) -> dict:
        return {
            "mode": self.mode,
            "resolved_mode": self._resolve_mode(),
            "dim": self.dim,
            "full_available": self._full_available(),
        }
