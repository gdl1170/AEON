from __future__ import annotations
import time
import math
from typing import Optional
from .reality_observation import RealityObservation


class RealityInterface:

    def __init__(self):
        self.observations: list[RealityObservation] = []
        self.prediction_errors: list[float] = []
        self.model_accuracy: float = 0.5
        self.max_history: int = 1000

    def observe(self, source: str, measurement: str, context: dict = None, confidence: float = 0.5) -> RealityObservation:
        obs = RealityObservation(
            source=source,
            measurement=measurement,
            context=context or {},
            confidence=confidence,
        )
        self.observations.append(obs)
        if len(self.observations) > self.max_history:
            self.observations.pop(0)
        return obs

    def measure(self, source: str, property_name: str) -> Optional[RealityObservation]:
        recent = [o for o in self.observations[-50:] if o.source == source]
        if not recent:
            return None
        return recent[-1]

    def compare_prediction(self, predicted: str, observed: str) -> float:
        if not predicted or not observed:
            return 0.0
        pred_set = set(predicted.lower().split())
        obs_set = set(observed.lower().split())
        if not pred_set and not obs_set:
            return 1.0
        if not pred_set or not obs_set:
            return 0.0
        intersection = pred_set & obs_set
        union = pred_set | obs_set
        similarity = len(intersection) / max(len(union), 1)
        error = 1.0 - similarity
        self.prediction_errors.append(error)
        if len(self.prediction_errors) > self.max_history:
            self.prediction_errors.pop(0)
        self.model_accuracy = 1.0 - (sum(self.prediction_errors[-50:]) / max(len(self.prediction_errors[-50:]), 1))
        return error

    def validate_model(self, threshold: float = 0.3) -> dict:
        if len(self.prediction_errors) < 5:
            return {"valid": True, "avg_error": 0.0, "confidence": self.model_accuracy}
        recent_errors = self.prediction_errors[-20:]
        avg_error = sum(recent_errors) / len(recent_errors)
        return {
            "valid": avg_error < threshold,
            "avg_error": round(avg_error, 4),
            "confidence": round(self.model_accuracy, 4),
            "observations_count": len(self.observations),
        }

    def update_world_model(self, causal_model) -> dict:
        if len(self.prediction_errors) < 3:
            return {"updated": False, "reason": "insufficient_data"}
        model_check = self.validate_model()
        if not model_check["valid"]:
            if hasattr(causal_model, 'revise_on_error'):
                causal_model.revise_on_error(model_check["avg_error"])
            return {"updated": True, "trigger": "high_error", "avg_error": model_check["avg_error"]}
        return {"updated": False, "reason": "model_valid"}

    def stats(self) -> dict:
        return {
            "total_observations": len(self.observations),
            "model_accuracy": round(self.model_accuracy, 4),
            "avg_prediction_error": round(sum(self.prediction_errors[-50:]) / max(len(self.prediction_errors[-50:]), 1), 4) if self.prediction_errors else 0.0,
            "validated": self.validate_model(),
        }
