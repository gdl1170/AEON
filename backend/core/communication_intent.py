from __future__ import annotations

import logging
import time
import uuid
from typing import Any, Dict, List, Optional

from core.error_handling import log_silent_error
from models.lil_models import (
    AirProposition,
    CommunicationGoal,
    CommunicationIntent,
    SupportStatus,
)

log = logging.getLogger("aeon.lil.planner")

_GOAL_LABEL = {
    "it": {
        CommunicationGoal.INFORM: "informazione",
        CommunicationGoal.ASK: "domanda",
        CommunicationGoal.CONFIRM: "conferma",
        CommunicationGoal.EXPLAIN: "spiegazione",
        CommunicationGoal.SUGGEST: "suggerimento",
        CommunicationGoal.EXPRESS_IGNORANCE: "ignoranza dichiarata",
        CommunicationGoal.PRESENT_ALTERNATIVES: "alternative",
    },
    "en": {
        CommunicationGoal.INFORM: "information",
        CommunicationGoal.ASK: "question",
        CommunicationGoal.CONFIRM: "confirmation",
        CommunicationGoal.EXPLAIN: "explanation",
        CommunicationGoal.SUGGEST: "suggestion",
        CommunicationGoal.EXPRESS_IGNORANCE: "declared ignorance",
        CommunicationGoal.PRESENT_ALTERNATIVES: "alternatives",
    },
}

_CONFLICT_TEMPLATE = {
    "it": "Rilevo una contraddizione interna: {a} e {b}. Non posso confermare nessuna delle due in modo definitivo.",
    "en": "I detect an internal contradiction: {a} and {b}. I cannot confirm either of them definitively.",
}


