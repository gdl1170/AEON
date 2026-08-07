"""Cognitive Cache.

A TTL-aware LRU cache used for repeated embeddings, retrievals and
processed answers. Sizing follows the active runtime profile.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import OrderedDict
from typing import Any, Optional

log = logging.getLogger(__name__)


class CognitiveCache:
    def __init__(self, max_items: int = 100, ttl_seconds: float = 2.0):
        self.max_items = max(1, max_items)
        self.ttl_seconds = max(0.0, ttl_seconds)
        self._store: OrderedDict[str, tuple] = OrderedDict()
        self._lock = threading.Lock()
        self._hits = 0
        self._misses = 0

    def resize(self, max_items: Optional[int] = None, ttl_seconds: Optional[float] = None) -> None:
        if max_items is not None:
            self.max_items = max(1, max_items)
        if ttl_seconds is not None:
            self.ttl_seconds = max(0.0, ttl_seconds)

    def get(self, key: str) -> Any:
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                self._misses += 1
                return None
            value, expires = entry
            if expires and expires < time.time():
                self._store.pop(key, None)
                self._misses += 1
                return None
            self._store.move_to_end(key)
            self._hits += 1
            return value

    def set(self, key: str, value: Any) -> None:
        with self._lock:
            expires = time.time() + self.ttl_seconds if self.ttl_seconds else 0.0
            self._store[key] = (value, expires)
            self._store.move_to_end(key)
            while len(self._store) > self.max_items:
                self._store.popitem(last=False)

    def delete(self, key: str) -> None:
        with self._lock:
            self._store.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._store.clear()

    def get_state(self) -> dict:
        with self._lock:
            return {
                "size": len(self._store),
                "max_items": self.max_items,
                "ttl_seconds": self.ttl_seconds,
                "hits": self._hits,
                "misses": self._misses,
                "hit_rate": round(
                    self._hits / (self._hits + self._misses), 4
                ) if (self._hits + self._misses) else 0.0,
            }
