from __future__ import annotations
from enum import Enum
from dataclasses import dataclass, field


class PolicyType(Enum):
    EXPLORATION_FIRST = "exploration_first"
    GOAL_FIRST = "goal_first"
    REFLECTION_FIRST = "reflection_first"
    BALANCED = "balanced"
    SAFE_MODE = "safe_mode"
    LEARNING_FOCUSED = "learning_focused"
    CONSERVATIVE = "conservative"


POLICY_PRIORITIES: dict[PolicyType, list[str]] = {
    PolicyType.EXPLORATION_FIRST: [
        "curiosity", "learning", "reflection",
        "consolidation", "identity", "planning",
    ],
    PolicyType.GOAL_FIRST: [
        "planning", "learning", "consolidation",
        "reflection", "curiosity", "identity",
    ],
    PolicyType.REFLECTION_FIRST: [
        "reflection", "consolidation", "identity",
        "learning", "curiosity", "planning",
    ],
    PolicyType.BALANCED: [
        "reflection", "consolidation", "learning",
        "curiosity", "identity", "planning",
    ],
    PolicyType.SAFE_MODE: [
        "consolidation", "identity", "reflection",
        "sleep", "learning", "curiosity",
    ],
    PolicyType.LEARNING_FOCUSED: [
        "learning", "curiosity", "reflection",
        "consolidation", "planning", "identity",
    ],
    PolicyType.CONSERVATIVE: [
        "identity", "consolidation", "reflection",
        "sleep", "learning", "curiosity",
    ],
}


@dataclass
class ExecutivePolicy:
    policy_type: PolicyType = PolicyType.BALANCED
    name: str = "balanced"
    description: str = "Default balanced policy — equal weight to all processes"

    exploration_weight: float = 0.5
    goal_weight: float = 0.5
    reflection_weight: float = 0.5
    consolidation_weight: float = 0.5
    learning_weight: float = 0.5
    identity_weight: float = 0.3
    curiosity_weight: float = 0.4

    min_priority_for_execution: int = 3
    max_concurrent_processes: int = 2
    budget_reserve_ratio: float = 0.2

    def get_process_priority(self, process_name: str) -> int:
        order = POLICY_PRIORITIES.get(self.policy_type, POLICY_PRIORITIES[PolicyType.BALANCED])
        try:
            idx = order.index(process_name)
            return max(1, 10 - idx * 2)
        except ValueError:
            return 5

    def set_policy(self, policy_type: PolicyType):
        self.policy_type = policy_type
        self.name = policy_type.value
        weights = {
            PolicyType.EXPLORATION_FIRST: {"exploration": 1.0, "curiosity": 0.9, "learning": 0.8},
            PolicyType.GOAL_FIRST: {"goal": 1.0, "learning": 0.7, "consolidation": 0.6},
            PolicyType.REFLECTION_FIRST: {"reflection": 1.0, "consolidation": 0.8, "identity": 0.7},
            PolicyType.BALANCED: {"exploration": 0.5, "goal": 0.5, "reflection": 0.5},
            PolicyType.SAFE_MODE: {"consolidation": 1.0, "identity": 0.9, "reflection": 0.8},
            PolicyType.LEARNING_FOCUSED: {"learning": 1.0, "curiosity": 0.8, "reflection": 0.6},
            PolicyType.CONSERVATIVE: {"identity": 1.0, "consolidation": 0.9, "reflection": 0.7},
        }
        w = weights.get(policy_type, {})
        self.exploration_weight = w.get("exploration", 0.5)
        self.goal_weight = w.get("goal", 0.5)
        self.reflection_weight = w.get("reflection", 0.5)
        self.consolidation_weight = w.get("consolidation", 0.5)
        self.learning_weight = w.get("learning", 0.5)
        self.identity_weight = w.get("identity", 0.3)
        self.curiosity_weight = w.get("curiosity", 0.4)

    def to_dict(self) -> dict:
        return {
            "policy_type": self.policy_type.value,
            "name": self.name,
            "description": self.description,
            "exploration_weight": self.exploration_weight,
            "goal_weight": self.goal_weight,
            "reflection_weight": self.reflection_weight,
            "consolidation_weight": self.consolidation_weight,
            "learning_weight": self.learning_weight,
            "identity_weight": self.identity_weight,
            "curiosity_weight": self.curiosity_weight,
            "min_priority": self.min_priority_for_execution,
            "max_concurrent": self.max_concurrent_processes,
        }
