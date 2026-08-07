from __future__ import annotations
import uuid
import time
from dataclasses import dataclass, field
from typing import Any


@dataclass
class EvolutionProposal:
    proposal_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    change: str = ""
    reason: str = ""
    expected_benefit: float = 0.0
    risk: float = 0.5
    simulation_result: dict = field(default_factory=dict)
    approval_status: str = "pending"  # pending, approved, rejected, implemented

    def to_dict(self) -> dict:
        return {
            "proposal_id": self.proposal_id,
            "change": self.change,
            "reason": self.reason,
            "expected_benefit": self.expected_benefit,
            "risk": self.risk,
            "simulation_result": dict(self.simulation_result),
            "approval_status": self.approval_status,
        }
