from __future__ import annotations

from typing import Any, Optional

from core.utils import safe_confidence

# Confidence thresholds
_CONFIDENCE_HIGH = 0.85
_CONFIDENCE_MEDIUM = 0.60
_CONFIDENCE_LOW = 0.0


class ConfidenceGate:
    """Applies confidence thresholds to retrieved knowledge.

    Rules:
        > 0.85  → USE normally
        0.60-0.85 → USE with caution (reduce confidence)
        < 0.60  → REJECT
    """

    @staticmethod
    def evaluate(confidence: float) -> str:
        """Return the gate verdict for a raw confidence value."""
        c = safe_confidence(confidence)
        if c >= _CONFIDENCE_HIGH:
            return "accept"
        if c >= _CONFIDENCE_MEDIUM:
            return "caution"
        return "reject"

    @staticmethod
    def adjust_confidence(confidence: float, verdict: str) -> float:
        """Optionally adjust confidence based on gate verdict."""
        c = safe_confidence(confidence)
        if verdict == "accept":
            return min(1.0, c * 1.1)
        if verdict == "caution":
            return c * 0.85
        return c * 0.3

    @staticmethod
    def gate(item: Any, grounded_confidence: float) -> str:
        """Evaluate a single item against the confidence gate."""
        conf = safe_confidence(grounded_confidence)
        return ConfidenceGate.evaluate(conf)
