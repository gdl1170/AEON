from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

import numpy as np

from core.evolutionary_memory import EvolutionaryMemory


class ReflectionModule:
    def __init__(self, memory: EvolutionaryMemory) -> None:
        self.memory = memory
        self.reflection_history: List[Dict[str, Any]] = []
        self.cycle_count = 0
        self.insights: List[str] = []

    def reflect(self, error_history: List[float], doubt_history: List[float],
                avg_confidence: float, neuron_count: int, connection_count: int,
                vocab_size: int, progression_composite: float,
                autonomy_level: float, goals: List[Dict[str, Any]]) -> Dict[str, Any]:
        self.cycle_count += 1
        errors = self._analyze_errors(error_history)
        knowledge = self._analyze_knowledge(vocab_size, neuron_count)
        strategies = self._analyze_strategies(avg_confidence, progression_composite)
        improvements = self._identify_improvements(
            errors, knowledge, strategies, autonomy_level, goals,
        )

        reflection = {
            "timestamp": time.time(),
            "cycle": self.cycle_count,
            "error_analysis": errors,
            "knowledge_analysis": knowledge,
            "strategy_analysis": strategies,
            "improvements": improvements,
        }
        self.reflection_history.append(reflection)
        if len(self.reflection_history) > 100:
            self.reflection_history = self.reflection_history[-50:]

        if improvements and improvements[0]["impact"] > 0.5:
            insight = (f"Cycle {self.cycle_count}: {improvements[0]['area']} — "
                       f"{improvements[0]['suggestion'][:60]}")
            if insight not in self.insights:
                self.insights.append(insight)
        if len(self.insights) > 50:
            self.insights = self.insights[-25:]

        return reflection

    def _analyze_errors(self, error_history: List[float]) -> Dict[str, Any]:
        if len(error_history) < 3:
            return {"trend": "insufficient_data", "avg_error": 0.0, "volatility": 0.0}
        recent = error_history[-10:] if len(error_history) >= 10 else error_history
        trend = recent[-1] - recent[0]
        avg = float(np.mean(recent))
        volatility = float(np.std(recent))
        return {
            "trend": "improving" if trend < -0.05 else "worsening" if trend > 0.05 else "stable",
            "avg_error": round(avg, 4),
            "volatility": round(volatility, 4),
            "direction": round(trend, 4),
        }

    def _analyze_knowledge(self, vocab_size: int, neuron_count: int) -> Dict[str, Any]:
        return {
            "vocab_size": vocab_size,
            "neuron_count": neuron_count,
            "consolidated_count": len(self.memory.consolidated.items),
            "ephemeral_count": len(self.memory.ephemeral.items),
            "knowledge_state": "growing" if vocab_size > 50 else "initial",
        }

    def _analyze_strategies(self, avg_confidence: float,
                             progression_composite: float) -> Dict[str, Any]:
        return {
            "avg_confidence": round(avg_confidence, 4),
            "progression": round(progression_composite, 4),
            "need_new_strategies": progression_composite < 0.3,
            "confidence_stable": avg_confidence > 0.5,
        }

    def _identify_improvements(self, error_analysis: Dict, knowledge_analysis: Dict,
                                strategy_analysis: Dict, autonomy_level: float,
                                goals: List[Dict]) -> List[Dict[str, Any]]:
        improvements = []
        if error_analysis.get("trend") == "worsening":
            improvements.append({
                "area": "error_handling",
                "suggestion": "Review recent strategies — errors are increasing",
                "impact": 0.8,
            })
        if knowledge_analysis.get("consolidated_count", 0) < 5:
            improvements.append({
                "area": "knowledge_base",
                "suggestion": "Consolidate more knowledge from interactions",
                "impact": 0.6,
            })
        if strategy_analysis.get("need_new_strategies"):
            improvements.append({
                "area": "strategy_creation",
                "suggestion": "Progression is low — experiment with new approaches",
                "impact": 0.7,
            })
        if not goals:
            improvements.append({
                "area": "goal_setting",
                "suggestion": "No active goals — derive goals from current state",
                "impact": 0.5,
            })
        if autonomy_level < 0.3:
            improvements.append({
                "area": "autonomy",
                "suggestion": "Focus on building reliable knowledge to increase autonomy",
                "impact": 0.4,
            })
        return improvements

    def get_state(self) -> Dict[str, Any]:
        recent = self.reflection_history[-3:] if self.reflection_history else []
        return {
            "total_reflections": self.cycle_count,
            "recent_reflections": recent,
            "insights": self.insights[-10:],
            "last_reflection": recent[-1] if recent else None,
        }
