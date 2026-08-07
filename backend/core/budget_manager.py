from __future__ import annotations

import time
from typing import Any, Dict, List


COST_MODEL = {
    "neural_computation": {"base": 0.02, "per_neuron": 0.005, "per_connection": 0.002},
    "memory_operation": {"base": 0.01, "per_item": 0.003},
    "reasoning": {"base": 0.03, "per_step": 0.01},
    "simulation": {"base": 0.05, "per_simulation": 0.02},
    "exploration": {"base": 0.02, "per_query": 0.01},
    "web_scan": {"base": 0.1, "per_source": 0.05},
    "file_parse": {"base": 0.05, "per_mb": 0.02},
    "persistence": {"base": 0.01},
}


class BudgetManager:
    def __init__(self, initial_budget: float = 1.0) -> None:
        self.total_budget = initial_budget
        self.available = initial_budget
        self.allocation_history: List[Dict] = []
        self.recovery_rate = 0.01
        self.resource_usage: Dict[str, float] = {
            key: 0.0 for key in COST_MODEL
        }

    def allocate(self, change_rate: float) -> float:
        allocated = self.available * change_rate
        self.available -= allocated
        self.allocation_history.append({
            "timestamp": time.time(),
            "allocated": allocated,
            "remaining": self.available,
            "change_rate": change_rate,
        })
        return allocated

    def recover(self) -> None:
        self.available = min(self.total_budget, self.available + self.recovery_rate)

    def benefit_cost_ratio(self, expected_benefit: float, estimated_cost: float) -> bool:
        if estimated_cost <= 0:
            return True
        return (expected_benefit / estimated_cost) > 1.0

    def estimate_cost(self, change_magnitude: float, neuron_count: int) -> float:
        base_cost = 0.05
        scale_cost = 0.01 * neuron_count
        magnitude_cost = 0.1 * change_magnitude
        return base_cost + scale_cost + magnitude_cost

    def estimate_benefit(self, error: float, doubt: float, performance: float) -> float:
        return (1.0 - error) * 0.3 + (1.0 - doubt) * 0.3 + performance * 0.4

    def compute_operation_cost(self, operation: str, **params) -> float:
        model = COST_MODEL.get(operation)
        if not model:
            return 0.01
        cost = model["base"]
        if operation == "neural_computation":
            cost += model.get("per_neuron", 0) * params.get("neurons", 0)
            cost += model.get("per_connection", 0) * params.get("connections", 0)
        elif operation == "memory_operation":
            cost += model.get("per_item", 0) * params.get("items", 0)
        elif operation == "reasoning":
            cost += model.get("per_step", 0) * params.get("steps", 0)
        elif operation == "simulation":
            cost += model.get("per_simulation", 0) * params.get("count", 0)
        elif operation == "exploration":
            cost += model.get("per_query", 0) * params.get("queries", 0)
        elif operation == "web_scan":
            cost += model.get("per_source", 0) * params.get("sources", 0)
        return cost

    def track_usage(self, operation: str, cost: float) -> None:
        if operation in self.resource_usage:
            self.resource_usage[operation] += cost
        self.available = max(0, self.available - cost * 0.1)

    def can_afford(self, operation: str, **params) -> bool:
        cost = self.compute_operation_cost(operation, **params)
        return cost <= self.available

    def get_state(self) -> Dict[str, Any]:
        recent = self.allocation_history[-10:] if self.allocation_history else []
        return {
            "total_budget": self.total_budget,
            "available": self.available,
            "recovery_rate": self.recovery_rate,
            "recent_allocations": recent,
            "resource_usage": self.resource_usage,
            "cost_model": {k: v["base"] for k, v in COST_MODEL.items()},
        }
