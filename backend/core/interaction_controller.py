from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


class InteractionCategory:
    """Postura che AEON assume per un turno utente (unica fonte di verità)."""
    QUESTION = "question"
    TEACHING = "teaching"
    EXPLORE = "explore"
    VERIFY = "verify"


class InteractionAction:
    """Azione che l'API compie come conseguenza della categoria."""
    RESPOND = "respond"
    TEACH = "teach"
    SUGGEST_QUESTION = "suggest_question"
    VERIFY = "verify"


@dataclass
class InteractionDecision:
    category: str = InteractionCategory.QUESTION
    action: str = InteractionAction.RESPOND
    follow_up_question: Optional[str] = None
    confidence: float = 0.0
    reason: str = ""
    signals: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "category": self.category,
            "action": self.action,
            "follow_up_question": self.follow_up_question,
            "confidence": round(float(self.confidence), 3),
            "reason": self.reason,
            "signals": self.signals,
        }


class InteractionController:
    """Governa cosa AEON fa con un turno utente e cosa propone dopo.

    Algoritmo in due passi:
      1. CLASSIFICA il turno in una categoria di interazione (question,
         teaching, explore, verify) combinando IntentType del router con
         InteractionMode dell'orchestratore.
      2. GOVERNA il follow-up: seleziona una domanda di approfondimento o
         verifica cosicché la curiosità emersa venga veicolata in modo
         contestuale, invece di essere generata più volte e scollegata.

    Il controller non riscrive mai la risposta principale: decide la postura
    e il follow-up, che l'API espone nella risposta.
    """

    TEACH_INTENTS = {"LEARNING_REQUEST", "TEACHING_REQUEST", "INSTRUCT"}
    ASK_INTENTS = {
        "KNOWLEDGE_EXPLANATION", "KNOWLEDGE_LIST", "KNOWLEDGE_COUNT",
        "KNOWLEDGE_INVENTORY", "FACT_LOOKUP", "COMPARISON",
        "CAUSAL_REASONING", "DEDUCTION", "SIMULATION",
        "HYPOTHESIS_GENERATION",
    }
    LOW_KNOWLEDGE_STATUS = {"knowledge_gap", "unknown", "insufficient", "low"}

    CURIOSITY_THRESHOLD = 0.6
    CONFIDENCE_LOW = 0.55

    def __init__(self, curiosity_engine: Optional[Any] = None) -> None:
        self.curiosity_engine = curiosity_engine

    def decide(self, *, intent: Optional[str] = None,
               interaction_mode: Optional[str] = None,
               knowledge_status: Optional[str] = None,
               confidence: Optional[float] = None,
               doubt: Optional[float] = None,
               curiosity_score: Optional[float] = None,
               gaps: Optional[List[Any]] = None,
               candidate_questions: Optional[List[str]] = None) -> InteractionDecision:
        intent = (intent or "").upper()
        mode = (interaction_mode or "").upper()
        gaps = [str(g) for g in (gaps or [])]
        candidate_questions = [str(q) for q in (candidate_questions or [])]
        conf = float(confidence) if confidence is not None else 0.5
        doubt = float(doubt) if doubt is not None else max(0.0, 1.0 - conf)
        curiosity = float(curiosity_score) if curiosity_score is not None else 0.3
        status = (knowledge_status or "").lower()

        # STEP 1 — classifica il turno
        if intent in self.TEACH_INTENTS or "LEARNING" in mode:
            category = InteractionCategory.TEACHING
            action = InteractionAction.TEACH
            reason = "L'utente mi ha insegnato qualcosa: confermo l'apprendimento e chiedo un esempio."
        elif intent in self.ASK_INTENTS or intent == "GENERAL" or not intent:
            low_confidence = conf < self.CONFIDENCE_LOW
            has_gap = status in self.LOW_KNOWLEDGE_STATUS or bool(gaps)
            if low_confidence and has_gap:
                category = InteractionCategory.VERIFY
                action = InteractionAction.VERIFY
                reason = "Confidenza bassa o gap noto: rispondo con riserva e chiedo una verifica."
            else:
                category = InteractionCategory.QUESTION
                action = InteractionAction.RESPOND
                reason = "Domanda dell'utente: rispondo dalla conoscenza corrente."
        else:
            category = InteractionCategory.QUESTION
            action = InteractionAction.RESPOND
            reason = "Classificazione di default: rispondo."

        # STEP 2 — governa il follow-up
        follow_up = self._best_question(candidate_questions, gaps) if candidate_questions else None
        if category == InteractionCategory.QUESTION and follow_up and curiosity >= self.CURIOSITY_THRESHOLD:
            category = InteractionCategory.EXPLORE
            action = InteractionAction.SUGGEST_QUESTION
            reason = "Domanda soddisfatta ma curiosità alta: propongo una domanda di approfondimento."
        elif category in (InteractionCategory.TEACHING, InteractionCategory.VERIFY):
            if not follow_up:
                follow_up = self._default_follow_up(category)

        return InteractionDecision(
            category=category,
            action=action,
            follow_up_question=follow_up,
            confidence=curiosity,
            reason=reason,
            signals={
                "intent": intent,
                "interaction_mode": mode,
                "knowledge_status": status,
                "confidence": round(conf, 3),
                "doubt": round(doubt, 3),
                "curiosity_score": round(curiosity, 3),
                "gaps": gaps[:3],
            },
        )

    def _best_question(self, candidates: List[str], gaps: List[str]) -> Optional[str]:
        """Sceglie la domanda candidata più legata ai gap identificati."""
        if not candidates:
            return None
        if not gaps:
            return candidates[0]
        scored = []
        for q in candidates:
            ql = q.lower()
            overlap = sum(1 for g in gaps if any(
                token in ql for token in g.lower().split() if len(token) > 4))
            scored.append((overlap, q))
        return max(scored, key=lambda x: x[0])[1]

    def _default_follow_up(self, category: str) -> str:
        if category == InteractionCategory.TEACHING:
            return "Puoi farmi un esempio o una controprova per consolidare?"
        if category == InteractionCategory.VERIFY:
            return "Vuoi che verifichi con una fonte esterna o ripeta con più contesto?"
        return ""
