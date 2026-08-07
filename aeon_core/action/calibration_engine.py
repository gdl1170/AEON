from __future__ import annotations


class CalibrationEngine:

    def __init__(self):
        self.predictions: list[dict] = []
        self.max_history: int = 500

    def record_prediction(self, confidence: float, accuracy: float):
        self.predictions.append({
            "confidence": confidence,
            "accuracy": accuracy,
        })
        if len(self.predictions) > self.max_history:
            self.predictions.pop(0)

    def measure_prediction_accuracy(self, window: int = 50) -> float:
        recent = self.predictions[-window:] if len(self.predictions) >= window else self.predictions
        if not recent:
            return 0.0
        return sum(p["accuracy"] for p in recent) / max(len(recent), 1)

    def update_confidence_model(self) -> dict:
        if len(self.predictions) < 10:
            return {"calibration_error": 0.0, "bias": 0.0}
        recent = self.predictions[-50:]
        calibration_error = sum(
            abs(p["confidence"] - p["accuracy"]) for p in recent
        ) / max(len(recent), 1)
        bias = sum(
            p["confidence"] - p["accuracy"] for p in recent
        ) / max(len(recent), 1)
        return {
            "calibration_error": round(calibration_error, 4),
            "bias": round(bias, 4),
        }

    def detect_overconfidence(self, threshold: float = 0.2) -> dict:
        recent = self.predictions[-20:]
        if not recent:
            return {"overconfident": False, "avg_gap": 0.0}
        gaps = [p["confidence"] - p["accuracy"] for p in recent if p["confidence"] > 0.5]
        if not gaps:
            return {"overconfident": False, "avg_gap": 0.0}
        avg_gap = sum(gaps) / len(gaps)
        return {
            "overconfident": avg_gap > threshold,
            "avg_gap": round(avg_gap, 4),
        }

    def detect_underconfidence(self, threshold: float = 0.2) -> dict:
        recent = self.predictions[-20:]
        if not recent:
            return {"underconfident": False, "avg_gap": 0.0}
        gaps = [p["accuracy"] - p["confidence"] for p in recent if p["accuracy"] > 0.5]
        if not gaps:
            return {"underconfident": False, "avg_gap": 0.0}
        avg_gap = sum(gaps) / len(gaps)
        return {
            "underconfident": avg_gap > threshold,
            "avg_gap": round(avg_gap, 4),
        }

    def calibrate(self, confidence: float) -> float:
        if len(self.predictions) < 10:
            return confidence
        cal = self.update_confidence_model()
        bias = cal["bias"]
        calibrated = confidence - bias
        return max(0.0, min(1.0, calibrated))

    def stats(self) -> dict:
        return {
            "total_predictions": len(self.predictions),
            "avg_accuracy": self.measure_prediction_accuracy(),
            "calibration": self.update_confidence_model(),
            "overconfidence": self.detect_overconfidence(),
            "underconfidence": self.detect_underconfidence(),
        }
