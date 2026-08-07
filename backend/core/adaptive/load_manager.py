"""Cognitive Load Manager.

Tracks the estimated cost of each cognitive module and gates execution
against the runtime resource budget. Built on top of ``BudgetManager`` so
existing module gating keeps working.
"""

from __future__ import annotations

import logging
import time
from typing import Dict, Optional

log = logging.getLogger(__name__)

DEFAULT_COSTS = {
    "embedding": 1.0,
    "reasoning": 3.0,
    "web_scan": 6.0,
    "observatory": 2.0,
    "multilingual_mapper": 2.0,
    "reflection": 2.0,
    "simulation": 3.0,
    "attention": 1.0,
    "concept_formation": 2.0,
    "fabric": 1.0,
    "memory_consolidation": 1.5,
}


class CognitiveLoadManager:
    def __init__(self, budget=None, max_parallel: int = 2):
        self.budget = budget
        self.max_parallel = max_parallel
        self.costs = dict(DEFAULT_COSTS)
        self._running: Dict[str, float] = {}
        self._history: list = []
        self._suspensions: Dict[str, int] = {}
        self._disabled: set = set()

    def register_cost(self, module: str, cost: float) -> None:
        self.costs[module] = max(0.1, float(cost))

    def register_costs(self, costs: Dict[str, float]) -> None:
        for module, cost in costs.items():
            self.register_cost(module, cost)

    def can_run(self, module: str, importance: float = 0.5) -> bool:
        if module in self._disabled:
            return False
        if len(self._running) >= self.max_parallel:
            return False
        if self.budget is not None and not self.budget.is_available(
            self.costs.get(module, 1.0)
        ):
            return False
        load = self.current_load()
        threshold = 1.5 if importance >= 0.7 else 1.0
        return load + self.costs.get(module, 1.0) <= threshold

    def acquire(self, module: str, importance: float = 0.5) -> bool:
        if not self.can_run(module, importance):
            self._suspensions[module] = self._suspensions.get(module, 0) + 1
            return False
        self._running[module] = time.time()
        return True

    def release(self, module: str) -> None:
        if module in self._running:
            duration = time.time() - self._running.pop(module, time.time())
            self._history.append(
                {"module": module, "duration_s": round(duration, 4)}
            )
            if len(self._history) > 500:
                self._history = self._history[-500:]

    def suspend(self, module: str) -> bool:
        if module in self._running:
            return False
        self._disabled.add(module)
        return True

    def resume(self, module: str) -> bool:
        return self._disabled.discard(module) or False

    def current_load(self) -> float:
        return sum(self.costs.get(m, 1.0) for m in self._running)

    def get_state(self) -> dict:
        return {
            "current_load": round(self.current_load(), 2),
            "max_parallel": self.max_parallel,
            "running": list(self._running.keys()),
            "suspended": sorted(self._disabled),
            "suspension_count": dict(self._suspensions),
            "costs": dict(self.costs),
        }
