from __future__ import annotations

import time
from typing import Dict, List, Tuple

import numpy as np

from models.state import EvaluatorOutput


class ErrorEvaluator:
    def __init__(self) -> None:
        self.error_history: List[float] = []
        self.doubt_history: List[float] = []
        self.feedback_log: List[Dict] = []

    _FALLBACK_PHRASES = [
        "don't have information", "Upload files or scan web",
        "Carica file o esegui una scansione web",
        "Non ho informazioni", "non ho informazioni",
        "I don't have information",
    ]

    def evaluate(self, question_embedding: np.ndarray, answer: str,
                 confidence: float) -> Tuple[float, float, float]:
        internal_consistency = self._check_internal_consistency(question_embedding, answer, confidence)
        confidence_gap = 1.0 - confidence
        history_factor = self._compute_history_factor()

        error = 1.0 - internal_consistency
        doubt = np.clip(confidence_gap * 0.5 + history_factor * 0.3 +
                        (1.0 - internal_consistency) * 0.2, 0.0, 1.0)

        self.error_history.append(error)
        self.doubt_history.append(doubt)
        if len(self.error_history) > 100:
            self.error_history = self.error_history[-50:]
            self.doubt_history = self.doubt_history[-50:]

        return error, doubt, internal_consistency

    def evaluate_full(self, question_embedding: np.ndarray, answer: str,
                      confidence: float) -> EvaluatorOutput:
        error, doubt, consistency = self.evaluate(question_embedding, answer, confidence)
        verdict = self.get_verdict(confidence, doubt)
        confidence_label = self._get_confidence_label(confidence)
        doubt_explanation = self._get_doubt_explanation(doubt, confidence, consistency)
        improvement_suggestion = self._get_improvement_suggestion(doubt, error)
        return EvaluatorOutput(
            confidence=confidence,
            doubt=doubt,
            consistency=consistency,
            verdict=verdict,
            confidence_label=confidence_label,
            doubt_explanation=doubt_explanation,
            improvement_suggestion=improvement_suggestion,
        )

    def _get_confidence_label(self, confidence: float) -> str:
        if confidence > 0.8:
            return "alta"
        elif confidence > 0.6:
            return "media"
        else:
            return "bassa"

    def _get_doubt_explanation(self, doubt: float, confidence: float, consistency: float) -> str:
        reasons = []
        if confidence < 0.4:
            reasons.append("confidenza neurale molto bassa")
        elif confidence < 0.6:
            reasons.append("confidenza neurale moderata")
        if consistency < 0.5:
            reasons.append("bassa consistenza interna della risposta")
        if doubt > 0.6:
            reasons.append("dubbio elevato dovuto a storico errori recenti")
        if not reasons:
            reasons.append("parametri nella norma ma con margine di miglioramento")
        return "; ".join(reasons[:2])

    def _get_improvement_suggestion(self, doubt: float, error: float) -> str:
        if doubt > 0.6 or error > 0.5:
            return "Carica documenti o esegui scansioni web sull'argomento per migliorare la conoscenza."
        elif doubt > 0.3:
            return "Fai più domande correlate per aiutare la rete a specializzarsi."
        return "La conoscenza è sufficiente. Continua a interagire per rafforzare i pattern."

    def _check_internal_consistency(self, embedding: np.ndarray, answer: str, confidence: float) -> float:
        words = answer.lower().split()
        if not words:
            return 0.1

        is_fallback = any(p in answer.lower() for p in self._FALLBACK_PHRASES)

        word_count = len(words)
        length_score = min(1.0, word_count / 40.0)

        confidence_boost = confidence * 0.3

        if is_fallback:
            return 0.15 + confidence_boost * 0.2

        consistency = 0.4 + length_score * 0.3 + confidence_boost
        return float(np.clip(consistency, 0.1, 0.95))

    def _compute_history_factor(self) -> float:
        if len(self.error_history) < 3:
            return 0.0
        recent = self.error_history[-3:]
        trend = recent[-1] - recent[0]
        return max(0.0, trend)

    def receive_feedback(self, question_id: str, rating: float) -> None:
        self.feedback_log.append({
            "question_id": question_id,
            "rating": rating,
            "timestamp": time.time(),
        })
        error_adjustment = 1.0 - (rating / 5.0)
        if self.error_history:
            self.error_history[-1] = (self.error_history[-1] + error_adjustment) / 2.0

    def get_verdict(self, confidence: float, doubt: float) -> str:
        if confidence > 0.8 and doubt < 0.2:
            return "certain"
        elif confidence > 0.6 and doubt < 0.4:
            return "probable"
        elif confidence > 0.3 and doubt < 0.6:
            return "doubtful"
        else:
            return "needs_verification"

    def get_state(self) -> Dict:
        return {
            "avg_error": np.mean(self.error_history) if self.error_history else 0.0,
            "avg_doubt": np.mean(self.doubt_history) if self.doubt_history else 0.0,
            "error_trend": self.error_history[-10:] if self.error_history else [],
            "doubt_trend": self.doubt_history[-10:] if self.doubt_history else [],
            "total_feedback": len(self.feedback_log),
        }
