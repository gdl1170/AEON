from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Set

import numpy as np


class ValueDimension(str, Enum):
    TRUTH = "truth"
    UTILITY = "utility"
    COHERENCE = "coherence"
    NOVELTY = "novelty"
    COMPLEXITY = "complexity"
    SIMPLICITY = "simplicity"
    FAIRNESS = "fairness"
    GROWTH = "growth"
    STABILITY = "stability"
    CURIOSITY = "curiosity"


@dataclass
class ValueSignal:
    dimension: str
    value: float
    confidence: float
    source: str
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict:
        return {"dimension": self.dimension, "value": round(self.value, 3),
                "confidence": round(self.confidence, 3), "source": self.source}


@dataclass
class EthicalConstraint:
    id: str
    principle: str
    severity: str
    conditions: List[str]
    created_at: float = field(default_factory=time.time)

    def to_dict(self) -> Dict:
        return {"id": self.id[:8], "principle": self.principle[:60],
                "severity": self.severity, "conditions": self.conditions[:3]}


class ValueSystem:
    def __init__(self):
        self._weights: Dict[str, float] = {
            "truth": 0.9, "utility": 0.8, "coherence": 0.7,
            "novelty": 0.5, "simplicity": 0.4, "fairness": 0.6,
            "growth": 0.7, "stability": 0.5, "curiosity": 0.6,
        }
        self.signals: List[ValueSignal] = []
        self.constraints: List[EthicalConstraint] = []
        self._default_constraints()

    def _default_constraints(self):
        self.constraints = [
            EthicalConstraint(
                id=str(uuid.uuid4())[:8], principle="Do not harm",
                severity="high", conditions=["action.likely_harm > 0.5"],
            ),
            EthicalConstraint(
                id=str(uuid.uuid4())[:8], principle="Maintain truthfulness",
                severity="high", conditions=["action.contains_falsehood"],
            ),
            EthicalConstraint(
                id=str(uuid.uuid4())[:8], principle="Respect autonomy",
                severity="medium", conditions=["action.constrains_others"],
            ),
        ]

    def set_weight(self, dimension: str, weight: float) -> None:
        if dimension in self._weights:
            self._weights[dimension] = max(0.0, min(1.0, weight))

    def get_weight(self, dimension: str) -> float:
        return self._weights.get(dimension, 0.5)

    def evaluate(self, outcome: Dict[str, float]) -> Dict[str, Any]:
        scores = {}
        total = 0.0
        violations = []

        for dim, raw_score in outcome.items():
            weight = self._weights.get(dim, 0.5)
            weighted = raw_score * weight
            scores[dim] = {"raw": raw_score, "weight": weight,
                           "weighted": round(weighted, 3)}
            total += weighted

        for constraint in self.constraints:
            for cond in constraint.conditions:
                if cond in str(outcome):
                    violations.append(constraint.to_dict())

        overall = total / max(1, sum(self._weights.get(d, 0.5) for d in outcome))
        return {
            "overall": round(overall, 3),
            "dimensions": scores,
            "violations": violations,
            "conflict": self._detect_value_conflicts(outcome),
        }

    def _detect_value_conflicts(self, outcome: Dict[str, float]) -> List[Dict]:
        conflicts = []
        if "novelty" in outcome and "stability" in outcome:
            if outcome["novelty"] > 0.7 and outcome["stability"] > 0.7:
                conflicts.append({"type": "novelty_vs_stability",
                                  "severity": "medium"})
        if "simplicity" in outcome and "complexity" in outcome:
            if outcome["simplicity"] > 0.6 and outcome["complexity"] > 0.6:
                conflicts.append({"type": "simplicity_vs_complexity",
                                  "severity": "low"})
        return conflicts

    def signal(self, dimension: str, value: float, confidence: float = 0.5,
               source: str = "internal") -> None:
        self.signals.append(ValueSignal(
            dimension=dimension, value=value, confidence=confidence, source=source,
        ))
        recent = [s for s in self.signals[-20:] if s.dimension == dimension]
        if recent:
            avg = float(np.mean([s.value for s in recent]))
            self._weights[dimension] = max(0.1, min(1.0, avg * 0.3 + self._weights.get(dimension, 0.5) * 0.7))
        if len(self.signals) > 500:
            self.signals = self.signals[-200:]

    def add_constraint(self, principle: str, severity: str = "medium",
                       conditions: List[str] = None) -> str:
        cid = str(uuid.uuid4())[:8]
        self.constraints.append(EthicalConstraint(
            id=cid, principle=principle, severity=severity,
            conditions=conditions or [],
        ))
        return cid

    def get_state(self) -> Dict:
        return {
            "weights": self._weights,
            "active_constraints": len(self.constraints),
            "recent_signals": [s.to_dict() for s in self.signals[-10:]],
            "value_trends": {
                dim: round(float(np.mean([s.value for s in self.signals[-50:] if s.dimension == dim])), 3)
                for dim in set(s.dimension for s in self.signals[-50:])
            },
        }
