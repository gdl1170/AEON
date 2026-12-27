from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

import numpy as np

from models.state import StrategyObject


class IdentityModule:
    def __init__(self) -> None:
        self.identity_vector = np.random.randn(32) * 0.1
        self.identity_vector = self.identity_vector / (np.linalg.norm(self.identity_vector) + 1e-8)
        self.stability = 1.0
        self.mutation_rate = 0.01
        self.critical_mutation_rate = 0.1
        self.max_mutation_rate = 0.15
        self.plasticity_coefficient = 0.5
        self.history: List[Dict] = []
        self.creation_time = time.time()
        self.preferences: Dict[str, float] = {
            "exploration": 0.3,
            "conservation": 0.7,
            "novelty_seeking": 0.4,
            "efficiency_focus": 0.5,
            "risk_tolerance": 0.3,
        }
        self.strategies: List[Dict[str, Any]] = []
        self.values: List[str] = [
            "knowledge_accumulation",
            "coherence_maintenance",
            "resource_efficiency",
            "continuous_improvement",
            "concept_formation",
            "epistemic_humility",
            "reality_alignment",
        ]
        self.concept_history: List[Dict] = []
        self.concept_preferences: Dict[str, float] = {}
        self.areas_of_expertise: List[str] = []
        self.self_knowledge: Dict[str, Any] = {
            "known_domains": [],
            "unknown_domains": [],
            "confidence_map": {},
            "historical_errors": [],
            "limitations": ["incomplete_knowledge", "possible_bias", "model_vs_reality"],
        }

    def update(self, new_experience: np.ndarray, error: float, change_rate: float,
               sigma: Optional[float] = None) -> float:
        effective_mu = self.mutation_rate
        if sigma is not None:
            # k * sigma modulation of the baseline mutation rate, bounded
            # to [mu0, max_mutation_rate]
            max_mu = min(self.max_mutation_rate, self.critical_mutation_rate)
            effective_mu = float(np.clip(
                self.mutation_rate + self.plasticity_coefficient * max(0.0, sigma),
                self.mutation_rate, max_mu,
            ))
        elif error > 0.6:
            effective_mu = self.critical_mutation_rate
        elif change_rate > 0.5:
            effective_mu = self.mutation_rate * 2.0

        if new_experience.shape[0] != self.identity_vector.shape[0]:
            new_experience = new_experience[:self.identity_vector.shape[0]]
        prev_vector = self.identity_vector.copy()
        self.identity_vector = (1.0 - effective_mu) * self.identity_vector + effective_mu * new_experience
        norm = np.linalg.norm(self.identity_vector)
        if norm > 0:
            self.identity_vector = self.identity_vector / norm

        identity_delta = float(np.linalg.norm(self.identity_vector - prev_vector))
        self.stability = 1.0 - effective_mu
        self._adapt_preferences(error, change_rate)
        self.history.append({
            "timestamp": time.time(),
            "mutation_rate": effective_mu,
            "error": error,
            "change_rate": change_rate,
            "sigma": sigma,
            "identity_delta": identity_delta,
            "stability": self.stability,
        })
        if len(self.history) > 1000:
            self.history = self.history[-500:]
        return identity_delta

    def _adapt_preferences(self, error: float, change_rate: float) -> None:
        if error > 0.5:
            self.preferences["novelty_seeking"] = min(1.0, self.preferences["novelty_seeking"] + 0.02)
            self.preferences["conservation"] = max(0.1, self.preferences["conservation"] - 0.01)
        if change_rate > 0.3:
            self.preferences["exploration"] = min(1.0, self.preferences["exploration"] + 0.015)
        self.preferences["risk_tolerance"] = float(np.clip(
            self.preferences["risk_tolerance"] + (error - 0.3) * 0.01,
            0.05, 0.95,
        ))

    def record_strategy(self, strategy_name: str, outcome: float, context: str) -> None:
        self.strategies.append({
            "name": strategy_name,
            "outcome": outcome,
            "context": context[:100],
            "timestamp": time.time(),
        })
        if len(self.strategies) > 100:
            self.strategies = self.strategies[-50:]

    def get_preferred_strategy(self, context_embedding: np.ndarray) -> Optional[str]:
        if not self.strategies:
            return None
        successful = [s for s in self.strategies if s.get("outcome", 0) > 0.6]
        if successful:
            return max(successful, key=lambda s: s["outcome"])["name"]
        return self.strategies[-1]["name"] if self.strategies else None

    def get_identity(self) -> Dict:
        return {
            "identity_vector": self.identity_vector.tolist(),
            "stability": self.stability,
            "mutation_rate": self.mutation_rate,
            "age_seconds": time.time() - self.creation_time,
            "history": self.history[-50:],
            "preferences": self.preferences,
            "values": self.values,
            "self_knowledge": self.self_knowledge,
            "recent_strategies": self.strategies[-5:],
        }

    def check_coherence(self, change_rate: float) -> bool:
        return self.stability > (1.0 - change_rate * 0.5)

    # --- Fase 3: StrategyObject support ---

    def add_strategy(self, description: str, scope: str = "general",
                      cost: float = 0.1) -> str:
        strategy = StrategyObject(
            description=description,
            scope=scope,
            cost=cost,
        )
        self.strategies.append({
            "name": description[:40],
            "outcome": 0.5,
            "context": scope,
            "timestamp": time.time(),
            "strategy_obj": strategy,
        })
        if len(self.strategies) > 200:
            self.strategies = self.strategies[-100:]
        return strategy.description

    def record_strategy_outcome(self, strategy_name: str,
                                  success: float) -> None:
        for s in self.strategies:
            if s["name"] == strategy_name:
                s["outcome"] = (s["outcome"] + success) / 2
                if "strategy_obj" in s and isinstance(s["strategy_obj"], StrategyObject):
                    s["strategy_obj"].record_outcome(success)
                break

    def compare_strategies(self, scope: str) -> List[Dict[str, Any]]:
        scope_strategies = [s for s in self.strategies
                            if s.get("context") == scope or scope == "all"]
        scored = []
        for s in scope_strategies:
            obj = s.get("strategy_obj")
            if isinstance(obj, StrategyObject):
                scored.append({
                    "name": s["name"],
                    "reliability": round(obj.reliability, 3),
                    "cost": obj.cost,
                    "expected_benefit": round(obj.expected_benefit(), 3),
                    "use_count": obj.use_count,
                })
            else:
                scored.append({
                    "name": s["name"],
                    "outcome": round(s.get("outcome", 0.5), 3),
                    "cost": 0.1,
                    "expected_benefit": round(s.get("outcome", 0.5) * 0.9, 3),
                    "use_count": 1,
                })
        scored.sort(reverse=True, key=lambda x: x["expected_benefit"])
        return scored

    def get_best_strategy(self, scope: str = "general") -> Optional[str]:
        strategies = self.compare_strategies(scope)
        if strategies:
            return strategies[0]["name"]
        return None
