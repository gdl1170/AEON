"""Per-request scope: the cache, the counters and the degradation ledger.

Everything here lives for exactly one request. Nothing is module-level state,
nothing survives the request, and two concurrent requests never see each
other's entries — that is the whole point. The previous arrangement had a
*global* 10-slot retrieval cache inside ``EvolutionaryMemory`` whose hits were
invisible, so "how many times did this request actually retrieve?" could not
be answered from the outside.

Two rules the implementation enforces:

1. **Semantic identity, not call-site identity.** A cached entry is reused
   only when the thing that determines the result is the same: for retrieval
   the query vector, ``top_k`` and the store's membership signature; for
   simulation the scenario and every parameter that can change the outcome.
   Two calls that merely look alike are two executions.
2. **Attribution.** Every call records who made it, so a hit can be traced to
   the component that avoided the work, and a miss to the one that paid for it.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import threading
import time
import uuid
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple


def _hash_embedding(embedding: Any) -> str:
    """Mirror ``EvolutionaryMemory.retrieve``'s rounding so the keys agree."""
    try:
        import numpy as np

        arr = np.asarray(embedding, dtype=float)
        quantized = np.round(arr * 10).astype(np.int32)
        return hashlib.md5(quantized.tobytes()).hexdigest()[:16]
    except Exception:
        return hashlib.md5(repr(embedding).encode("utf-8", "replace")).hexdigest()[:16]


def _freeze(params: Dict[str, Any]) -> str:
    """A stable, order-independent fingerprint for simulation parameters."""
    try:
        return json.dumps(params, sort_keys=True, default=str, ensure_ascii=False)
    except Exception:
        return repr(sorted(params.items(), key=lambda kv: kv[0]))


@dataclass
class OperationStats:
    """Calls, real executions, reuse and time for one logical operation."""

    calls: int = 0
    executions: int = 0
    cache_hits: int = 0
    total_latency_ms: float = 0.0
    by_caller: Dict[str, int] = field(default_factory=dict)
    hits_by_caller: Dict[str, int] = field(default_factory=dict)

    def snapshot(self) -> Dict[str, Any]:
        return {
            "calls_total": self.calls,
            "executions": self.executions,
            "cache_hits": self.cache_hits,
            "total_latency_ms": round(self.total_latency_ms, 3),
            "by_caller": dict(self.by_caller),
            "hits_by_caller": dict(self.hits_by_caller),
        }


