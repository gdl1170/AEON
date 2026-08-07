from __future__ import annotations
import time
from dataclasses import dataclass, field


@dataclass
class CognitiveBudget:
    total: float = 1.0
    available: float = 1.0
    reserved: float = 0.0
    peak_usage: float = 0.0
    regeneration_rate: float = 0.02
    last_update: float = field(default_factory=time.time)

    def tick(self):
        elapsed = time.time() - self.last_update
        regen = self.regeneration_rate * elapsed
        self.available = min(self.total, self.available + regen)
        self.last_update = time.time()

    def can_allocate(self, cost: float) -> bool:
        return self.available >= cost

    def allocate(self, cost: float) -> bool:
        if not self.can_allocate(cost):
            return False
        self.available -= cost
        self.reserved += cost
        self.peak_usage = max(self.peak_usage, self.reserved)
        return True

    def release(self, cost: float):
        self.reserved = max(0.0, self.reserved - cost)
        self.available = min(self.total, self.available + cost)

    def usage(self) -> float:
        if self.total == 0:
            return 0.0
        return (self.total - self.available) / self.total

    def to_dict(self) -> dict:
        return {
            "total": self.total,
            "available": self.available,
            "reserved": self.reserved,
            "peak_usage": self.peak_usage,
            "usage_ratio": self.usage(),
            "regeneration_rate": self.regeneration_rate,
        }


PROCESS_COST_TABLE: dict[str, dict] = {
    "reflection": {"cost": 0.15, "duration": 3.0, "memory": 0.2, "energy": 0.3},
    "consolidation": {"cost": 0.25, "duration": 5.0, "memory": 0.4, "energy": 0.5},
    "learning": {"cost": 0.35, "duration": 4.0, "memory": 0.5, "energy": 0.6},
    "identity": {"cost": 0.10, "duration": 2.0, "memory": 0.1, "energy": 0.2},
    "curiosity": {"cost": 0.10, "duration": 2.0, "memory": 0.2, "energy": 0.2},
    "planning": {"cost": 0.15, "duration": 3.0, "memory": 0.2, "energy": 0.3},
    "attention": {"cost": 0.08, "duration": 1.0, "memory": 0.1, "energy": 0.1},
    "sleep": {"cost": 0.02, "duration": 1.0, "memory": 0.0, "energy": 0.05},
    "executive": {"cost": 0.05, "duration": 1.0, "memory": 0.1, "energy": 0.1},
    "acquisition": {"cost": 0.30, "duration": 6.0, "memory": 0.5, "energy": 0.6},
    "validation": {"cost": 0.20, "duration": 4.0, "memory": 0.3, "energy": 0.4},
    "ontology_update": {"cost": 0.15, "duration": 3.0, "memory": 0.2, "energy": 0.3},
}


class ResourceManager:

    def __init__(self):
        self.budget = CognitiveBudget()
        self.allowed_processes: set[str] = set(PROCESS_COST_TABLE.keys())

    def process_cost(self, process_name: str) -> dict:
        return PROCESS_COST_TABLE.get(process_name, {"cost": 0.1, "duration": 2.0, "memory": 0.1, "energy": 0.2})

    def can_run(self, process_name: str) -> bool:
        if process_name not in self.allowed_processes:
            return False
        cost = self.process_cost(process_name)["cost"]
        return self.budget.can_allocate(cost)

    def allocate(self, process_name: str) -> bool:
        cost = self.process_cost(process_name)["cost"]
        return self.budget.allocate(cost)

    def release(self, process_name: str):
        cost = self.process_cost(process_name)["cost"]
        self.budget.release(cost)

    def tick(self):
        self.budget.tick()

    def freeze_process(self, process_name: str):
        self.allowed_processes.discard(process_name)

    def unfreeze_process(self, process_name: str):
        if process_name in PROCESS_COST_TABLE:
            self.allowed_processes.add(process_name)

    def set_budget(self, total: float):
        self.budget.total = total
        self.budget.available = max(0.0, total - (total * self.budget.usage()))

    def estimate_benefit(self, process_name: str, context: dict) -> float:
        metrics = context.get("state", {})
        if process_name == "reflection":
            stress = metrics.get("stress", 0.0)
            return min(0.9, stress * 2.0)
        elif process_name == "consolidation":
            object_count = metrics.get("object_count", 0)
            return min(0.9, object_count * 0.01)
        elif process_name == "learning":
            error_rate = metrics.get("error_rate", 0.0)
            return min(0.9, error_rate * 1.5)
        elif process_name == "curiosity":
            curiosity = metrics.get("curiosity_score", 0.5)
            return min(0.9, curiosity * 0.8)
        elif process_name == "identity":
            stability = metrics.get("identity_stability", 1.0)
            return max(0.1, 1.0 - stability) * 0.5
        elif process_name == "planning":
            return 0.4
        elif process_name == "acquisition":
            pending = metrics.get("concepts_pending", 0)
            return min(0.9, 0.2 + pending * 0.05)
        elif process_name == "validation":
            queue = metrics.get("validation_queue", 0)
            return min(0.9, 0.2 + queue * 0.1)
        elif process_name == "ontology_update":
            creation = metrics.get("concepts_created", 0)
            return min(0.8, creation * 0.02)
        return 0.3

    def stats(self) -> dict:
        return {
            "budget": self.budget.to_dict(),
            "allowed_processes": list(self.allowed_processes),
            "frozen_processes": [p for p in PROCESS_COST_TABLE if p not in self.allowed_processes],
        }
