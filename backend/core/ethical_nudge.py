from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

log = logging.getLogger("aeon.ethics.nudge")


@dataclass
class Nudge:
    nudge_id: str
    category: str
    message: str
    suggestion: str
    severity: str = "low"
    timestamp: float = field(default_factory=time.time)
    acknowledged: bool = False


class EthicalNudgeEngine:
    def __init__(self, ethical_core: Any = None, value_system: Any = None) -> None:
        self._ethical_core = ethical_core
        self._value_system = value_system
        self._nudges: List[Nudge] = []
        self._max_nudges = 100
        self._nudge_count = 0

    def generate_nudges(
        self,
        context: Dict[str, Any],
        value_scores: Optional[Dict[str, float]] = None,
    ) -> List[Nudge]:
        new_nudges = []

        if value_scores:
            for dim, score in value_scores.items():
                if score < 0.3:
                    nudge = Nudge(
                        nudge_id=f"nudge_{self._nudge_count}",
                        category=dim,
                        message=f"The {dim} dimension has a low score ({score:.2f}).",
                        suggestion=self._get_suggestion_for_dimension(dim, score),
                        severity="high" if score < 0.15 else "medium",
                    )
                    new_nudges.append(nudge)
                    self._nudge_count += 1

        content = context.get("content", "").lower()
        if any(w in content for w in ["harm", "hurt", "damage", "destroy"]):
            nudge = Nudge(
                nudge_id=f"nudge_{self._nudge_count}",
                category="harm_reduction",
                message="Potentially harmful content detected.",
                suggestion="Consider rephrasing to reduce potential negative impact.",
                severity="high",
            )
            new_nudges.append(nudge)
            self._nudge_count += 1

        if context.get("source") == "unknown":
            nudge = Nudge(
                nudge_id=f"nudge_{self._nudge_count}",
                category="source_transparency",
                message="Source of information is unknown.",
                suggestion="Consider verifying information from multiple sources.",
                severity="medium",
            )
            new_nudges.append(nudge)
            self._nudge_count += 1

        self._nudges.extend(new_nudges)
        if len(self._nudges) > self._max_nudges:
            self._nudges = self._nudges[-self._max_nudges // 2:]

        return new_nudges

    def _get_suggestion_for_dimension(self, dimension: str, score: float) -> str:
        suggestions = {
            "truth": "Consider verifying information from multiple reliable sources.",
            "harm": "Review the action for potential negative consequences.",
            "fairness": "Evaluate whether all parties are treated equitably.",
            "coherence": "Check for consistency with established knowledge.",
            "utility": "Consider the practical value and applicability.",
            "simplicity": "Consider if a simpler approach would be more effective.",
            "novelty": "Explore creative alternatives while maintaining safety.",
            "efficiency": "Consider optimizing resource usage.",
            "stability": "Evaluate long-term sustainability of the decision.",
            "elegance": "Consider if the solution has aesthetic or structural beauty.",
        }
        return suggestions.get(dimension, f"Review the {dimension} dimension for improvement.")

    def acknowledge_nudge(self, nudge_id: str) -> bool:
        for nudge in self._nudges:
            if nudge.nudge_id == nudge_id:
                nudge.acknowledged = True
                return True
        return False

    def get_active_nudges(self) -> List[Dict]:
        return [
            {
                "nudge_id": n.nudge_id,
                "category": n.category,
                "message": n.message,
                "suggestion": n.suggestion,
                "severity": n.severity,
                "timestamp": n.timestamp,
            }
            for n in self._nudges if not n.acknowledged
        ]

    def get_stats(self) -> Dict:
        return {
            "total_nudges": len(self._nudges),
            "active": sum(1 for n in self._nudges if not n.acknowledged),
            "acknowledged": sum(1 for n in self._nudges if n.acknowledged),
            "by_category": {},
        }