class CommunicationIntentPlanner:
    """Builds a Communication Intent from the cognitive state and plans
    how to express it. Every proposition passes through the AIR support
    gate before being realized in language."""

    def __init__(
        self,
        air: Any = None,
        uncertainty_realizer: Any = None,
        grammar_engine: Any = None,
        language_generator: Any = None,
        semantic_language_engine: Any = None,
        feedback_learner: Any = None,
        multilingual_mapper: Any = None,
        language_acquisition: Any = None,
    ) -> None:
        self.air = air
        self.uncertainty_realizer = uncertainty_realizer
        self.grammar_engine = grammar_engine
        self.language_generator = language_generator
        self.semantic_language_engine = semantic_language_engine
        self.feedback_learner = feedback_learner
        self.multilingual_mapper = multilingual_mapper
        self.language_acquisition = language_acquisition
        self._plans: List[Dict[str, Any]] = []
        self._max_plans = 200
        self._plan_count = 0

    def bind(
        self,
        air: Any = None,
        uncertainty_realizer: Any = None,
        grammar_engine: Any = None,
        language_generator: Any = None,
        semantic_language_engine: Any = None,
        feedback_learner: Any = None,
        multilingual_mapper: Any = None,
        language_acquisition: Any = None,
    ) -> None:
        for name, value in {
            "air": air, "uncertainty_realizer": uncertainty_realizer,
            "grammar_engine": grammar_engine, "language_generator": language_generator,
            "semantic_language_engine": semantic_language_engine,
            "feedback_learner": feedback_learner,
            "multilingual_mapper": multilingual_mapper,
            "language_acquisition": language_acquisition,
        }.items():
            if value is not None:
                setattr(self, name, value)

    def build_intent(
        self,
        goal: CommunicationGoal,
        concepts: Optional[List[str]] = None,
        propositions: Optional[List[AirProposition]] = None,
        language: str = "it",
        audience: str = "user",
        priority: float = 0.5,
        tone: str = "neutral",
    ) -> CommunicationIntent:
        propositions = propositions or []
        certainty = 0.5
        if propositions:
            certainty = sum(p.confidence for p in propositions) / len(propositions)
        intent = CommunicationIntent(
            intent_id=str(uuid.uuid4())[:12],
            goal=goal,
            audience=audience,
            language=language,
            concepts=concepts or [],
            propositions=list(propositions),
            priority=priority,
            evidence=self._collect_evidence(propositions),
            certainty=round(certainty, 4),
            tone=tone,
            created_at=time.time(),
        )
        return intent

    def _collect_evidence(self, propositions: List[AirProposition]) -> List[str]:
        evidence = []
        for prop in propositions:
            for source in getattr(prop, "sources", []) or []:
                if source and source not in evidence:
                    evidence.append(source)
        return evidence[:10]

    def plan(self, intent: CommunicationIntent) -> Dict[str, Any]:
        self._plan_count += 1
        steps: List[Dict[str, Any]] = []
        statuses = [SupportStatus.UNKNOWN.value]
        for prop in intent.propositions:
            if self.air is not None:
                status = self.air.classify(prop)
            else:
                status = prop.status
            realized = {}
            if self.uncertainty_realizer is not None:
                realized = self.uncertainty_realizer.realize_proposition(prop, intent.language)
            else:
                realized = {"sentence": prop.text, "uncertainty": {"category": "unknown"}}
            statuses.append(status.value)
            steps.append({
                "proposition_id": prop.proposition_id,
                "proposition": prop.to_dict(),
                "status": status.value,
                "sentence": realized.get("sentence", prop.text),
                "uncertainty": realized.get("uncertainty", {}),
            })
        strategy = self._choose_generator(intent, steps)
        plan = {
            "plan_id": str(uuid.uuid4())[:12],
            "intent": intent.to_dict(),
            "steps": steps,
            "strategy": strategy,
            "statuses": list(dict.fromkeys(statuses)),
            "timestamp": time.time(),
        }
        self._plans.append(plan)
        if len(self._plans) > self._max_plans:
            self._plans = self._plans[-self._max_plans:]
        return plan

    def _choose_generator(self, intent: CommunicationIntent, steps: List[Dict]) -> Dict[str, Any]:
        statuses = {s["status"] for s in steps}
        if not steps:
            goal = CommunicationGoal.EXPRESS_IGNORANCE
        elif any(s == SupportStatus.UNKNOWN.value for s in statuses):
            goal = CommunicationGoal.EXPRESS_IGNORANCE
        elif any(s == SupportStatus.CONFLICT.value for s in statuses):
            goal = CommunicationGoal.PRESENT_ALTERNATIVES
        elif all(s == SupportStatus.SUPPORTED.value for s in statuses):
            goal = CommunicationGoal.INFORM
        else:
            goal = CommunicationGoal.INFORM
        return {
            "generator": "lil_uncertainty_pipeline",
            "goal": goal.value,
            "statuses": sorted(statuses),
            "engine_hint": "grammar_engine" if self.grammar_engine else "template",
        }

    def generate_response(
        self,
        goal: CommunicationGoal = CommunicationGoal.INFORM,
        concepts: Optional[List[str]] = None,
        propositions: Optional[List[AirProposition]] = None,
        language: str = "it",
        audience: str = "user",
        tone: str = "neutral",
    ) -> Dict[str, Any]:
        intent = self.build_intent(
            goal, concepts=concepts, propositions=propositions,
            language=language, audience=audience, tone=tone,
        )
        plan = self.plan(intent)
        response_text = self._assemble(plan, intent)
        response_id = str(uuid.uuid4())[:12]
        strategy = {
            "response_id": response_id,
            "goal": plan["strategy"]["goal"],
            "language": language,
            "statuses": plan["statuses"],
            "certainty": intent.certainty,
            "tone": tone,
        }
        if self.feedback_learner is not None:
            try:
                self.feedback_learner.register_response(response_id, strategy)
            except Exception as exc:
                log_silent_error("communication_intent", "internal", exc=exc)
        return {
            "response_id": response_id,
            "text": response_text,
            "intent": intent.to_dict(),
            "plan": plan,
            "strategy": strategy,
        }

    def _assemble(self, plan: Dict[str, Any], intent: CommunicationIntent) -> str:
        steps = plan["steps"]
        language = intent.language
        sentences = []
        unknown_claims = [s for s in steps if s["status"] == SupportStatus.UNKNOWN.value]
        conflict_claims = [s for s in steps if s["status"] == SupportStatus.CONFLICT.value]
        supported_claims = [s for s in steps if s["status"] in (SupportStatus.SUPPORTED.value, SupportStatus.HYPOTHESIS.value)]

        if intent.goal == CommunicationGoal.EXPRESS_IGNORANCE or unknown_claims:
            if unknown_claims:
                for s in unknown_claims:
                    sentences.append(s["sentence"])
            else:
                sentences.append(self._ignorance_line(language))
        if conflict_claims and not supported_claims and not unknown_claims:
            for s in conflict_claims:
                sentences.append(s["sentence"])
        for s in supported_claims:
            sentences.append(s["sentence"])
        for s in conflict_claims:
            if supported_claims or unknown_claims:
                sentences.append(s["sentence"])
        if intent.goal == CommunicationGoal.ASK:
            sentences.append(self._question_line(intent, language))
        if intent.goal == CommunicationGoal.SUGGEST:
            sentences.append(self._suggestion_line(intent, language))
        if not sentences:
            sentences.append(self._fallback_line(language))
        return " ".join(sentences)

    def _ignorance_line(self, language: str) -> str:
        if language == "it":
            return "Al momento non ho informazioni sufficienti per esprimermi con affidabilità."
        return "I do not yet have enough information to express myself reliably."

    def _fallback_line(self, language: str) -> str:
        if language == "it":
            return "Non ho abbastanza dati per formulare una risposta."
        return "I do not have enough data to formulate a response."

    def _question_line(self, intent: CommunicationIntent, language: str) -> str:
        topics = ", ".join(intent.concepts[:3]) if intent.concepts else "questo argomento"
        if language == "it":
            return f"Vorrei approfondire {topics} per colmare questa lacuna."
        return f"I would like to explore {topics} further to fill this gap."

    def _suggestion_line(self, intent: CommunicationIntent, language: str) -> str:
        if language == "it":
            return "Posso suggerire di verificare le fonti prima di trarre conclusioni."
        return "I would suggest verifying the sources before drawing conclusions."

    # ═══════════════════════════════════════════════════
    #  WORD MAPPING (language-independent AIR → surface form)
    # ═══════════════════════════════════════════════════

    def _word_for(self, label: str, language: str) -> str:
        key = label.strip().lower()
        if not key:
            return label
        if self.multilingual_mapper is not None:
            try:
                word = self.multilingual_mapper.get_word(key, language)
                if word:
                    return word
            except Exception as exc:
                log_silent_error("communication_intent", "internal", exc=exc)
        if self.language_acquisition is not None:
            try:
                mapping = getattr(self.language_acquisition, "_concept_mappings", {}).get(key, {})
                if mapping and language in mapping:
                    return mapping[language]
            except Exception as exc:
                log_silent_error("communication_intent", "internal", exc=exc)
        return label

    def get_plan(self, plan_id: str) -> Optional[Dict[str, Any]]:
        for plan in self._plans:
            if plan.get("plan_id") == plan_id:
                return plan
        return None

    def get_state(self) -> Dict[str, Any]:
        return {
            "plan_count": self._plan_count,
            "plans_kept": len(self._plans),
            "modules_bound": {
                "air": self.air is not None,
                "uncertainty_realizer": self.uncertainty_realizer is not None,
                "grammar_engine": self.grammar_engine is not None,
                "language_generator": self.language_generator is not None,
                "semantic_language_engine": self.semantic_language_engine is not None,
                "feedback_learner": self.feedback_learner is not None,
                "multilingual_mapper": self.multilingual_mapper is not None,
            },
        }
