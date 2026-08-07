from __future__ import annotations

import logging
import time
import uuid
from typing import Any, Dict, List, Optional

from models.lil_models import LinguisticFeedbackType, LinguisticStrategy

log = logging.getLogger("aeon.lil.feedback")

_ACTION_BY_FEEDBACK = {
    LinguisticFeedbackType.GOOD: "reinforce_current",
    LinguisticFeedbackType.MISUNDERSTOOD: "rephrase_with_clearer_terms",
    LinguisticFeedbackType.TOO_COMPLEX: "simplify_language",
    LinguisticFeedbackType.TOO_VAGUE: "increase_precision",
    LinguisticFeedbackType.TOO_LONG: "shorten_response",
    LinguisticFeedbackType.HALLUCINATED: "reduce_assertion_confidence",
    LinguisticFeedbackType.OFF_TOPIC: "recenter_on_question",
}

_DESCRIPTION = {
    LinguisticFeedbackType.GOOD: "Keep the same formulation and confidence calibration.",
    LinguisticFeedbackType.MISUNDERSTOOD: "Rephrase using clearer, more explicit terms; lower the register.",
    LinguisticFeedbackType.TOO_COMPLEX: "Use simpler sentences, shorter clauses, more common words.",
    LinguisticFeedbackType.TOO_VAGUE: "Add concrete details, numbers and named entities.",
    LinguisticFeedbackType.TOO_LONG: "Cut secondary clauses; keep only the main claim.",
    LinguisticFeedbackType.HALLUCINATED: "Downgrade certainty markers and only assert supported propositions.",
    LinguisticFeedbackType.OFF_TOPIC: "Anchor the reply to the question's own terms.",
}

_VARIANTS = {
    "it": {
        LinguisticFeedbackType.TOO_COMPLEX: [
            "Semplifica: una frase, un'idea per volta.",
            "Usa parole più comuni e frasi brevi.",
        ],
        LinguisticFeedbackType.MISUNDERSTOOD: [
            "Riformula con parole esplicite e un esempio.",
            "Ripeti in modo più diretto, senza incisi.",
        ],
        LinguisticFeedbackType.TOO_VAGUE: [
            "Aggiungi un dato concreto e una fonte.",
            "Precisa l'oggetto e il contesto.",
        ],
    },
    "en": {
        LinguisticFeedbackType.TOO_COMPLEX: [
            "Simplify: one sentence, one idea at a time.",
            "Use common words and short sentences.",
        ],
        LinguisticFeedbackType.MISUNDERSTOOD: [
            "Rephrase with explicit words and an example.",
            "Say it again more directly, without asides.",
        ],
        LinguisticFeedbackType.TOO_VAGUE: [
            "Add one concrete fact and a source.",
            "Specify the subject and the context.",
        ],
    },
}


class FeedbackLearner:
    """Learns from user feedback ("non hai capito") and remembers which
    linguistic strategy worked, per language."""

    def __init__(self) -> None:
        self._strategies: Dict[str, LinguisticStrategy] = {}
        self._response_strategies: Dict[str, Dict[str, Any]] = {}
        self._feedback_log: List[Dict[str, Any]] = []
        self._max_log = 500
        self._alpha = 0.2

    def register_response(self, response_id: str, strategy: Dict[str, Any]) -> None:
        self._response_strategies[response_id] = dict(strategy)

    def record_feedback(
        self,
        response_id: str,
        feedback_type: LinguisticFeedbackType,
        rating: float = 0.5,
        language: str = "it",
    ) -> Dict[str, Any]:
        strategy = self._get_or_create_strategy(feedback_type, language)
        strategy.times_used += 1
        strategy.effectiveness = strategy.effectiveness * (1 - self._alpha) + max(0.0, min(1.0, rating)) * self._alpha
        strategy.last_used = time.time()
        used_strategy = self._response_strategies.get(response_id, {})
        entry = {
            "response_id": response_id,
            "feedback_type": feedback_type.value,
            "rating": round(float(rating), 4),
            "language": language,
            "strategy_id": strategy.strategy_id,
            "strategy_action": strategy.action,
            "response_goal": used_strategy.get("goal"),
            "response_statuses": used_strategy.get("statuses"),
            "response_certainty": used_strategy.get("certainty"),
            "timestamp": time.time(),
        }
        self._feedback_log.append(entry)
        if len(self._feedback_log) > self._max_log:
            self._feedback_log = self._feedback_log[-self._max_log:]
        return {
            "strategy": strategy.to_dict(),
            "log_entry": entry,
        }

    def select_strategy(
        self,
        feedback_type: LinguisticFeedbackType,
        language: str = "it",
    ) -> Dict[str, Any]:
        strategy = self._get_or_create_strategy(feedback_type, language)
        return strategy.to_dict()

    def _get_or_create_strategy(
        self,
        feedback_type: LinguisticFeedbackType,
        language: str,
    ) -> LinguisticStrategy:
        key = self._key(feedback_type, language)
        strategy = self._strategies.get(key)
        if strategy is None:
            strategy = LinguisticStrategy(
                strategy_id=str(uuid.uuid4())[:12],
                feedback_type=feedback_type,
                language=language,
                action=_ACTION_BY_FEEDBACK.get(feedback_type, "adapt"),
                description=_DESCRIPTION.get(feedback_type, ""),
                variants=list(_VARIANTS.get(language, {}).get(feedback_type, [])),
            )
            self._strategies[key] = strategy
        return strategy

    def _key(self, feedback_type: LinguisticFeedbackType, language: str) -> str:
        return f"{feedback_type.value}:{language}"

    def get_best_strategies(self, language: str = "it", limit: int = 10) -> List[Dict[str, Any]]:
        items = [
            s for s in self._strategies.values()
            if s.language == language and s.times_used > 0
        ]
        items.sort(key=lambda s: s.effectiveness, reverse=True)
        return [s.to_dict() for s in items[:limit]]

    def get_state(self) -> Dict[str, Any]:
        return {
            "strategies": [s.to_dict() for s in self._strategies.values()],
            "feedback_entries": len(self._feedback_log),
            "tracked_responses": len(self._response_strategies),
        }

    def persist(self) -> Dict[str, Any]:
        return {
            "strategies": [s.to_dict() for s in self._strategies.values()],
            "feedback_log": self._feedback_log[-200:],
            "response_strategies": {
                rid: st for rid, st in list(self._response_strategies.items())[-200:]
            },
        }

    def restore(self, data: Dict[str, Any]) -> None:
        if not data:
            return
        self._strategies.clear()
        for sd in data.get("strategies", []):
            try:
                ftype = LinguisticFeedbackType(sd["feedback_type"])
            except ValueError:
                continue
            strategy = LinguisticStrategy(
                strategy_id=sd["strategy_id"],
                feedback_type=ftype,
                language=sd["language"],
                action=sd["action"],
                description=sd.get("description", ""),
                times_used=sd.get("times_used", 0),
                effectiveness=sd.get("effectiveness", 0.5),
                last_used=sd.get("last_used", time.time()),
                variants=sd.get("variants", []),
            )
            self._strategies[self._key(ftype, sd["language"])] = strategy
        self._feedback_log = data.get("feedback_log", [])
        self._response_strategies = data.get("response_strategies", {})
