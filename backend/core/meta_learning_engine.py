from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Dict, List

import numpy as np


@dataclass
class LearningStrategy:
    id: str
    name: str
    description: str
    success_count: int
    failure_count: int
    total_applications: int
    avg_outcome: float
    confidence: float
    created_at: float
    last_used: float
    domain: str = "general"
    avg_response_time_ms: float = 0.0


@dataclass
class StrategyResult:
    strategy_id: str
    outcome: float
    response_time_ms: float
    context: str
    timestamp: float


class MetaLearningEngine:
    def __init__(self):
        self.strategies: Dict[str, LearningStrategy] = {}
        self.result_history: List[StrategyResult] = []
        self.learning_rate: float = 0.1
        self.exploration_rate: float = 0.2
        self.total_meta_learn_cycles: int = 0

        self._init_default_strategies()

    def _init_default_strategies(self) -> None:
        defaults = [
            ("pattern_matching", "Pattern matching",
             "Match against known patterns in memory", 0.6),
            ("analogical_reasoning", "Analogical reasoning",
             "Apply knowledge from similar domains", 0.5),
            ("trial_error", "Trial and error",
             "Generate and test multiple hypotheses", 0.4),
            ("decomposition", "Decomposition",
             "Break complex problems into sub-problems", 0.5),
            ("memory_recall", "Memory recall",
             "Retrieve similar past experiences", 0.7),
            ("concept_composition", "Concept composition",
             "Combine concepts to form new ideas", 0.3),
        ]
        for sid, name, desc, confidence in defaults:
            self.strategies[sid] = LearningStrategy(
                id=sid, name=name, description=desc,
                success_count=0, failure_count=0,
                total_applications=0, avg_outcome=0.5,
                confidence=confidence,
                created_at=time.time(),
                last_used=time.time(),
            )

    def record_outcome(self, strategy_id: str, outcome: float,
                       response_time_ms: float = 0.0,
                       context: str = "") -> None:
        strat = self.strategies.get(strategy_id)
        if strat is None:
            return

        strat.total_applications += 1
        strat.last_used = time.time()

        if outcome > 0.6:
            strat.success_count += 1
        else:
            strat.failure_count += 1

        total = strat.success_count + strat.failure_count
        strat.avg_outcome = (strat.avg_outcome * (total - 1) + outcome) / total
        strat.confidence = min(1.0, strat.success_count / max(total, 1))
        strat.avg_response_time_ms = (
            (strat.avg_response_time_ms * (total - 1) + response_time_ms) / total
        )

        self.result_history.append(StrategyResult(
            strategy_id=strategy_id, outcome=outcome,
            response_time_ms=response_time_ms,
            context=context[:100], timestamp=time.time(),
        ))
        if len(self.result_history) > 500:
            self.result_history = self.result_history[-300:]

    def select_strategy(self, domain: str = "general") -> str:
        self.total_meta_learn_cycles += 1

        if np.random.random() < self.exploration_rate:
            candidates = [sid for sid, s in self.strategies.items()
                          if s.total_applications < 5]
            if candidates:
                return np.random.choice(candidates)

        scored = []
        for sid, s in self.strategies.items():
            if s.domain != "general" and s.domain != domain:
                continue
            exploration_bonus = 0.1 if s.total_applications < 3 else 0
            score = s.avg_outcome * s.confidence + exploration_bonus
            scored.append((sid, score))

        if not scored:
            scored = [(sid, s.avg_outcome * s.confidence)
                      for sid, s in self.strategies.items()]

        scored.sort(key=lambda x: x[1], reverse=True)
        self.exploration_rate = max(0.05, self.exploration_rate * 0.999)
        return scored[0][0]

    def adapt_learning_rate(self, global_error: float) -> float:
        if global_error > 0.5:
            self.learning_rate = min(0.3, self.learning_rate + 0.02)
        elif global_error < 0.2:
            self.learning_rate = max(0.05, self.learning_rate - 0.01)
        return self.learning_rate

    def get_best_strategies(self, top_k: int = 3) -> List[Dict[str, Any]]:
        sorted_strats = sorted(
            self.strategies.values(),
            key=lambda s: s.avg_outcome * s.confidence,
            reverse=True,
        )
        return [
            {
                "id": s.id,
                "name": s.name,
                "success_rate": round(s.avg_outcome, 3),
                "confidence": round(s.confidence, 3),
                "total_uses": s.total_applications,
                "avg_response_time_ms": round(s.avg_response_time_ms, 1),
            }
            for s in sorted_strats[:top_k]
        ]

    def get_state(self) -> Dict[str, Any]:
        return {
            "learning_rate": round(self.learning_rate, 4),
            "exploration_rate": round(self.exploration_rate, 4),
            "total_cycles": self.total_meta_learn_cycles,
            "total_strategies": len(self.strategies),
            "total_results": len(self.result_history),
            "strategies": self.get_best_strategies(top_k=len(self.strategies)),
            "recent_results": [
                {
                    "strategy": r.strategy_id,
                    "outcome": round(r.outcome, 3),
                    "context": r.context[:40],
                }
                for r in self.result_history[-10:]
            ],
        }
