from __future__ import annotations
import math
from typing import Optional
from .benchmark_result import BenchmarkResult, EvaluationDimension


class CognitiveEvaluationEngine:

    def __init__(self):
        self.results: list[BenchmarkResult] = []
        self.max_history: int = 500

    def evaluate(self, state: dict) -> BenchmarkResult:
        scores = {}

        knowledge = state.get("average_confidence", 0.5)
        scores["knowledge"] = round(knowledge, 4)

        beliefs_total = state.get("beliefs_total", 1)
        beliefs_supported = state.get("beliefs_supported", 0)
        scores["belief"] = round(beliefs_supported / max(beliefs_total, 1), 4)

        understanding = state.get("understanding_avg_level", 0.5)
        scores["understanding"] = round(understanding, 4)

        prediction_accuracy = state.get("simulation_prediction_accuracy", 0.5)
        scores["simulation"] = round(prediction_accuracy, 4)

        self_awareness = state.get("awareness_avg_confidence", 0.5) * state.get("identity_stability", 1.0)
        scores["metacognition"] = round(min(1.0, self_awareness), 4)

        evo_learning = state.get("evo_learning_efficiency", 0.5)
        adaptation = (evo_learning + (1.0 - state.get("error_rate", 0.0))) * 0.5
        scores["adaptation"] = round(min(1.0, adaptation), 4)

        identity = state.get("identity_stability", 1.0)
        scores["identity"] = round(identity, 4)

        weights = {
            "knowledge": 0.20,
            "belief": 0.15,
            "understanding": 0.15,
            "simulation": 0.15,
            "metacognition": 0.15,
            "adaptation": 0.10,
            "identity": 0.10,
        }
        overall = sum(scores.get(k, 0.0) * w for k, w in weights.items())
        overall = round(min(1.0, max(0.0, overall)), 4)

        result = BenchmarkResult(
            scores=scores,
            overall=overall,
            details={
                "weights": weights,
                "formula": "weighted_sum",
            },
        )
        self.results.append(result)
        if len(self.results) > self.max_history:
            self.results.pop(0)
        return result

    def compare(self, id1: str, id2: str) -> dict:
        r1 = next((r for r in self.results if r.result_id == id1), None)
        r2 = next((r for r in self.results if r.result_id == id2), None)
        if not r1 or not r2:
            return {"error": "Result not found"}
        deltas = {}
        for dim in r1.scores:
            deltas[dim] = round(r2.scores.get(dim, 0.0) - r1.scores.get(dim, 0.0), 4)
        deltas["overall"] = round(r2.overall - r1.overall, 4)
        return deltas

    def trend(self, window: int = 10) -> dict:
        recent = self.results[-window:] if len(self.results) >= window else self.results
        if len(recent) < 2:
            return {"trend": "insufficient_data"}
        first = recent[0]
        last = recent[-1]
        deltas = {}
        for dim in first.scores:
            deltas[dim] = round(last.scores.get(dim, 0.0) - first.scores.get(dim, 0.0), 4)
        deltas["overall"] = round(last.overall - first.overall, 4)
        direction = "improving" if deltas["overall"] > 0 else "degrading" if deltas["overall"] < 0 else "stable"
        return {"trend": direction, "delta": deltas}

    def latest(self) -> Optional[BenchmarkResult]:
        return self.results[-1] if self.results else None

    def stats(self) -> dict:
        if not self.results:
            return {"total_evaluations": 0}
        latest_result = self.latest()
        return {
            "total_evaluations": len(self.results),
            "latest_overall": latest_result.overall if latest_result else 0.0,
            "latest_scores": latest_result.scores if latest_result else {},
            "trend": self.trend(),
        }
