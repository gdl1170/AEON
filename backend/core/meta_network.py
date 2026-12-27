from __future__ import annotations

import time
import uuid
from typing import Any, Dict, List, Optional

import numpy as np

MODULE_WEIGHTS = {
    "cognitive_engine": 0.25,
    "memory": 0.20,
    "reasoning": 0.15,
    "learning": 0.15,
    "identity": 0.10,
    "exploration": 0.08,
    "simulation": 0.07,
}



class MetaNetwork:
    def __init__(self) -> None:
        self.change_history: List[Dict] = []
        self.change_threshold: float = 0.15
        self.last_change: float = 0.0
        self.cooldown_period: float = 60.0
        self.module_change_history: Dict[str, List[Dict]] = {
            module: [] for module in MODULE_WEIGHTS
        }
        self.module_thresholds: Dict[str, float] = {
            module: 0.15 for module in MODULE_WEIGHTS
        }
        self.proposals: List[Dict[str, Any]] = []
        self.simulated_changes: List[Dict[str, Any]] = []
        self.applied_changes: List[Dict[str, Any]] = []

    def compute_change(self, error: float, doubt: float, stress: float,
                       performance: float, budget: float) -> float:
        raw = (error * 0.3 + doubt * 0.2 + stress * 0.2 +
               (1.0 - performance) * 0.2 + (1.0 - budget) * 0.1)

        time_since_last = time.time() - self.last_change
        if time_since_last < self.cooldown_period:
            inhibition = time_since_last / self.cooldown_period
            raw *= inhibition

        change = np.clip(raw, 0.0, 1.0)
        return change

    def compute_module_change(self, module: str, module_error: float,
                               module_performance: float) -> float:
        weight = MODULE_WEIGHTS.get(module, 0.1)
        raw = module_error * 0.5 + (1.0 - module_performance) * 0.3 + weight * 0.2
        threshold = self.module_thresholds.get(module, 0.15)
        return np.clip(raw, 0.0, 1.0), raw > threshold

    def decide_change(self, error: float, doubt: float, stress: float,
                      performance: float, budget: float) -> Dict:
        change = self.compute_change(error, doubt, stress, performance, budget)

        module_decisions = {}
        for module in MODULE_WEIGHTS:
            mod_error = error * MODULE_WEIGHTS[module]
            mod_perf = performance * (1.0 - MODULE_WEIGHTS[module] * 0.5)
            mod_change, should_mod = self.compute_module_change(module, mod_error, mod_perf)
            module_decisions[module] = {
                "change_rate": float(mod_change),
                "should_change": should_mod,
            }
            if should_mod:
                if module not in self.module_change_history:
                    self.module_change_history[module] = []
                self.module_change_history[module].append({
                    "timestamp": time.time(),
                    "change_rate": float(mod_change),
                    "error": mod_error,
                })

        decision = {
            "change_rate": change,
            "should_change": change > self.change_threshold,
            "magnitude": change,
            "budget_allocation": change * budget,
            "motivation": self._get_motivation(error, doubt, stress, performance),
            "module_decisions": module_decisions,
        }

        if decision["should_change"]:
            self.last_change = time.time()
            self.change_history.append({
                "timestamp": time.time(),
                "change_rate": change,
                "error": error,
                "doubt": doubt,
                "stress": stress,
                "performance": performance,
                "budget": budget,
            })
            if len(self.change_history) > 100:
                self.change_history = self.change_history[-50:]

        return decision

    def _get_motivation(self, error: float, doubt: float, stress: float,
                        performance: float) -> str:
        if error > 0.5:
            return "high_error_correction"
        if doubt > 0.5:
            return "uncertainty_reduction"
        if stress > 0.3:
            return "stress_management"
        if performance < 0.4:
            return "performance_improvement"
        return "incremental_refinement"

    def compute_stress(self, error_trend: List[float], question_rate: float) -> float:
        if len(error_trend) < 2:
            return 0.1
        error_velocity = error_trend[-1] - error_trend[-2] if len(error_trend) >= 2 else 0
        stress = abs(error_velocity) * 2.0 + question_rate * 0.1
        return np.clip(stress, 0.0, 1.0)

    def propose_change(self, module: str, current_value: float,
                        proposed_value: float, rationale: str) -> str:
        proposal_id = str(uuid.uuid4())[:8]
        proposal = {
            "id": proposal_id,
            "module": module,
            "current_value": current_value,
            "proposed_value": proposed_value,
            "rationale": rationale,
            "status": "proposed",
            "timestamp": time.time(),
        }
        self.proposals.append(proposal)
        if len(self.proposals) > 100:
            self.proposals = self.proposals[-50:]
        return proposal_id

    def simulate_change(self, proposal_id: str, current_performance: float,
                         risk_factor: float) -> Optional[Dict[str, Any]]:
        for p in self.proposals:
            if p["id"] == proposal_id and p["status"] == "proposed":
                delta = abs(p["proposed_value"] - p["current_value"])
                estimated_improvement = delta * (1.0 - risk_factor) * 0.5
                disruption_cost = delta * risk_factor * 0.3
                net_benefit = estimated_improvement - disruption_cost
                simulation = {
                    "proposal_id": proposal_id,
                    "module": p["module"],
                    "estimated_improvement": round(estimated_improvement, 4),
                    "disruption_cost": round(disruption_cost, 4),
                    "net_benefit": round(net_benefit, 4),
                    "risk_level": "low" if risk_factor < 0.3 else "medium" if risk_factor < 0.6 else "high",
                    "recommended": net_benefit > 0.05,
                }
                self.simulated_changes.append(simulation)
                if len(self.simulated_changes) > 100:
                    self.simulated_changes = self.simulated_changes[-50:]
                return simulation
        return None

    def evaluate_proposal(self, proposal_id: str,
                           simulation_result: Dict[str, Any]) -> bool:
        for p in self.proposals:
            if p["id"] == proposal_id and p["status"] == "proposed":
                if simulation_result.get("recommended", False):
                    p["status"] = "approved"
                    return True
                else:
                    p["status"] = "rejected"
                    return False
        return False

    def apply_change(self, proposal_id: str) -> bool:
        for p in self.proposals:
            if p["id"] == proposal_id and p["status"] == "approved":
                p["status"] = "applied"
                p["applied_at"] = time.time()
                self.applied_changes.append(p)
                if len(self.applied_changes) > 100:
                    self.applied_changes = self.applied_changes[-50:]
                return True
        return False

    def full_change_cycle(self, module: str, current_value: float,
                           proposed_value: float, rationale: str,
                           current_performance: float, risk_factor: float) -> Dict[str, Any]:
        pid = self.propose_change(module, current_value, proposed_value, rationale)
        sim = self.simulate_change(pid, current_performance, risk_factor)
        if sim is None:
            return {"status": "failed", "reason": "simulation_failed"}
        approved = self.evaluate_proposal(pid, sim)
        if approved:
            applied = self.apply_change(pid)
            return {
                "status": "applied" if applied else "approved_not_applied",
                "proposal_id": pid,
                "simulation": sim,
            }
        return {
            "status": "rejected",
            "proposal_id": pid,
            "simulation": sim,
        }

    def get_state(self) -> Dict[str, Any]:
        return {
            "current_threshold": self.change_threshold,
            "cooldown_period": self.cooldown_period,
            "last_change_ago": time.time() - self.last_change if self.last_change > 0 else -1,
            "total_changes": len(self.change_history),
            "recent_history": self.change_history[-10:] if self.change_history else [],
            "module_decisions": {
                module: history[-5:] if history else []
                for module, history in self.module_change_history.items()
            },
            "module_weights": MODULE_WEIGHTS,
            "pending_proposals": len([p for p in self.proposals if p["status"] == "proposed"]),
            "total_proposals": len(self.proposals),
            "total_applied": len(self.applied_changes),
        }