class RequestContext:
    """Request-scoped cache, metrics and degradation ledger."""

    def __init__(self, request_id: Optional[str] = None) -> None:
        self.request_id = request_id or uuid.uuid4().hex
        self.started_at = time.monotonic()
        self._lock = threading.RLock()
        self._cache: Dict[Tuple[Any, ...], Any] = {}
        self._ops: Dict[str, OperationStats] = {}
        self.degradations: List[Dict[str, Any]] = []
        self.phase_outcomes: Dict[str, str] = {}
        self.phase_durations_ms: Dict[str, float] = {}
        self._counters: Dict[str, int] = {}

    # ── counters ─────────────────────────────────────────────────────────

    def count(self, name: str, amount: int = 1) -> None:
        with self._lock:
            self._counters[name] = self._counters.get(name, 0) + amount

    def counter(self, name: str) -> int:
        return self._counters.get(name, 0)

    def _op(self, op: str) -> OperationStats:
        return self._ops.setdefault(op, OperationStats())

    # ── generic memo ─────────────────────────────────────────────────────

    def memo(self, op: str, key: Tuple[Any, ...], caller: str,
             producer: Callable[[], Any]) -> Any:
        """Return the cached value for ``key`` or pay for it once.

        The producer is never called twice for the same key inside one
        request, even when an intermediate layer evicted its own cache entry.
        Not single-flight: two threads that miss the same key at the same
        instant can both produce; the guarantee is per sequential caller,
        which is what the duplicate call sites are.
        """
        with self._lock:
            stats = self._op(op)
            stats.calls += 1
            stats.by_caller[caller] = stats.by_caller.get(caller, 0) + 1
            if key in self._cache:
                stats.cache_hits += 1
                stats.hits_by_caller[caller] = stats.hits_by_caller.get(caller, 0) + 1
                return self._cache[key]

        started = time.perf_counter()
        try:
            value = producer()
        finally:
            elapsed = (time.perf_counter() - started) * 1000.0
            with self._lock:
                self._op(op).total_latency_ms += elapsed
                self._op(op).executions += 1
        with self._lock:
            self._cache[key] = value
        return value

    # ── retrieval ────────────────────────────────────────────────────────

    def retrieve(self, caller: str, embedding: Any, top_k: int,
                 producer: Callable[[], List[Any]],
                 store: Any = None) -> List[Any]:
        """Deduplicate ``memory.retrieve`` for semantically identical asks.

        ``store`` participates in the key: two different memory instances with
        the same vector must not share results. Its membership signature is
        included when available, so a promotion mid-request cannot serve a
        stale list.
        """
        signature = ""
        if store is not None:
            sig_fn = getattr(store, "_retrieve_membership_signature", None)
            if callable(sig_fn):
                try:
                    signature = str(sig_fn())
                except Exception:
                    signature = ""
        key = ("retrieve", id(store), _hash_embedding(embedding), int(top_k), signature)
        return self.memo("memory.retrieve", key, caller, producer)

    # ── simulation ───────────────────────────────────────────────────────

    def simulate(self, caller: str, scenario: str,
                 params: Optional[Dict[str, Any]],
                 producer: Callable[[], Any],
                 engine: Any = None) -> Any:
        """Deduplicate ``simulation.simulate`` for the same scenario + parameters."""
        key = (
            "simulate", id(engine), (scenario or "").strip(),
            _freeze(params or {}),
        )
        return self.memo("simulation.simulate", key, caller, producer)

    # ── degradation ledger ───────────────────────────────────────────────

    def record_degradation(self, *, phase: str, component: str,
                           exception_type: str, failure_policy: str,
                           fallback_used: bool = False,
                           confidence_impact: float = 0.0,
                           recovered: bool = True,
                           degraded: bool = True) -> Dict[str, Any]:
        """One structured event per handled error. No user content, ever.

        ``degraded`` distinguishes a phase whose output the answer depended on
        (the claim drops) from a decorative component that failed while the
        answer stayed intact (the claim does not move, but the event exists).
        """
        event = {
            "request_id": self.request_id,
            "phase": phase,
            "component": component,
            "exception_type": exception_type,
            "failure_policy": failure_policy,
            "degraded": bool(degraded),
            "fallback_used": bool(fallback_used),
            "confidence_impact": float(confidence_impact),
            "recovered": bool(recovered),
        }
        with self._lock:
            self.degradations.append(event)
        return event

    def record_phase(self, name: str, outcome: str) -> None:
        with self._lock:
            self.phase_outcomes[name] = outcome

    def record_phase_duration(self, name: str, duration_ms: float) -> None:
        """Per-phase wall time, accumulated when a phase runs more than once."""
        with self._lock:
            self.phase_durations_ms[name] = round(
                self.phase_durations_ms.get(name, 0.0) + max(0.0, duration_ms), 3
            )

    # ── reporting ────────────────────────────────────────────────────────

    def metrics(self) -> Dict[str, Any]:
        with self._lock:
            ops = {op: stats.snapshot() for op, stats in self._ops.items()}
            return {
                "request_id": self.request_id,
                "duration_ms": round((time.monotonic() - self.started_at) * 1000.0, 3),
                "operations": ops,
                "counters": dict(self._counters),
                "degradations": len(self.degradations),
                "degraded_phases": sorted(
                    {d["phase"] for d in self.degradations if d.get("degraded")}
                ),
                "phase_outcomes": dict(self.phase_outcomes),
                "phase_durations_ms": dict(self.phase_durations_ms),
            }

    def __len__(self) -> int:
        return len(self._cache)


_CURRENT: ContextVar[Optional[RequestContext]] = ContextVar(
    "aeon_request_context", default=None
)


def current_request_context() -> Optional[RequestContext]:
    """The context installed by ``request_scope`` for the running request."""
    return _CURRENT.get()


@contextlib.contextmanager
def request_scope(context: Optional[RequestContext] = None) -> Iterator[RequestContext]:
    """Install a context for the duration of a request.

    Nested scopes reuse the outer context rather than replacing it, so a
    component that opens its own scope cannot silently split the counters.
    """
    existing = _CURRENT.get()
    if existing is not None:
        yield existing
        return
    ctx = context or RequestContext()
    token = _CURRENT.set(ctx)
    try:
        yield ctx
    finally:
        _CURRENT.reset(token)


def with_request_scope(fn: Callable[..., Any]) -> Callable[..., Any]:
    """Run a whole handler inside one request scope.

    Used as a decorator on the request handler: every return path (early
    exits included) leaves the scope, so the context is never left installed
    on a worker thread for the next request to inherit.
    """
    import functools

    @functools.wraps(fn)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        with request_scope():
            return fn(*args, **kwargs)

    return wrapper


def ensure_request_context() -> RequestContext:
    """The current context, or a throwaway one for standalone calls.

    A convenience for code paths that may be invoked outside ``/ask`` (tests,
    scripts). The throwaway context is never registered anywhere, so it cannot
    leak between requests.
    """
    return _CURRENT.get() or RequestContext()
