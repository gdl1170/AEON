from __future__ import annotations

import logging
import time
from typing import Any, Callable, Dict, List, Optional

from core.error_handling import log_silent_error
from models.lil_models import (
    AirProposition,
    CommunicationGoal,
    LinguisticFeedbackType,
)

log = logging.getLogger("aeon.lil")


class LILInterface:
    """Language Interface Layer — bidirectional bridge between LANGUAGE
    and COGNITION through AIR. Interprets input into AIR, gates every
    proposition against the cognitive state, builds a communication intent,
    realizes uncertainty and generates calibrated natural language.
    An external LLM is never required: all steps run on the cognitive
    modules themselves."""

    def __init__(
        self,
        air: Any = None,
        uncertainty_realizer: Any = None,
        planner: Any = None,
        feedback_learner: Any = None,
        contradiction_objects: Any = None,
        language_cognition: Any = None,
        semantic_language_engine: Any = None,
        conversation_learning: Any = None,
        cmc: Any = None,
        multilingual_mapper: Any = None,
        embed_fn: Optional[Callable] = None,
    ) -> None:
        self.air = air
        self.uncertainty_realizer = uncertainty_realizer
        self.planner = planner
        self.feedback_learner = feedback_learner
        self.contradiction_objects = contradiction_objects
        self.language_cognition = language_cognition
        self.semantic_language_engine = semantic_language_engine
        self.conversation_learning = conversation_learning
        self.cmc = cmc
        self.multilingual_mapper = multilingual_mapper
        self.embed_fn = embed_fn or (lambda x: [])
        self._responses: List[Dict[str, Any]] = []
        self._max_responses = 200

    def embed(self, text: str):
        try:
            return self.embed_fn(text)
        except Exception:
            return []

    # ═══════════════════════════════════════════════════
    #  INTERPRETATION: LANGUAGE → AIR
    # ═══════════════════════════════════════════════════

    def understand(self, text: str, language: str = "it") -> Dict[str, Any]:
        result: Dict[str, Any] = {
            "input": text,
            "language": language,
            "timestamp": time.time(),
            "air": {},
        }
        if self.language_cognition is not None:
            try:
                result["cognition"] = self.language_cognition.understand(text, self.embed(text))
            except Exception:
                log.exception("language_cognition.understand failed")
        if self.semantic_language_engine is not None:
            try:
                result["semantic"] = self.semantic_language_engine.understand_sentence(
                    text, self.embed(text), language,
                )
            except Exception:
                log.exception("semantic_language_engine.understand_sentence failed")
        if self.air is not None:
            try:
                result["air"] = self.air.represent(text, language, source="conversation")
            except Exception:
                log.exception("air.represent failed")
        if self.contradiction_objects is not None:
            try:
                self.contradiction_objects.sync_from_cmc()
            except Exception as exc:
                log_silent_error("lil_interface", "internal", exc=exc)
        return result

    def _propositions_from_understanding(self, understanding: Dict[str, Any]) -> List[AirProposition]:
        props: List[AirProposition] = []
        if self.air is None:
            return props
        for pd in understanding.get("air", {}).get("propositions", []):
            if self.air is not None:
                prop = self.air.propositions.get(pd["proposition_id"])
                if prop is not None:
                    props.append(prop)
        return props

    def _register_entities(self, understanding: Dict[str, Any]) -> List[str]:
        concepts = []
        for ed in understanding.get("air", {}).get("entities", []):
            if ed.get("label") and ed["label"] not in concepts:
                concepts.append(ed["label"])
        return concepts[:10]

    # ═══════════════════════════════════════════════════
    #  GENERATION: AIR → LANGUAGE
    # ═══════════════════════════════════════════════════

    def express(
        self,
        propositions: Optional[List[AirProposition]] = None,
        goal: CommunicationGoal = CommunicationGoal.INFORM,
        concepts: Optional[List[str]] = None,
        language: str = "it",
    ) -> Dict[str, Any]:
        if self.planner is None:
            return {
                "response_id": "",
                "text": self._raw_fallback(propositions, language),
                "error": "planner not bound",
            }
        return self.planner.generate_response(
            goal=goal,
            concepts=concepts,
            propositions=propositions,
            language=language,
        )

    def respond(self, text: str, language: str = "it") -> Dict[str, Any]:
        if self.conversation_learning is not None:
            try:
                self.conversation_learning.add_turn("user", text)
            except Exception as exc:
                log_silent_error("lil_interface", "internal", exc=exc)
        understanding = self.understand(text, language)
        props = self._propositions_from_understanding(understanding)
        concepts = self._register_entities(understanding)
        goal = CommunicationGoal.CONFIRM if props else CommunicationGoal.INFORM
        response = self.express(
            propositions=props,
            goal=goal,
            concepts=concepts,
            language=language,
        )
        if self.conversation_learning is not None:
            try:
                self.conversation_learning.add_turn("assistant", response.get("text", ""))
            except Exception as exc:
                log_silent_error("lil_interface", "internal", exc=exc)
        response["understanding"] = {
            "input": text,
            "concepts": concepts,
            "proposition_count": len(props),
            "timestamp": understanding.get("timestamp"),
        }
        self._responses.append(response)
        if len(self._responses) > self._max_responses:
            self._responses = self._responses[-self._max_responses:]
        return response

    def feedback(
        self,
        response_id: str,
        feedback_type: LinguisticFeedbackType,
        rating: float = 0.5,
        language: str = "it",
    ) -> Dict[str, Any]:
        if self.feedback_learner is None:
            return {"error": "feedback_learner not bound"}
        return self.feedback_learner.record_feedback(response_id, feedback_type, rating, language)

    def get_best_strategies(self, language: str = "it", limit: int = 10) -> List[Dict[str, Any]]:
        if self.feedback_learner is None:
            return []
        return self.feedback_learner.get_best_strategies(language, limit)

    def _raw_fallback(
        self,
        propositions: Optional[List[AirProposition]],
        language: str,
    ) -> str:
        if not propositions:
            if language == "it":
                return "Al momento non ho informazioni sufficienti per rispondere."
            return "I do not yet have enough information to answer."
        sentences = []
        for prop in propositions:
            if self.uncertainty_realizer is not None:
                realized = self.uncertainty_realizer.realize_proposition(prop, language)
                sentences.append(realized["sentence"])
            else:
                sentences.append(prop.text)
        return " ".join(sentences)

    def get_state(self) -> Dict[str, Any]:
        return {
            "responses": len(self._responses),
            "air": self.air.get_state() if self.air else {},
            "planner": self.planner.get_state() if self.planner else {},
            "feedback": self.feedback_learner.get_state() if self.feedback_learner else {},
            "contradictions": self.contradiction_objects.get_state() if self.contradiction_objects else {},
            "uncertainty": self.uncertainty_realizer.get_state() if self.uncertainty_realizer else {},
        }

    def persist(self) -> Dict[str, Any]:
        return {
            "air": self.air.persist() if self.air else {},
            "feedback": self.feedback_learner.persist() if self.feedback_learner else {},
            "contradictions": self.contradiction_objects.persist() if self.contradiction_objects else {},
        }

    def restore(self, data: Dict[str, Any]) -> None:
        if not data:
            return
        if self.air is not None and data.get("air"):
            self.air.restore(data["air"])
        if self.feedback_learner is not None and data.get("feedback"):
            self.feedback_learner.restore(data["feedback"])
        if self.contradiction_objects is not None and data.get("contradictions"):
            self.contradiction_objects.restore(data["contradictions"])
