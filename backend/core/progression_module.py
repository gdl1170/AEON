from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

import numpy as np

from core.evolutionary_memory import EvolutionaryMemory
from models.state import ProgressionVector, ProgressionVectorAdvanced


class ProgressionModule:
    def __init__(self, memory: EvolutionaryMemory) -> None:
        self.memory = memory
        self.history: List[ProgressionVectorAdvanced] = []
        self.current = ProgressionVectorAdvanced(
            knowledge_growth=0.1,
            problem_solving=0.1,
            adaptation_rate=0.1,
            efficiency=0.1,
            strategy_creation=0.1,
            identity_development=0.1,
            creativity=0.1,
        )
        self.creation_time = time.time()

    def update(self, knowledge_growth: float, problem_solving: float,
               adaptation_rate: float, efficiency: float,
               strategy_creation: float,
               identity_development: float = 0.1,
               creativity: float = 0.1) -> ProgressionVectorAdvanced:
        alpha = 0.3
        self.current = ProgressionVectorAdvanced(
            knowledge_growth=(1 - alpha) * self.current.knowledge_growth + alpha * knowledge_growth,
            problem_solving=(1 - alpha) * self.current.problem_solving + alpha * problem_solving,
            adaptation_rate=(1 - alpha) * self.current.adaptation_rate + alpha * adaptation_rate,
            efficiency=(1 - alpha) * self.current.efficiency + alpha * efficiency,
            strategy_creation=(1 - alpha) * self.current.strategy_creation + alpha * strategy_creation,
            identity_development=(1 - alpha) * self.current.identity_development + alpha * identity_development,
            creativity=(1 - alpha) * self.current.creativity + alpha * creativity,
        )
        self.history.append(self.current)
        if len(self.history) > 500:
            self.history = self.history[-300:]
        return self.current

    def compute_from_metrics(self, neuron_count: int, connection_count: int,
                              avg_confidence: float, avg_doubt: float,
                              total_questions: int, vocab_size: int,
                              total_errors: float,
                              identity_stability: float = 0.5,
                              exploration_level: float = 0.3) -> ProgressionVectorAdvanced:
        knowledge_growth = min(1.0, vocab_size / 500.0)
        problem_solving = min(1.0, connection_count / max(neuron_count * 2, 1))
        adaptation_rate = 1.0 - avg_doubt
        efficiency = avg_confidence * (1.0 - min(1.0, total_errors / max(total_questions, 1)))
        strategy_creation = min(1.0, len(self.memory.consolidated.items) / 50.0)
        identity_development = min(1.0, identity_stability * (1.0 + avg_confidence) / 2)
        creativity = min(1.0, exploration_level * 0.5 + (1.0 - avg_doubt) * 0.3 + strategy_creation * 0.2)

        return self.update(
            knowledge_growth=knowledge_growth,
            problem_solving=float(problem_solving),
            adaptation_rate=float(adaptation_rate),
            efficiency=float(efficiency),
            strategy_creation=strategy_creation,
            identity_development=identity_development,
            creativity=creativity,
        )

    def get_growth_rate(self) -> float:
        if len(self.history) < 2:
            return 0.0
        recent = self.history[-10:] if len(self.history) >= 10 else self.history
        if len(recent) < 2:
            return 0.0
        first = recent[0].composite()
        last = recent[-1].composite()
        return (last - first) / max(len(recent), 1)

    def get_state(self) -> Dict[str, Any]:
        recent = self.history[-20:] if self.history else []
        return {
            "current": {
                "knowledge_growth": round(float(self.current.knowledge_growth), 4),
                "problem_solving": round(float(self.current.problem_solving), 4),
                "adaptation_rate": round(float(self.current.adaptation_rate), 4),
                "efficiency": round(float(self.current.efficiency), 4),
                "strategy_creation": round(float(self.current.strategy_creation), 4),
                "identity_development": round(float(self.current.identity_development), 4),
                "creativity": round(float(self.current.creativity), 4),
                "composite": round(float(self.current.composite()), 4),
            },
            "growth_rate": round(float(self.get_growth_rate()), 4),
            "history": [
                {
                    "knowledge_growth": round(float(v.knowledge_growth), 4),
                    "problem_solving": round(float(v.problem_solving), 4),
                    "adaptation_rate": round(float(v.adaptation_rate), 4),
                    "efficiency": round(float(v.efficiency), 4),
                    "strategy_creation": round(float(v.strategy_creation), 4),
                    "identity_development": round(float(v.identity_development), 4),
                    "creativity": round(float(v.creativity), 4),
                    "composite": round(float(v.composite()), 4),
                    "timestamp": v.timestamp,
                }
                for v in recent
            ],
            "age_seconds": time.time() - self.creation_time,
        }
