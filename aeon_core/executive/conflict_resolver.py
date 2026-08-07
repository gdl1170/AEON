from __future__ import annotations
import time
from enum import Enum
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class ArbitrationResult:
    winner: str = ""
    motivation: str = ""
    confidence: float = 0.0
    alternative: Optional[str] = None
    deferred_processes: list[str] = field(default_factory=list)
    explanation: str = ""


class ResolutionPolicy(Enum):
    HIGHEST_PRIORITY = "highest_priority"
    LOWEST_COST = "lowest_cost"
    HIGHEST_BENEFIT = "highest_benefit"
    BEST_RATIO = "best_ratio"
    OLDEST_FIRST = "oldest_first"
    POLICY_DRIVEN = "policy_driven"


class ConflictResolver:

    def __init__(self):
        self.resolution_policy: ResolutionPolicy = ResolutionPolicy.BEST_RATIO

    def resolve(
        self,
        candidates: list[dict],
        policy_priorities: dict[str, int],
        state: dict,
    ) -> ArbitrationResult:
        if not candidates:
            return ArbitrationResult()

        if len(candidates) == 1:
            c = candidates[0]
            return ArbitrationResult(
                winner=c["name"],
                motivation="Unico candidato disponibile",
                confidence=0.8,
                explanation=f"Eseguo {c['name']}: unico processo candidato.",
            )

        scored = self._score_candidates(candidates, policy_priorities, state)
        scored.sort(key=lambda x: x["score"], reverse=True)

        winner = scored[0]
        deferred = [s["name"] for s in scored[1:]]

        return ArbitrationResult(
            winner=winner["name"],
            motivation=winner["motivation"],
            confidence=winner["confidence"],
            deferred_processes=deferred,
            explanation=f"Risolto conflitto tra {[c['name'] for c in candidates]}. "
                        f"Scelto {winner['name']} (score={winner['score']:.2f}). "
                        f"Differiti: {deferred}.",
        )

    def _score_candidates(
        self,
        candidates: list[dict],
        policy_priorities: dict[str, int],
        state: dict,
    ) -> list[dict]:
        scored = []
        for c in candidates:
            policy_priority = policy_priorities.get(c["name"], 5)
            cost = c.get("estimated_cost", 0.2)
            benefit = c.get("expected_benefit", 0.3)
            ratio = benefit / max(cost, 0.01)
            motivation = c.get("motivation", "")

            if self.resolution_policy == ResolutionPolicy.HIGHEST_PRIORITY:
                score = 10 - policy_priority
            elif self.resolution_policy == ResolutionPolicy.LOWEST_COST:
                score = 1.0 - cost
            elif self.resolution_policy == ResolutionPolicy.HIGHEST_BENEFIT:
                score = benefit
            elif self.resolution_policy == ResolutionPolicy.BEST_RATIO:
                score = ratio * 0.6 + (10 - policy_priority) * 0.4
            elif self.resolution_policy == ResolutionPolicy.POLICY_DRIVEN:
                score = (10 - policy_priority) * 0.7 + benefit * 0.3
            else:
                score = ratio

            scored.append({
                "name": c["name"],
                "score": score,
                "motivation": motivation,
                "confidence": min(0.9, score / 10.0),
                "cost": cost,
                "benefit": benefit,
            })

        return scored

    def set_policy(self, policy: ResolutionPolicy):
        self.resolution_policy = policy

    def to_dict(self) -> dict:
        return {"resolution_policy": self.resolution_policy.value}
