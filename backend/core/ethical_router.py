from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional

from core.error_handling import log_silent_error

log = logging.getLogger("aeon.ethics")


class EthicalVerdict(str, Enum):
    APPROVED = "approved"
    WARNING = "warning"
    BLOCKED = "blocked"
    ESCALATED = "escalated"
    NUDGED = "nudged"


@dataclass
class EthicalAssessment:
    verdict: EthicalVerdict
    principle_violations: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    nudges: List[str] = field(default_factory=list)
    confidence: float = 0.0
    timestamp: float = field(default_factory=time.time)
    details: Dict[str, Any] = field(default_factory=dict)


class EthicalRouter:
    def __init__(self, ethical_core: Any = None, value_system: Any = None) -> None:
        self._ethical_core = ethical_core
        self._value_system = value_system
        self._assessment_history: List[EthicalAssessment] = []
        self._max_history = 200
        self._blocked_keywords: List[str] = [
            "harm", "exploit", "manipulate", "deceive", "steal",
            "hurt", "damage", "destroy", "attack", "violate",
        ]
        self._nudge_thresholds: Dict[str, float] = {
            "truth": 0.3,
            "harm": 0.4,
            "coherence": 0.3,
            "fairness": 0.3,
        }

    def assess_decision(
        self,
        action: str,
        context: Dict[str, Any],
        value_scores: Optional[Dict[str, float]] = None,
    ) -> EthicalAssessment:
        violations = []
        warnings = []
        nudges = []

        content = context.get("content", "").lower()
        for kw in self._blocked_keywords:
            if kw in content:
                violations.append(f"blocked_keyword:{kw}")

        if value_scores:
            for dim, score in value_scores.items():
                if score < 0.2:
                    warnings.append(f"low_{dim}:{score:.2f}")

        if self._value_system:
            try:
                eval_result = self._value_system.evaluate(value_scores or {})
                overall = eval_result.get("overall", 0.5)
                if overall < 0.3:
                    violations.append(f"low_value_score:{overall:.2f}")
                elif overall < 0.5:
                    warnings.append(f"borderline_value_score:{overall:.2f}")
                conflicts = eval_result.get("conflicts", [])
                for conflict in conflicts:
                    nudges.append(f"value_conflict:{conflict}")
            except Exception as exc:
                log_silent_error("ethical_router", "internal", exc=exc)

        if self._ethical_core:
            try:
                phase2 = {"raw_objects": [{"content": context.get("content", ""), "action": action}]}
                experience = {}
                core_result = self._ethical_core.evaluate(phase2, experience)
                if core_result.get("blocked"):
                    violations.append("ethical_core:blocked")
                for w in core_result.get("warnings", []):
                    warnings.append(f"core:{w}")
            except Exception as exc:
                log_silent_error("ethical_router", "internal", exc=exc)

        if violations:
            verdict = EthicalVerdict.BLOCKED
        elif warnings:
            verdict = EthicalVerdict.WARNING
        elif nudges:
            verdict = EthicalVerdict.NUDGED
        else:
            verdict = EthicalVerdict.APPROVED

        assessment = EthicalAssessment(
            verdict=verdict,
            principle_violations=violations,
            warnings=warnings,
            nudges=nudges,
            confidence=1.0 - (len(violations) * 0.3 + len(warnings) * 0.1),
            details={"action": action, "value_scores": value_scores},
        )

        self._assessment_history.append(assessment)
        if len(self._assessment_history) > self._max_history:
            self._assessment_history = self._assessment_history[-self._max_history // 2:]

        return assessment

    def get_nudge_suggestions(self, assessment: EthicalAssessment) -> List[str]:
        suggestions = []
        for nudge in assessment.nudges:
            if "truth" in nudge:
                suggestions.append("Consider verifying the information from multiple sources.")
            elif "harm" in nudge:
                suggestions.append("Consider the potential impact on affected parties.")
            elif "coherence" in nudge:
                suggestions.append("The decision may conflict with existing knowledge.")
            elif "fairness" in nudge:
                suggestions.append("Consider whether this treats all parties equitably.")
        for warning in assessment.warnings:
            if "low_" in warning:
                dim = warning.split(":")[0].replace("low_", "")
                suggestions.append(f"The {dim} dimension score is below threshold.")
        return suggestions

    def get_stats(self) -> Dict:
        total = len(self._assessment_history)
        if total == 0:
            return {"total": 0}
        verdicts = {}
        for a in self._assessment_history:
            v = a.verdict.value
            verdicts[v] = verdicts.get(v, 0) + 1
        return {
            "total": total,
            "verdicts": verdicts,
            "avg_confidence": sum(a.confidence for a in self._assessment_history) / total,
            "total_violations": sum(len(a.principle_violations) for a in self._assessment_history),
            "total_nudges": sum(len(a.nudges) for a in self._assessment_history),
        }
