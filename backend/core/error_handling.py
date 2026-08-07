from __future__ import annotations

import json
import logging
import os
import threading
import time
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

log = logging.getLogger("aeon")

_TELEMETRY_LEVEL = os.environ.get("AEON_TELEMETRY_LEVEL", "full")  # full | reduced | minimal


@dataclass
class StructuredError:
    code: str
    message: str
    detail: str = ""
    category: str = "internal"
    component: str = "unknown"
    trace: List[str] = field(default_factory=list)
    timestamp: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "error": {
                "code": self.code,
                "message": self.message,
                "detail": self.detail,
                "category": self.category,
                "component": self.component,
                "timestamp": self.timestamp or time.time(),
            }
        }


ERROR_CATEGORIES = {
    "auth": ("AUTH_ERR", "Authentication failed"),
    "rate_limit": ("RATE_LIMIT", "Too many requests"),
    "validation": ("VALIDATION_ERR", "Invalid input"),
    "not_found": ("NOT_FOUND", "Resource not found"),
    "embedding": ("EMBEDDING_ERR", "Embedding failed"),
    "pipeline": ("PIPELINE_ERR", "Processing pipeline failed"),
    "memory": ("MEMORY_ERR", "Memory operation failed"),
    "persistence": ("PERSIST_ERR", "Persistence failed"),
    "internal": ("INTERNAL_ERR", "Internal server error"),
}


def make_error(
    category: str = "internal",
    message: str = "",
    detail: str = "",
    component: str = "unknown",
    exc_info: Optional[BaseException] = None,
) -> StructuredError:
    code, default_msg = ERROR_CATEGORIES.get(category, ("UNKNOWN_ERR", "Unknown error"))
    err = StructuredError(
        code=code,
        message=message or default_msg,
        detail=detail,
        category=category,
        component=component,
        timestamp=time.time(),
    )
    if exc_info:
        err.trace = traceback.format_exception_only(type(exc_info), exc_info)
        log.error("[%s] %s: %s | %s", code, component, message or default_msg, exc_info)
    else:
        log.warning("[%s] %s: %s", code, component, message or default_msg)
    return err


# ── Performance metrics ──

@dataclass
class RequestMetrics:
    path: str
    method: str
    status_code: int
    duration_ms: float
    timestamp: float = 0.0


class MetricsCollector:
    """Thread-safe metrics collector with pre-computed cached stats."""

    _STATS_CACHE_TTL = 5.0   # seconds
    _PERSIST_INTERVAL = 60.0 # seconds
    _PERSIST_PATH = Path(__file__).resolve().parent.parent / "data" / "telemetry_cache.json"

    def __init__(self, max_size: int = 1000):
        self.max_size = max_size
        self._lock = threading.Lock()
        self.requests: List[RequestMetrics] = []
        self.cache_hits = 0
        self.cache_misses = 0
        self.reset_hits = 0
        self.embedding_count = 0
        self.embedding_total_ms = 0.0

        self._cached_stats: Optional[Dict[str, Any]] = None
        self._cache_ts: float = 0.0
        self._last_persist_ts: float = 0.0

        self._load_persisted()

    # ── Recording (thread-safe) ──

    def record_request(self, path: str, method: str, status: int, duration_ms: float):
        if _TELEMETRY_LEVEL == "minimal":
            return
        with self._lock:
            self.requests.append(RequestMetrics(
                path=path, method=method, status_code=status,
                duration_ms=duration_ms, timestamp=time.time(),
            ))
            if len(self.requests) > self.max_size:
                self.requests = self.requests[-self.max_size // 2:]
            self._cached_stats = None

    def record_cache(self, hit: bool):
        with self._lock:
            if hit:
                self.cache_hits += 1
            else:
                self.cache_misses += 1
            self._cached_stats = None

    def record_embedding(self, duration_ms: float):
        if _TELEMETRY_LEVEL == "minimal":
            return
        with self._lock:
            self.embedding_count += 1
            self.embedding_total_ms += duration_ms
            self._cached_stats = None

    def record_reset(self):
        with self._lock:
            self.reset_hits += 1
            self._cached_stats = None

    # ── Stats (cached, computed every 5s max) ──

    def get_stats(self) -> Dict[str, Any]:
        now = time.time()
        with self._lock:
            if self._cached_stats and (now - self._cache_ts) < self._STATS_CACHE_TTL:
                return self._cached_stats
            stats = self._compute_stats()
            self._cached_stats = stats
            self._cache_ts = now
            self._maybe_persist(now)
            return stats

    def _compute_stats(self) -> Dict[str, Any]:
        n = len(self.requests)
        if n == 0:
            return {"total_requests": 0, "telemetry_level": _TELEMETRY_LEVEL}
        durations = [r.duration_ms for r in self.requests]
        sorted_dur = sorted(durations)
        by_path: Dict[str, List[float]] = {}
        for r in self.requests:
            by_path.setdefault(r.path, []).append(r.duration_ms)
        cache_total = self.cache_hits + self.cache_misses
        return {
            "total_requests": n,
            "avg_duration_ms": round(sum(durations) / n, 2),
            "max_duration_ms": round(sorted_dur[-1], 2),
            "p95_duration_ms": round(sorted_dur[int(n * 0.95)], 2) if n > 1 else 0,
            "p99_duration_ms": round(sorted_dur[int(n * 0.99)], 2) if n > 1 else 0,
            "status_codes": {
                str(code): sum(1 for r in self.requests if r.status_code == code)
                for code in set(r.status_code for r in self.requests)
            },
            "slowest_paths": sorted(
                [(p, round(sum(d) / len(d), 1), len(d)) for p, d in by_path.items()],
                key=lambda x: x[1], reverse=True,
            )[:5],
            "cache": {
                "hits": self.cache_hits,
                "misses": self.cache_misses,
                "hit_rate": round(self.cache_hits / max(cache_total, 1), 3),
                "total": cache_total,
            },
            "embedding": {
                "count": self.embedding_count,
                "avg_ms": round(self.embedding_total_ms / max(self.embedding_count, 1), 2),
                "total_ms": round(self.embedding_total_ms, 2),
            },
            "reset_count": self.reset_hits,
            "telemetry_level": _TELEMETRY_LEVEL,
        }

    # ── Persistence ──

    def _maybe_persist(self, now: float):
        if (now - self._last_persist_ts) < self._PERSIST_INTERVAL:
            return
        self._last_persist_ts = now
        try:
            self._PERSIST_PATH.parent.mkdir(parents=True, exist_ok=True)
            snapshot = {
                "cache_hits": self.cache_hits,
                "cache_misses": self.cache_misses,
                "reset_hits": self.reset_hits,
                "embedding_count": self.embedding_count,
                "embedding_total_ms": self.embedding_total_ms,
                "persisted_at": now,
            }
            self._PERSIST_PATH.write_text(json.dumps(snapshot, indent=0))
        except Exception:
            pass

    def _load_persisted(self):
        try:
            if self._PERSIST_PATH.exists():
                data = json.loads(self._PERSIST_PATH.read_text())
                self.cache_hits = data.get("cache_hits", 0)
                self.cache_misses = data.get("cache_misses", 0)
                self.reset_hits = data.get("reset_hits", 0)
                self.embedding_count = data.get("embedding_count", 0)
                self.embedding_total_ms = data.get("embedding_total_ms", 0.0)
        except Exception:
            pass


metrics_collector = MetricsCollector()
