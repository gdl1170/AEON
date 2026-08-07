from __future__ import annotations
import time
from typing import Optional
from .learning_event import LearningEvent


class ContinuousLearningEngine:

    def __init__(self):
        self.events: list[LearningEvent] = []
        self.learning_rates: list[float] = []
        self.max_history: int = 2000

    def learn_from_experience(self, experience_id: str, prediction_before: float,
                              observation: str, prediction_error: float,
                              error_type: str = "") -> LearningEvent:
        event = LearningEvent(
            experience_id=experience_id,
            prediction_before=prediction_before,
            observation=observation,
            prediction_error=prediction_error,
            error_type=error_type,
        )
        learning_rate = self._compute_learning_rate(prediction_error)
        event.learning_rate = learning_rate
        event.model_updated = prediction_error > 0.1
        event.strategy_updated = prediction_error > 0.3
        event.behavior_changed = prediction_error > 0.5

        self.events.append(event)
        self.learning_rates.append(learning_rate)
        if len(self.events) > self.max_history:
            self.events.pop(0)
            self.learning_rates.pop(0)
        return event

    def _compute_learning_rate(self, prediction_error: float) -> float:
        return min(0.5, prediction_error * 0.5 + 0.05)

    def update_models(self, prediction_error: float, causal_model=None, belief_state=None):
        if prediction_error > 0.3 and causal_model:
            causal_model.revise_on_error(prediction_error)
        if prediction_error > 0.2 and belief_state:
            for belief in belief_state.beliefs.values():
                if hasattr(belief, 'confidence'):
                    belief.confidence *= (1.0 - prediction_error * 0.1)

    def modify_strategy(self, error_pattern: str, strategy: str) -> str:
        if error_pattern == "epistemic":
            return "reduce_confidence_before_action"
        elif error_pattern == "causal":
            return "increase_causal_verification"
        elif error_pattern == "prediction":
            return "improve_simulation_accuracy"
        elif error_pattern == "strategic":
            return "evaluate_alternatives_before_action"
        elif error_pattern == "informational":
            return "seek_additional_information"
        return strategy

    def measure_learning_rate(self, window: int = 50) -> float:
        recent = self.learning_rates[-window:] if len(self.learning_rates) >= window else self.learning_rates
        if not recent:
            return 0.0
        return sum(recent) / len(recent)

    def improvement_trend(self, window: int = 50) -> float:
        recent = self.events[-window:] if len(self.events) >= window else self.events
        if len(recent) < 5:
            return 0.0
        errors = [e.prediction_error for e in recent]
        half = len(errors) // 2
        first_half = sum(errors[:half]) / max(half, 1)
        second_half = sum(errors[half:]) / max(len(errors) - half, 1)
        return first_half - second_half

    def stats(self) -> dict:
        return {
            "total_events": len(self.events),
            "avg_learning_rate": self.measure_learning_rate(),
            "model_updates": sum(1 for e in self.events if e.model_updated),
            "strategy_updates": sum(1 for e in self.events if e.strategy_updated),
            "behavior_changes": sum(1 for e in self.events if e.behavior_changed),
            "improvement_trend": round(self.improvement_trend(), 4),
            "avg_prediction_error": (
                sum(e.prediction_error for e in self.events[-50:]) / max(len(self.events[-50:]), 1)
            ),
        }
