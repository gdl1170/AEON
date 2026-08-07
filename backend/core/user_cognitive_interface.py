from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class IntentType(str, Enum):
    INFORMATIONAL = "informational"
    ANALYTICAL = "analytical"
    CREATIVE = "creative"
    DECISIONAL = "decisional"
    SIMULATION = "simulation"
    LEARNING = "learning"
    CORRECTION = "correction"
    FEEDBACK = "feedback"
    UNKNOWN = "unknown"


class InteractionMode(str, Enum):
    CONVERSATION = "conversation"
    COLLABORATION = "collaboration"
    RESEARCH = "research"
    SUPERVISION = "supervision"


@dataclass
class IntentResult:
    intent: IntentType = IntentType.UNKNOWN
    confidence: float = 0.0
    sub_intent: str = ""
    entities: Dict[str, Any] = field(default_factory=dict)
    complexity: float = 0.5

    def to_dict(self) -> dict:
        return {
            "intent": self.intent.value,
            "confidence": self.confidence,
            "sub_intent": self.sub_intent,
            "entities": self.entities,
            "complexity": self.complexity,
        }


@dataclass
class ConversationContext:
    topic: str = ""
    goals: List[str] = field(default_factory=list)
    active_concepts: List[str] = field(default_factory=list)
    previous_decisions: List[Dict[str, Any]] = field(default_factory=list)
    open_hypotheses: List[str] = field(default_factory=list)
    turn_count: int = 0
    last_input: str = ""
    last_output: str = ""
    mode: InteractionMode = InteractionMode.CONVERSATION

    def update(self, input_text: str, output_text: str, concepts: List[str]) -> None:
        self.last_input = input_text
        self.last_output = output_text
        self.turn_count += 1
        for c in concepts:
            if c and c not in self.active_concepts:
                self.active_concepts.append(c)
        if len(self.active_concepts) > 50:
            self.active_concepts = self.active_concepts[-30:]

    def add_goal(self, goal: str) -> None:
        if goal not in self.goals:
            self.goals.append(goal)

    def add_decision(self, decision: Dict[str, Any]) -> None:
        self.previous_decisions.append({
            **decision,
            "timestamp": time.time(),
            "turn": self.turn_count,
        })
        if len(self.previous_decisions) > 50:
            self.previous_decisions = self.previous_decisions[-30:]

    def get_state(self) -> Dict[str, Any]:
        return {
            "topic": self.topic,
            "goals": self.goals[-5:],
            "active_concepts": self.active_concepts[-15:],
            "previous_decisions": self.previous_decisions[-5:],
            "open_hypotheses": self.open_hypotheses[-5:],
            "turn_count": self.turn_count,
            "mode": self.mode.value,
        }


class ConversationContextManager:
    def __init__(self) -> None:
        self.contexts: Dict[str, ConversationContext] = {}
        self.current_session: str = "default"

    def get_or_create(self, session_id: str = "") -> ConversationContext:
        sid = session_id or self.current_session
        if sid not in self.contexts:
            self.contexts[sid] = ConversationContext()
        self.current_session = sid
        return self.contexts[sid]

    def reset(self, session_id: str = "") -> None:
        sid = session_id or self.current_session
        self.contexts[sid] = ConversationContext()

    def get_state(self) -> Dict[str, Any]:
        ctx = self.get_or_create()
        return ctx.get_state()


