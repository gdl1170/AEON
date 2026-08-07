from __future__ import annotations
from typing import Optional
from .evolution_proposal import EvolutionProposal


class CognitiveEvolutionController:

    def __init__(self):
        self.proposals: list[EvolutionProposal] = []
        self.improvements: list[dict] = []

    def propose_change(self, change: str, reason: str, expected_benefit: float,
                       risk: float) -> EvolutionProposal:
        proposal = EvolutionProposal(
            change=change,
            reason=reason,
            expected_benefit=expected_benefit,
            risk=risk,
        )
        self.proposals.append(proposal)
        return proposal

    def simulate_change(self, proposal: EvolutionProposal, current_state: dict) -> dict:
        simulated = dict(current_state)
        simulated["proposed_change"] = proposal.change
        estimated_improvement = proposal.expected_benefit * (1.0 - proposal.risk)
        simulated["estimated_outcome"] = estimated_improvement
        proposal.simulation_result = simulated
        return simulated

    def evaluate_risk(self, proposal: EvolutionProposal, stability: float) -> dict:
        risk_score = proposal.risk
        if stability < 0.3:
            risk_score = min(1.0, risk_score * 1.5)
        ethical_ok = True
        can_proceed = risk_score < 0.7 and ethical_ok
        return {
            "risk_score": round(risk_score, 3),
            "ethical": ethical_ok,
            "can_proceed": can_proceed,
        }

    def approve(self, proposal: EvolutionProposal) -> bool:
        evaluation = self.evaluate_risk(proposal, stability=0.5)
        if evaluation["can_proceed"] and proposal.expected_benefit > proposal.risk:
            proposal.approval_status = "approved"
            return True
        proposal.approval_status = "rejected"
        return False

    def implement(self, proposal: EvolutionProposal) -> bool:
        if proposal.approval_status != "approved":
            return False
        proposal.approval_status = "implemented"
        self.improvements.append({
            "change": proposal.change,
            "reason": proposal.reason,
            "expected_benefit": proposal.expected_benefit,
            "cycle_implemented": len(self.improvements),
        })
        return True

    def measure_outcome(self, proposal: EvolutionProposal, actual_improvement: float) -> dict:
        delta = actual_improvement - proposal.expected_benefit
        return {
            "proposal_id": proposal.proposal_id,
            "expected": proposal.expected_benefit,
            "actual": actual_improvement,
            "delta": round(delta, 3),
            "success": delta >= 0,
        }

    def stats(self) -> dict:
        return {
            "total_proposals": len(self.proposals),
            "approved": sum(1 for p in self.proposals if p.approval_status == "approved"),
            "rejected": sum(1 for p in self.proposals if p.approval_status == "rejected"),
            "implemented": sum(1 for p in self.proposals if p.approval_status == "implemented"),
            "implemented_count": len(self.improvements),
        }
