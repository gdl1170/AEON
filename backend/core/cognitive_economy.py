from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Set

import numpy as np


class ResourceType(str, Enum):
    COMPUTATION = "computation"
    MEMORY = "memory"
    ATTENTION = "attention"
    TIME = "time"
    ENERGY = "energy"


@dataclass
class ResourceAllocation:
    module: str
    resource_type: str
    allocated: float
    used: float = 0.0
    priority: float = 0.5
    timestamp: float = field(default_factory=time.time)

    @property
    def efficiency(self) -> float:
        return self.used / max(0.01, self.allocated)

    def to_dict(self) -> Dict:
        return {
            "module": self.module, "resource": self.resource_type,
            "allocated": round(self.allocated, 3),
            "used": round(self.used, 3),
            "efficiency": round(self.efficiency, 3),
            "priority": round(self.priority, 3),
        }


class CognitiveEconomy:
    def __init__(self):
        self.allocations: Dict[str, ResourceAllocation] = {}
        self._total_budget: float = 100.0
        self._history: List[Dict] = []
        self._default_allocations()

    def _default_allocations(self):
        modules = ["reasoning", "attention", "memory", "simulation",
                    "creativity", "decision", "learning", "meta_cognition"]
        for mod in modules:
            self.allocations[mod] = ResourceAllocation(
                module=mod, resource_type=ResourceType.COMPUTATION.value,
                allocated=self._total_budget / len(modules),
                priority=0.5,
            )

    def request(self, module: str, amount: float,
                priority: float = 0.5) -> float:
        alloc = self.allocations.get(module)
        if not alloc:
            return 0.0
        granted = min(amount, alloc.allocated - alloc.used)
        if granted > 0:
            alloc.used += granted
        if alloc.used > alloc.allocated * 0.8:
            self._rebalance(module)
        return granted

    def release(self, module: str, amount: float) -> None:
        alloc = self.allocations.get(module)
        if alloc:
            alloc.used = max(0.0, alloc.used - amount)

    def _rebalance(self, requesting_module: str) -> None:
        total_priority = sum(a.priority for a in self.allocations.values())
        if total_priority == 0:
            return
        for alloc in self.allocations.values():
            alloc.allocated = self._total_budget * (alloc.priority / total_priority)

    def set_priority(self, module: str, priority: float) -> None:
        alloc = self.allocations.get(module)
        if alloc:
            alloc.priority = max(0.0, min(1.0, priority))

    def get_statistics(self) -> Dict:
        total_used = sum(a.used for a in self.allocations.values())
        total_allocated = sum(a.allocated for a in self.allocations.values())
        return {
            "total_budget": self._total_budget,
            "total_used": round(total_used, 3),
            "total_available": round(self._total_budget - total_used, 3),
            "utilization": round(total_used / max(1, total_allocated), 3),
            "allocations": {mod: a.to_dict() for mod, a in self.allocations.items()},
            "modules": list(self.allocations.keys()),
        }

    def get_state(self) -> Dict:
        return self.get_statistics()
