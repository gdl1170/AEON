from __future__ import annotations
import time
import uuid
from enum import Enum
from dataclasses import dataclass, field
from typing import Optional


class DecisionPriority(Enum):
    CRITICAL = 0
    HIGH = 1
    MEDIUM = 2
    LOW = 3
    BACKGROUND = 4


@dataclass
class ExecutiveDecision:
    decision_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    timestamp: float = field(default_factory=time.time)

    selected_process: str = ""
    priority: DecisionPriority = DecisionPriority.MEDIUM
    estimated_cost: float = 0.0
    expected_benefit: float = 0.0
    deadline: float = 0.0
    motivation: str = ""
    explanation: str = ""

    resource_allocation: dict = field(default_factory=dict)
    context: dict = field(default_factory=dict)
    executed: bool = False

    def to_dict(self) -> dict:
        return {
            "decision_id": self.decision_id,
            "timestamp": self.timestamp,
            "selected_process": self.selected_process,
            "priority": self.priority.name,
            "estimated_cost": self.estimated_cost,
            "expected_benefit": self.expected_benefit,
            "deadline": self.deadline,
            "motivation": self.motivation,
            "explanation": self.explanation,
            "resource_allocation": self.resource_allocation,
            "context": self.context,
            "executed": self.executed,
        }


@dataclass
class ExecutiveState:
    current_focus: str = ""
    current_plan: list[str] = field(default_factory=list)
    resource_budget: float = 1.0
    budget_reserved: float = 0.0
    running_process: str = ""
    queued_processes: list[str] = field(default_factory=list)
    policy_active: str = "balanced"
    last_decision: Optional[ExecutiveDecision] = None
    decisions_history: list[ExecutiveDecision] = field(default_factory=list)
    max_history: int = 100

    def record_decision(self, decision: ExecutiveDecision):
        self.last_decision = decision
        self.decisions_history.append(decision)
        if len(self.decisions_history) > self.max_history:
            self.decisions_history.pop(0)

    def to_dict(self) -> dict:
        return {
            "current_focus": self.current_focus,
            "current_plan": list(self.current_plan),
            "resource_budget": self.resource_budget,
            "budget_reserved": self.budget_reserved,
            "available_budget": self.resource_budget - self.budget_reserved,
            "running_process": self.running_process,
            "queued_processes": list(self.queued_processes),
            "policy_active": self.policy_active,
            "last_decision": self.last_decision.to_dict() if self.last_decision else None,
            "decisions_count": len(self.decisions_history),
        }
