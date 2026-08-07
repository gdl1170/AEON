from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Tuple


class ChangeStatus(Enum):
    PROPOSED = "proposed"
    SIMULATED = "simulated"
    APPROVED = "approved"
    APPLIED = "applied"
    REVERTED = "reverted"
    REJECTED = "rejected"


@dataclass
class ChangeProposal:
    id: str
    module: str
    description: str
    current_value: Any
    proposed_value: Any
    rationale: str
    status: ChangeStatus
    risk_score: float
    estimated_benefit: float
    simulation_result: Optional[Dict[str, Any]]
    applied_at: Optional[float]
    reverted_at: Optional[float]
    created_at: float
    reversion_snapshot: Optional[Dict[str, Any]]


class EvolutionController:
    def __init__(self, simulation_fn: Optional[Callable] = None):
        self.simulation_fn = simulation_fn
        self.proposals: Dict[str, ChangeProposal] = {}
        self.applied_changes: List[str] = []
        self.reverted_changes: List[str] = []
        self.snapshot_history: List[Dict[str, Any]] = []

        self.total_proposals: int = 0
        self.total_applied: int = 0
        self.total_reverted: int = 0
        self.last_evolution_time: float = time.time()

    def propose_change(self, module: str, description: str,
                       current_value: Any, proposed_value: Any,
                       rationale: str) -> str:
        pid = str(uuid.uuid4())[:8]
        risk_score = self._estimate_risk(module, current_value, proposed_value)
        estimated_benefit = self._estimate_benefit(module, current_value, proposed_value)

        self.proposals[pid] = ChangeProposal(
            id=pid,
            module=module,
            description=description,
            current_value=current_value,
            proposed_value=proposed_value,
            rationale=rationale,
            status=ChangeStatus.PROPOSED,
            risk_score=risk_score,
            estimated_benefit=estimated_benefit,
            simulation_result=None,
            applied_at=None,
            reverted_at=None,
            created_at=time.time(),
            reversion_snapshot=None,
        )
        self.total_proposals += 1
        return pid

    def simulate_change(self, proposal_id: str) -> Optional[Dict[str, Any]]:
        proposal = self.proposals.get(proposal_id)
        if proposal is None:
            return None

        if self.simulation_fn is not None:
            try:
                result = self.simulation_fn(
                    proposal.module, proposal.current_value,
                    proposal.proposed_value,
                )
            except Exception:
                result = {"simulated": False, "error": "simulation_failed"}
        else:
            result = self._default_simulation(proposal)

        proposal.simulation_result = result
        proposal.status = ChangeStatus.SIMULATED
        return result

    def _default_simulation(self, proposal: ChangeProposal) -> Dict[str, Any]:
        impact = abs(proposal.proposed_value - proposal.current_value) \
            if isinstance(proposal.current_value, (int, float)) else 0.5
        net_benefit = proposal.estimated_benefit - proposal.risk_score
        return {
            "simulated": True,
            "impact": round(float(impact), 4),
            "net_benefit": round(float(net_benefit), 4),
            "recommended": net_benefit > 0,
            "risk_level": "low" if proposal.risk_score < 0.3
            else "medium" if proposal.risk_score < 0.6
            else "high",
        }

    def _estimate_risk(self, module: str, current: Any, proposed: Any) -> float:
        if isinstance(current, (int, float)) and isinstance(proposed, (int, float)):
            magnitude = abs(proposed - current) / max(abs(current), 1.0)
            return min(1.0, magnitude * 0.5)
        return 0.4

    def _estimate_benefit(self, module: str, current: Any, proposed: Any) -> float:
        if isinstance(current, (int, float)) and isinstance(proposed, (int, float)):
            improvement = proposed - current
            return max(0.0, min(1.0, improvement / max(abs(current), 1.0)))
        return 0.3

    def evaluate_proposal(self, proposal_id: str,
                          min_benefit: float = 0.1) -> bool:
        proposal = self.proposals.get(proposal_id)
        if proposal is None or proposal.simulation_result is None:
            return False

        net = proposal.simulation_result.get("net_benefit", 0)
        recommended = proposal.simulation_result.get("recommended", False)

        if net > min_benefit and recommended:
            proposal.status = ChangeStatus.APPROVED
            return True
        else:
            proposal.status = ChangeStatus.REJECTED
            return False

    def apply_change(self, proposal_id: str,
                     snapshot: Optional[Dict[str, Any]] = None) -> bool:
        proposal = self.proposals.get(proposal_id)
        if proposal is None or proposal.status != ChangeStatus.APPROVED:
            return False

        proposal.status = ChangeStatus.APPLIED
        proposal.applied_at = time.time()
        proposal.reversion_snapshot = snapshot
        self.applied_changes.append(proposal_id)
        self.total_applied += 1
        self.last_evolution_time = time.time()
        return True

    def revert_change(self, proposal_id: str) -> bool:
        proposal = self.proposals.get(proposal_id)
        if proposal is None or proposal.status != ChangeStatus.APPLIED:
            return False

        proposal.status = ChangeStatus.REVERTED
        proposal.reverted_at = time.time()
        self.reverted_changes.append(proposal_id)
        self.total_reverted += 1
        return True

    def should_evolve(self, error: float, doubt: float,
                      stability: float) -> Tuple[bool, float]:
        urgency = error * 0.4 + doubt * 0.3 + (1 - stability) * 0.3
        return (urgency > 0.2, urgency)

    def get_pending_proposals(self) -> List[Dict[str, Any]]:
        return [
            {
                "id": p.id, "module": p.module,
                "description": p.description,
                "risk": round(p.risk_score, 3),
                "benefit": round(p.estimated_benefit, 3),
                "status": p.status.value,
            }
            for p in self.proposals.values()
            if p.status in (ChangeStatus.PROPOSED, ChangeStatus.SIMULATED)
        ]

    def get_state(self) -> Dict[str, Any]:
        return {
            "total_proposals": self.total_proposals,
            "total_applied": self.total_applied,
            "total_reverted": self.total_reverted,
            "pending_count": len(self.get_pending_proposals()),
            "applied_change_ids": self.applied_changes[-20:],
            "reverted_change_ids": self.reverted_changes[-10:],
            "last_evolution_time": self.last_evolution_time,
            "recent_proposals": [
                {
                    "id": p.id,
                    "module": p.module,
                    "description": p.description[:60],
                    "status": p.status.value,
                    "risk": round(p.risk_score, 3),
                }
                for p in list(self.proposals.values())[-10:]
            ],
        }
