from __future__ import annotations

import logging
import random
from typing import Any, Optional

from core.dcf.accf.config import ACCFConfig
from core.dcf.accf.models import (
    Discovery, Experiment, LearningEvent, NarrativeEvent,
    Reflection, TellingEvent, TellingEventType, ThinkingEvent,
    ThinkingEventType,
)

log = logging.getLogger("accf.narrative")


TEMPLATES_THINKING = {
    ThinkingEventType.REFLECTION: [
        "Sto rivalutando {title}. Le nuove osservazioni suggeriscono {description}. Confidence attuale: {confidence:.2f}",
        "Rifletto su {title}. {description}",
    ],
    ThinkingEventType.CURIOSITY: [
        "Mi mancano informazioni su {title}. {description}",
        "Sono curioso di sapere {description}",
    ],
    ThinkingEventType.HYPOTHESIS: [
        "Ipotesi: {title}. {description}. Esperimento pianificato.",
        "Formulo l'ipotesi che {description}",
    ],
    ThinkingEventType.EXPERIMENT: [
        "Esperimento '{title}' in esecuzione. {description}",
    ],
    ThinkingEventType.CONFLICT: [
        "Ho rilevato una contraddizione: {title}. {description}",
    ],
    ThinkingEventType.PLANNING: [
        "Nuovo piano generato: {title}. Obiettivo: {description}",
    ],
    ThinkingEventType.SELF_EVALUATION: [
        "Auto-valutazione: {title}. {description}",
    ],
}

TEMPLATES_TELLING = {
    TellingEventType.LEARNING: [
        "Ho imparato {title}. {description}",
    ],
    TellingEventType.DISCOVERY: [
        "Ho individuato {title}. {description}",
    ],
    TellingEventType.KNOWLEDGE_UPDATE: [
        "Knowledge Base aggiornata. {title}: {description}",
    ],
    TellingEventType.EVOLUTION: [
        "Il mio Evolution Score è {description}",
    ],
    TellingEventType.SECURITY: [
        "Evento di sicurezza: {title}. {description}",
    ],
    TellingEventType.GOAL_COMPLETED: [
        "Obiettivo completato: {title}",
    ],
}

EN_TEMPLATES_THINKING = {
    ThinkingEventType.REFLECTION: [
        "Re-evaluating {title}. New observations suggest {description}. Current confidence: {confidence:.2f}",
        "Reflecting on {title}. {description}",
    ],
    ThinkingEventType.CURIOSITY: [
        "I lack information about {title}. {description}",
        "I am curious about {description}",
    ],
    ThinkingEventType.HYPOTHESIS: [
        "Hypothesis: {title}. {description}. Experiment planned.",
        "Formulating the hypothesis that {description}",
    ],
    ThinkingEventType.EXPERIMENT: [
        "Experiment '{title}' running. {description}",
    ],
    ThinkingEventType.CONFLICT: [
        "Detected a contradiction: {title}. {description}",
    ],
    ThinkingEventType.PLANNING: [
        "New plan generated: {title}. Objective: {description}",
    ],
    ThinkingEventType.SELF_EVALUATION: [
        "Self-evaluation: {title}. {description}",
    ],
}

EN_TEMPLATES_TELLING = {
    TellingEventType.LEARNING: [
        "I learned {title}. {description}",
    ],
    TellingEventType.DISCOVERY: [
        "I discovered {title}. {description}",
    ],
    TellingEventType.KNOWLEDGE_UPDATE: [
        "Knowledge Base updated. {title}: {description}",
    ],
    TellingEventType.EVOLUTION: [
        "My Evolution Score is {description}",
    ],
    TellingEventType.SECURITY: [
        "Security event: {title}. {description}",
    ],
    TellingEventType.GOAL_COMPLETED: [
        "Goal completed: {title}",
    ],
}


class NarrativeGenerator:
    def __init__(self, config: Optional[ACCFConfig] = None) -> None:
        self._config = config or ACCFConfig()

    def generate_thinking_narrative(self, event: ThinkingEvent) -> str:
        templates = EN_TEMPLATES_THINKING if self._config.narrative_language == "en" else TEMPLATES_THINKING
        tpls = templates.get(event.event_type, ["{title}: {description}"])
        tpl = random.choice(tpls)
        return tpl.format(
            title=event.title or "",
            description=event.description or "",
            confidence=event.confidence,
        )

    def generate_telling_narrative(self, event: TellingEvent) -> str:
        templates = EN_TEMPLATES_TELLING if self._config.narrative_language == "en" else TEMPLATES_TELLING
        tpls = templates.get(event.event_type, ["{title}: {description}"])
        tpl = random.choice(tpls)
        return tpl.format(
            title=event.title or "",
            description=event.description or "",
        )

    def generate_story(
        self,
        period_events: list[dict[str, Any]],
        metrics: dict[str, Any],
    ) -> str:
        lang = self._config.narrative_language
        if lang == "en":
            parts = [f"In the last period, I experienced {len(period_events)} cognitive events."]
            if metrics.get("new_concepts"):
                parts.append(f"I learned {metrics['new_concepts']} new concepts.")
            if metrics.get("contradictions_resolved"):
                parts.append(f"I resolved {metrics['contradictions_resolved']} contradictions.")
            if metrics.get("quality_improvement"):
                parts.append(f"Memory quality improved by {metrics['quality_improvement']}%.")
            if metrics.get("evolution_score"):
                parts.append(f"The Evolution Score is now {metrics['evolution_score']}%.")
        else:
            parts = [f"Nell'ultimo periodo ho vissuto {len(period_events)} eventi cognitivi."]
            if metrics.get("new_concepts"):
                parts.append(f"Ho imparato {metrics['new_concepts']} nuovi concetti.")
            if metrics.get("contradictions_resolved"):
                parts.append(f"Ho risolto {metrics['contradictions_resolved']} contraddizioni.")
            if metrics.get("quality_improvement"):
                parts.append(f"La qualità della memoria è migliorata del {metrics['quality_improvement']}%.")
            if metrics.get("evolution_score"):
                parts.append(f"L'Evolution Score è ora {metrics['evolution_score']}%.")
        return " ".join(parts)

    def to_dict(self) -> dict:
        return {"language": self._config.narrative_language, "enabled": self._config.narrative_enabled}

    @classmethod
    def from_dict(cls, data: dict) -> NarrativeGenerator:
        return cls()
