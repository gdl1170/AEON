from __future__ import annotations
import uuid
import time
from dataclasses import dataclass, field
from typing import Optional


class ActionStatus:
    PENDING = "pending"
    PRECHECKED = "prechecked"
    EXECUTING = "executing"
    COMPLETED = "completed"
    FAILED = "failed"
    BLOCKED = "blocked"


@dataclass
class Action:
    action_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    goal: str = ""
    required_resources: list[str] = field(default_factory=list)
    expected_result: str = ""
    risk: float = 0.5
    ethical_check: bool = False
    simulation_reference: str = ""
    status: str = ActionStatus.PENDING
    created: float = field(default_factory=time.time)
    updated: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return {
            "action_id": self.action_id,
            "goal": self.goal,
            "required_resources": self.required_resources,
            "expected_result": self.expected_result,
            "risk": self.risk,
            "ethical_check": self.ethical_check,
            "simulation_reference": self.simulation_reference,
            "status": self.status,
            "created": self.created,
            "updated": self.updated,
        }


@dataclass
class Observation:
    observation_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    action_id: str = ""
    expected_result: str = ""
    observed_result: str = ""
    difference: str = ""
    prediction_error: float = 0.0
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return {
            "observation_id": self.observation_id,
            "action_id": self.action_id,
            "expected_result": self.expected_result,
            "observed_result": self.observed_result,
            "difference": self.difference,
            "prediction_error": self.prediction_error,
            "timestamp": self.timestamp,
        }
