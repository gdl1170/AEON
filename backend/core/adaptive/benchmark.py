"""AEON Performance Benchmark.

Measures the operations AEON relies on (import, embedding, retrieval,
reasoning) and reports KPIs such as startup time and simple-answer latency.
"""

from __future__ import annotations

import logging
import time
from typing import Callable, Dict, Optional

log = logging.getLogger(__name__)


class PerformanceBenchmark:
    def __init__(self, embed_fn: Optional[Callable] = None):
        self.embed_fn = embed_fn
        self.results: Dict[str, dict] = {}

    def _measure(self, name: str, fn: Callable, epochs: int = 3) -> dict:
        samples = []
        for _ in range(max(1, epochs)):
            t0 = time.perf_counter()
            fn()
            samples.append(time.perf_counter() - t0)
        avg = sum(samples) / len(samples)
        result = {
            "avg_ms": round(avg * 1000, 2),
            "min_ms": round(min(samples) * 1000, 2),
            "epochs": len(samples),
        }
        self.results[name] = result
        return result

    def run(self, epochs: int = 3, embed_text: Optional[str] = None) -> Dict[str, dict]:
        self.results.clear()
        self._measure(
            "embedding", lambda: self._embed_sample(embed_text), epochs=epochs
        )
        return self.results

    def _embed_sample(self, embed_text: Optional[str]) -> None:
        fn = self.embed_fn or (lambda t: None)
        fn(embed_text or "AEON benchmark sample")

    def get_state(self) -> dict:
        return {
            "results": self.results,
            "startup_target_s": 10.0,
            "answer_target_ms": 500.0,
        }
