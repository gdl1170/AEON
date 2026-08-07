from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

from aeon_core.core import AeonCore


class Pipeline:
    def __init__(self, core: AeonCore) -> None:
        self._core = core
        self._benchmarks: List[dict] = []

    def run(self, texts: List[str]) -> List[dict]:
        results = []
        for text in texts:
            start = time.time()
            processed = self._core.process_text(text)
            elapsed = time.time() - start
            self._benchmarks.append({
                "text": text[:50],
                "duration_ms": round(elapsed * 1000, 2),
                "objects_created": len(processed),
            })
            results.append(processed)
        return results

    def benchmark(self, texts: List[str]) -> dict:
        self._benchmarks.clear()
        total_start = time.time()
        self.run(texts)
        total_time = time.time() - total_start
        times = [b["duration_ms"] for b in self._benchmarks]
        return {
            "total_time_ms": round(total_time * 1000, 2),
            "avg_time_ms": round(sum(times) / len(times), 2) if times else 0,
            "max_time_ms": max(times) if times else 0,
            "min_time_ms": min(times) if times else 0,
            "runs": len(times),
            "details": self._benchmarks,
        }

    def clear(self) -> None:
        self._benchmarks.clear()