class UserCognitiveInterface:
    def __init__(self) -> None:
        self.context_manager = ConversationContextManager()
        self.intent_keywords: Dict[IntentType, List[str]] = {
            IntentType.INFORMATIONAL: [
                "what", "who", "when", "where", "tell", "explain",
                "cos'è", "che cos'è", "cosa", "chi", "quando", "dove",
            ],
            IntentType.ANALYTICAL: [
                "analyze", "compare", "evaluate", "why", "how",
                "valuta", "analizza", "confronta", "perché", "come",
            ],
            IntentType.CREATIVE: [
                "create", "generate", "design", "write", "idea",
                "crea", "genera", "progetta", "inventa",
            ],
            IntentType.DECISIONAL: [
                "decide", "choose", "best", "recommend",
                "decidi", "scegli", "migliore", "raccomanda",
            ],
            IntentType.SIMULATION: [
                "simulate", "what if", "imagine",
                "simula", "cosa succederebbe", "immagina",
            ],
            IntentType.LEARNING: [
                "teach", "learn", "show me", "how to",
                "insegnami", "impara", "mostrami", "come si",
            ],
            IntentType.CORRECTION: [
                "wrong", "incorrect", "error", "no", "not right",
                "sbagliato", "errato", "correggi", "non è giusto",
            ],
            IntentType.FEEDBACK: [
                "good", "bad", "useful", "helpful", "great",
                "buono", "cattivo", "utile", "inutile", "ottimo",
            ],
        }

    def understand_intent(self, text: str) -> IntentResult:
        text_lower = text.lower()
        scores: Dict[IntentType, float] = {}

        for intent, keywords in self.intent_keywords.items():
            score = 0.0
            for kw in keywords:
                if kw in text_lower:
                    weight = 3.0 if " " in kw else 2.0
                    score += weight
                    if text_lower.startswith(kw) or text_lower.startswith(kw + " "):
                        score += 1.0
            scores[intent] = score

        best_intent = IntentType.UNKNOWN
        best_score = 0.0
        for intent, score in scores.items():
            if score > best_score:
                best_score = score
                best_intent = intent

        has_question_mark = "?" in text or "?" in text
        length = len(text.split())
        complexity = min(1.0, length / 30.0)

        if best_score == 0 and has_question_mark:
            best_intent = IntentType.INFORMATIONAL
            best_score = 0.5
        elif best_score == 0:
            best_intent = IntentType.INFORMATIONAL
            best_score = 0.3

        confidence = min(1.0, best_score / 5.0)

        entities: Dict[str, Any] = {}
        words = [w for w in text_lower.split() if len(w) > 3]
        if words:
            entities["key_terms"] = words[:5]

        sub_intent = ""
        if best_intent == IntentType.ANALYTICAL:
            if any(w in text_lower for w in ["compare", "confronta"]):
                sub_intent = "comparison"
            elif any(w in text_lower for w in ["why", "perché"]):
                sub_intent = "causal"
            elif any(w in text_lower for w in ["evaluate", "valuta"]):
                sub_intent = "evaluation"

        return IntentResult(
            intent=best_intent,
            confidence=confidence,
            sub_intent=sub_intent,
            entities=entities,
            complexity=complexity,
        )

    def process_input(self, text: str, session_id: str = "") -> IntentResult:
        intent = self.understand_intent(text)
        ctx = self.context_manager.get_or_create(session_id)

        concepts = intent.entities.get("key_terms", [])
        ctx.update(text, "", concepts)

        if intent.intent == IntentType.ANALYTICAL:
            ctx.add_goal(f"Analyze: {text[:60]}")
        elif intent.intent == IntentType.CREATIVE:
            ctx.add_goal(f"Create: {text[:60]}")
        elif intent.intent == IntentType.DECISIONAL:
            ctx.add_goal(f"Decide: {text[:60]}")

        ctx.topic = self._extract_topic(text, ctx.topic)

        return intent

    def _extract_topic(self, text: str, previous_topic: str) -> str:
        words = [w for w in text.split() if len(w) > 4 and w[0].isalpha()]
        if words:
            return words[0]
        return previous_topic

    def receive_feedback(self, text: str, rating: Optional[float] = None) -> Dict[str, Any]:
        intent = self.understand_intent(text)

        if rating is None:
            if intent.intent == IntentType.FEEDBACK:
                pos_words = ["good", "useful", "helpful", "buono", "utile", "great", "ottimo"]
                positive = any(w in text.lower() for w in pos_words)
                rating = 0.8 if positive else 0.3
            else:
                rating = 0.5

        return {
            "rating": rating,
            "intent": intent.intent.value,
            "is_correction": intent.intent == IntentType.CORRECTION,
            "analysis": "positive" if rating >= 0.6 else "negative" if rating <= 0.3 else "neutral",
        }

    def get_state(self) -> Dict[str, Any]:
        ctx = self.context_manager.get_or_create()
        return {
            "context": ctx.get_state(),
            "current_mode": ctx.mode.value,
            "available_modes": [m.value for m in InteractionMode],
            "intent_types": [t.value for t in IntentType],
        }

    def set_mode(self, mode: str, session_id: str = "") -> bool:
        ctx = self.context_manager.get_or_create(session_id)
        for m in InteractionMode:
            if m.value == mode:
                ctx.mode = m
                return True
        return False

    def reset(self) -> None:
        self.context_manager.reset()
