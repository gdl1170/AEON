from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Protocol


class AutonomousProcess(Protocol):

    def estimate_cost(self) -> float:
        ...

    def estimate_benefit(self, context: dict) -> float:
        ...

    def required_resources(self) -> dict:
        ...

    def priority(self, context: dict) -> int:
        ...

    def execute(self, context: dict) -> Any:
        ...


@dataclass
class ProcessRequirements:
    cost: float = 0.1
    duration: float = 2.0
    memory_required: float = 0.1
    energy_required: float = 0.2

    def to_dict(self) -> dict:
        return {
            "cost": self.cost,
            "duration": self.duration,
            "memory_required": self.memory_required,
            "energy_required": self.energy_required,
        }
