from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class ChangeType(str, Enum):
    REWIRE = "rewire"
    SPLIT = "split"
    MERGE = "merge"
    SPECIALIZE = "specialize"
    PRUNE = "prune"
    REINFORCE = "reinforce"


@dataclass
class ArchitectureChange:
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    change_type: ChangeType = ChangeType.REWIRE
    target: str = ""
    description: str = ""
    expected_benefit: float = 0.0
    risk: float = 0.3
    simulated_result: Optional[float] = None
    applied: bool = False
    reverted: bool = False
    timestamp: float = field(default_factory=time.time)
    evaluation: Optional[Dict[str, Any]] = None


@dataclass
class InefficiencyReport:
    area: str = ""
    metric: str = ""
    value: float = 0.0
    threshold: float = 0.0
    severity: float = 0.0
    suggestion: str = ""


class SelfOrganizationEngine:
    def __init__(self) -> None:
        self.changes: List[ArchitectureChange] = []
        self.inefficiencies: List[InefficiencyReport] = []
        self.total_changes_proposed = 0
        self.total_changes_applied = 0
        self.total_changes_reverted = 0
        self.self_organization_level: float = 0.3

    def analyze(self, metrics: Dict[str, float]) -> List[InefficiencyReport]:
        self.inefficiencies.clear()
        thresholds = {
            "neuron_utilization": (0.3, "Low neuron utilization — consider pruning"),
            "connection_density": (0.2, "Sparse connections — consider rewiring"),
            "concept_coherence": (0.4, "Concept space fragmented — consider merging"),
            "memory_hit_rate": (0.3, "Low memory recall — consider reinforcement"),
            "population_diversity": (0.2, "Low specialization diversity — consider splitting"),
        }
        reports = []
        for metric, (threshold, suggestion) in thresholds.items():
            value = metrics.get(metric, 0.5)
            if value < threshold:
                severity = (threshold - value) / threshold
                report = InefficiencyReport(
                    area=metric.split("_")[0],
                    metric=metric,
                    value=value,
                    threshold=threshold,
                    severity=min(1.0, severity),
                    suggestion=suggestion,
                )
                reports.append(report)
                self.inefficiencies.append(report)

        self.inefficiencies.sort(key=lambda r: r.severity, reverse=True)
        return reports

    def propose_change(self, inefficiency: InefficiencyReport) -> ArchitectureChange:
        change_type_map = {
            "neuron": ChangeType.PRUNE,
            "connection": ChangeType.REWIRE,
            "concept": ChangeType.MERGE,
            "memory": ChangeType.REINFORCE,
            "population": ChangeType.SPLIT,
        }
        area_key = inefficiency.area
        ct = change_type_map.get(area_key, ChangeType.REWIRE)
        change = ArchitectureChange(
            change_type=ct,
            target=area_key,
            description=inefficiency.suggestion,
            expected_benefit=1.0 - inefficiency.severity,
            risk=inefficiency.severity * 0.5,
        )
        self.changes.append(change)
        self.total_changes_proposed += 1
        return change

    def simulate_change(self, change_id: str) -> Optional[float]:
        change = next((c for c in self.changes if c.id == change_id), None)
        if change is None:
            return None
        import numpy as np
        benefit_noise = np.random.randn() * 0.1
        result = change.expected_benefit + benefit_noise
        result = max(-1.0, min(1.0, result))
        change.simulated_result = result
        return result

    def evaluate_change(self, change_id: str) -> Dict[str, Any]:
        change = next((c for c in self.changes if c.id == change_id), None)
        if change is None:
            return {"error": "change not found"}
        sim = change.simulated_result or self.simulate_change(change_id)
        benefit = sim or 0
        risk = change.risk
        score = benefit * 0.7 - risk * 0.3
        evaluation = {
            "change_id": change_id,
            "benefit": round(benefit, 4),
            "risk": round(risk, 4),
            "score": round(score, 4),
            "applicable": score > 0,
        }
        change.evaluation = evaluation
        return evaluation

    def apply_change(self, change_id: str) -> bool:
        change = next((c for c in self.changes if c.id == change_id), None)
        if change is None or change.applied:
            return False
        if change.evaluation and not change.evaluation.get("applicable", False):
            return False
        change.applied = True
        self.total_changes_applied += 1
        self.self_organization_level = min(1.0, self.self_organization_level + 0.05)
        return True

    def revert_change(self, change_id: str) -> bool:
        change = next((c for c in self.changes if c.id == change_id), None)
        if change is None or not change.applied or change.reverted:
            return False
        change.reverted = True
        self.total_changes_reverted += 1
        self.self_organization_level = max(0.0, self.self_organization_level - 0.03)
        return True

    def should_self_organize(self) -> bool:
        return len(self.inefficiencies) >= 2

    def get_state(self) -> Dict[str, Any]:
        return {
            "self_organization_level": round(self.self_organization_level, 3),
            "total_changes_proposed": self.total_changes_proposed,
            "total_changes_applied": self.total_changes_applied,
            "total_changes_reverted": self.total_changes_reverted,
            "pending_changes": sum(1 for c in self.changes if not c.applied),
            "active_inefficiencies": len(self.inefficiencies),
            "recent_changes": [
                {
                    "id": c.id,
                    "type": c.change_type.value,
                    "description": c.description[:60],
                    "applied": c.applied,
                    "reverted": c.reverted,
                }
                for c in self.changes[-5:]
            ],
        }

    def reset(self) -> None:
        self.changes.clear()
        self.inefficiencies.clear()
        self.total_changes_proposed = 0
        self.total_changes_applied = 0
        self.total_changes_reverted = 0
        self.self_organization_level = 0.3
