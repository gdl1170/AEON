from __future__ import annotations
from typing import Optional
from .cognitive_error import CognitiveError, ErrorType


class ErrorAnalyzer:

    def __init__(self):
        self.errors: list[CognitiveError] = []
        self.max_history: int = 2000

    def record_error(self, error_type: ErrorType, cause: str, description: str,
                     impact: float = 0.0, correction: str = "",
                     prevention: str = "", context: dict = None) -> CognitiveError:
        error = CognitiveError(
            error_type=error_type,
            cause=cause,
            description=description,
            impact=impact,
            correction=correction,
            prevention_strategy=prevention,
            context=context or {},
        )
        self.errors.append(error)
        if len(self.errors) > self.max_history:
            self.errors.pop(0)
        return error

    def by_type(self, error_type: ErrorType) -> list[CognitiveError]:
        return [e for e in self.errors if e.error_type == error_type]

    def recent(self, n: int = 10) -> list[CognitiveError]:
        return self.errors[-n:]

    def high_impact(self, threshold: float = 0.5) -> list[CognitiveError]:
        return [e for e in self.errors if e.impact >= threshold]

    def unresolved(self) -> list[CognitiveError]:
        return [e for e in self.errors if not e.resolved]

    def resolve(self, error_id: str, correction: str = ""):
        for e in self.errors:
            if e.error_id == error_id:
                e.resolved = True
                if correction:
                    e.correction = correction
                break

    def classify(self, prediction_error: float, confidence: float,
                 causal_accuracy: float, action_success: bool) -> ErrorType:
        if prediction_error > 0.5 and causal_accuracy < 0.3:
            return ErrorType.CAUSAL
        if confidence > 0.7 and prediction_error > 0.4:
            return ErrorType.EPISTEMIC
        if prediction_error > 0.3:
            return ErrorType.PREDICTION
        if not action_success:
            return ErrorType.STRATEGIC
        if prediction_error < 0.2 and confidence < 0.3:
            return ErrorType.INFORMATIONAL
        return ErrorType.IDENTITY

    def most_frequent_type(self, window: int = 100) -> Optional[ErrorType]:
        recent = self.errors[-window:] if len(self.errors) >= window else self.errors
        if not recent:
            return None
        counts = {}
        for e in recent:
            counts[e.error_type] = counts.get(e.error_type, 0) + 1
        return max(counts, key=counts.get)

    def error_rate(self, window: int = 100) -> float:
        recent = self.errors[-window:] if len(self.errors) >= window else self.errors
        if not recent:
            return 0.0
        return len(recent) / max(window, 1)

    def stats(self) -> dict:
        if not self.errors:
            return {"total_errors": 0, "error_rate": 0.0}
        type_counts = {}
        for e in self.errors:
            type_counts[e.error_type.value] = type_counts.get(e.error_type.value, 0) + 1
        return {
            "total_errors": len(self.errors),
            "by_type": type_counts,
            "unresolved": len(self.unresolved()),
            "high_impact": len(self.high_impact()),
            "error_rate": self.error_rate(),
            "most_frequent": self.most_frequent_type().value if self.most_frequent_type() else "",
        }
