from __future__ import annotations
import time
from typing import Optional


class CognitiveGrowthIndex:

    def __init__(self):
        self.snapshots: list[dict] = []

    def record(self, fitness_score: float, state: dict):
        self.snapshots.append({
            "timestamp": time.time(),
            "fitness": fitness_score,
            "state_snapshot": {
                "knowledge_objects": state.get("object_count", 0),
                "beliefs_total": state.get("beliefs_total", 0),
                "understanding_avg_level": state.get("understanding_avg_level", 0.0),
                "simulation_accuracy": state.get("simulation_prediction_accuracy", 0.0),
                "calibration_error": state.get("calibration_error", 0.0),
                "identity_stability": state.get("identity_stability", 1.0),
            },
        })
        if len(self.snapshots) > 1000:
            self.snapshots.pop(0)

    def growth_rate(self, window: int = 2) -> float:
        if len(self.snapshots) < window + 1:
            return 0.0
        recent = self.snapshots[-window:]
        if len(recent) < 2:
            return 0.0
        delta_fitness = recent[-1]["fitness"] - recent[0]["fitness"]
        delta_time = max(recent[-1]["timestamp"] - recent[0]["timestamp"], 0.001)
        return round(delta_fitness / delta_time, 6)

    def cgi(self) -> dict:
        if len(self.snapshots) < 2:
            return {"cgi": 0.0, "direction": "stable"}
        first = self.snapshots[0]["fitness"]
        last = self.snapshots[-1]["fitness"]
        total_time = max(self.snapshots[-1]["timestamp"] - self.snapshots[0]["timestamp"], 0.001)
        index = round((last - first) / total_time, 6)
        direction = "improving" if index > 0 else "degrading" if index < 0 else "stable"
        return {"cgi": index, "direction": direction}

    def dimension_growth(self) -> dict:
        if len(self.snapshots) < 2:
            return {}
        first = self.snapshots[0]["state_snapshot"]
        last = self.snapshots[-1]["state_snapshot"]
        deltas = {}
        for key in first:
            delta = last.get(key, 0.0) - first.get(key, 0.0)
            deltas[key] = round(delta, 4)
        return deltas

    def stats(self) -> dict:
        return {
            "total_snapshots": len(self.snapshots),
            "cgi": self.cgi(),
            "growth_rate": self.growth_rate(),
            "dimension_growth": self.dimension_growth(),
        }
