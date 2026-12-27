"""Strategy exploration budget.

Enforces hierarchical limits on exploration frequency:
- per-request (hard limit = 1)
- per-strategy (session)
- per-context (session)
- global (session)

Cooldown prevents exploration storms.
Thread-safe for concurrent requests.
"""
from __future__ import annotations

import threading
import time
from typing import Any, Dict, Optional


class StrategyExplorationBudget:
    """Thread-safe exploration budget.

    Limits:
    - per_request: max 1
    - per_strategy: max 3 per session
    - per_context: max 5 per session
    - global: max 20 per session
    - cooldown_per_strategy: 60s
    - cooldown_global: 60s
    """

    def __init__(
        self,
        per_strategy_limit: int = 3,
        per_context_limit: int = 5,
        global_limit: int = 20,
        cooldown_per_strategy: float = 60.0,
        cooldown_global: float = 60.0,
    ) -> None:
        self._lock = threading.Lock()
        self._per_strategy_limit = per_strategy_limit
        self._per_context_limit = per_context_limit
        self._global_limit = global_limit
        self._cooldown_per_strategy = cooldown_per_strategy
        self._cooldown_global = cooldown_global

        self._global_used = 0
        self._per_strategy: Dict[str, int] = {}
        self._per_context: Dict[str, int] = {}
        self._last_strategy_time: Dict[str, float] = {}
        self._last_global_time = 0.0
        # S5 — context -> wall-clock second until which exploration is frozen
        # because the behavioral contraction barrier refused a reorder (coupled
        # via BehavioralAdaptation.contraction_hold / preferred_order).
        self._contraction_until: Dict[str, float] = {}

    def authorize(self, strategy: str, context: str) -> tuple[bool, str]:
        """Return (allowed, reason). Thread-safe."""
        with self._lock:
            now = time.time()

            if now < self._contraction_until.get(context, 0.0):
                return False, "CONTEXT_CONTRACTION_HOLD"

            if self._global_used >= self._global_limit:
                return False, "GLOBAL_BUDGET_EXHAUSTED"

            if self._per_strategy.get(strategy, 0) >= self._per_strategy_limit:
                return False, "STRATEGY_BUDGET_EXHAUSTED"

            if self._per_context.get(context, 0) >= self._per_context_limit:
                return False, "CONTEXT_BUDGET_EXHAUSTED"

            last_strategy = self._last_strategy_time.get(strategy, 0.0)
            if (now - last_strategy) < self._cooldown_per_strategy:
                return False, "STRATEGY_COOLDOWN_ACTIVE"

            if (now - self._last_global_time) < self._cooldown_global:
                return False, "GLOBAL_COOLDOWN_ACTIVE"

            return True, "AUTHORIZED"

    def consume(self, strategy: str, context: str) -> None:
        """Record consumption. Must be called only after authorize() returned True."""
        with self._lock:
            self._global_used += 1
            self._per_strategy[strategy] = self._per_strategy.get(strategy, 0) + 1
            self._per_context[context] = self._per_context.get(context, 0) + 1
            self._last_strategy_time[strategy] = time.time()
            self._last_global_time = time.time()

    def hold_contraction(self, context: str, seconds: Optional[float] = None) -> None:
        """Freeze exploration for `context` (S5 coupling). Duration defaults to
        the global cooldown window; persists until the wall time expires."""
        with self._lock:
            self._contraction_until[context] = (
                time.time() + (self._cooldown_global if seconds is None else seconds))

    def release_contraction(self, context: str) -> None:
        with self._lock:
            self._contraction_until.pop(context, None)

    def contraction_hold(self, context: str) -> float:
        with self._lock:
            return max(0.0, self._contraction_until.get(context, 0.0) - time.time())

    def reset(self) -> None:
        """Reset all counters (for testing)."""
        with self._lock:
            self._global_used = 0
            self._per_strategy.clear()
            self._per_context.clear()
            self._last_strategy_time.clear()
            self._last_global_time = 0.0
            self._contraction_until.clear()

    def state(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "global_used": self._global_used,
                "global_limit": self._global_limit,
                "per_strategy": dict(self._per_strategy),
                "per_context": dict(self._per_context),
                "last_strategy_time": dict(self._last_strategy_time),
                "last_global_time": self._last_global_time,
                "contraction_until": dict(self._contraction_until),
            }

    def to_dict(self) -> Dict[str, Any]:
        return self.state()

    def restore(self, data: Optional[Dict[str, Any]]) -> None:
        if not data:
            return
        with self._lock:
            self._global_used = int(data.get("global_used") or 0)
            self._per_strategy = dict(data.get("per_strategy") or {})
            self._per_context = dict(data.get("per_context") or {})
            self._last_strategy_time = dict(data.get("last_strategy_time") or {})
            self._last_global_time = float(data.get("last_global_time") or 0.0)
            self._contraction_until = {
                k: float(v) for k, v in (data.get("contraction_until") or {}).items()}
