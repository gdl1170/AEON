from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Dict, List

from core.error_handling import log_silent_error
from core.experience_object import ExperienceObject


@dataclass
class TransparencyReport:
    interaction_id: str = ""
    timestamp: float = field(default_factory=time.time)
    what_was_learned: List[str] = field(default_factory=list)
    what_was_updated: List[str] = field(default_factory=list)
    what_changed: List[str] = field(default_factory=list)
    what_remains_uncertain: List[str] = field(default_factory=list)
    hypotheses_formed: List[str] = field(default_factory=list)
    hypotheses_discarded: List[str] = field(default_factory=list)
    confidence_delta: float = 0.0
    memory_consolidated: int = 0
    new_concepts_emerged: List[str] = field(default_factory=list)
    goals_updated: List[str] = field(default_factory=list)
    knowledge_gaps_identified: List[str] = field(default_factory=list)
    exploration_triggered: bool = False
    processing_path: str = ""
    cognitive_cost: float = 0.0
    latency_ms: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "interaction_id": self.interaction_id,
            "what_was_learned": self.what_was_learned[:5],
            "what_was_updated": self.what_was_updated[:5],
            "what_changed": self.what_changed[:5],
            "what_remains_uncertain": self.what_remains_uncertain[:5],
            "hypotheses_formed": self.hypotheses_formed[:3],
            "hypotheses_discarded": self.hypotheses_discarded[:3],
            "confidence_delta": round(self.confidence_delta, 3),
            "memory_consolidated": self.memory_consolidated,
            "new_concepts_emerged": self.new_concepts_emerged[:5],
            "goals_updated": self.goals_updated[:3],
            "knowledge_gaps_identified": self.knowledge_gaps_identified[:3],
            "exploration_triggered": self.exploration_triggered,
            "processing_path": self.processing_path,
            "cognitive_cost": round(self.cognitive_cost, 2),
            "latency_ms": round(self.latency_ms, 1),
        }

    def summarize(self) -> str:
        parts = []
        if self.what_was_learned:
            parts.append(f"Appreso: {'; '.join(self.what_was_learned[:3])}")
        if self.what_was_updated:
            parts.append(f"Aggiornato: {'; '.join(self.what_was_updated[:2])}")
        if self.what_changed:
            parts.append(f"Cambiato: {'; '.join(self.what_changed[:2])}")
        if self.what_remains_uncertain:
            parts.append(f"Incertezze: {'; '.join(self.what_remains_uncertain[:2])}")
        if self.new_concepts_emerged:
            parts.append(f"Nuovi concetti: {', '.join(self.new_concepts_emerged[:3])}")
        if self.knowledge_gaps_identified:
            parts.append(f"Gap: {'; '.join(self.knowledge_gaps_identified[:2])}")
        return " | ".join(parts) if parts else "Nessun cambiamento rilevante."


class CognitiveTransparency:
    def __init__(self):
        self._reports: List[TransparencyReport] = []
        self._max_reports = 200
        self._prev_confidence: Dict[str, float] = {}
        self._prev_concept_count: int = 0
        self._prev_vocab_size: int = 0
        self._prev_memory_items: int = 0

    def snapshot_baseline(self, engine=None, memory=None, ontology=None) -> None:
        try:
            if engine and hasattr(engine, 'vocab'):
                self._prev_vocab_size = len(engine.vocab)
            if memory:
                cons = getattr(memory, 'consolidated', None)
                self._prev_memory_items = len(cons.items) if cons is not None and hasattr(cons, 'items') else 0
            if ontology and hasattr(ontology, 'entities'):
                self._prev_concept_count = len(ontology.entities)
        except Exception as exc:
            log_silent_error("cognitive_transparency", "internal", exc=exc)

    def generate(self, exp: ExperienceObject, engine=None, memory=None, ontology=None,
                 reasoning_output=None, curiosity_questions=None, confidence_delta=0.0,
                 concepts_before=None, start_time=None, exploration_triggered=False,
                 knowledge_gaps=None, goals_updated=None, latency_ms=0.0) -> TransparencyReport:

        report = TransparencyReport(
            interaction_id=exp.id,
            latency_ms=latency_ms or ((time.time() - start_time) * 1000 if start_time else 0.0),
        )

        what_was_learned = []
        what_was_updated = []
        what_changed = []
        uncertainties = []

        if confidence_delta != 0:
            what_changed.append(
                f"Confidenza {'aumentata' if confidence_delta > 0 else 'diminuita'} di {abs(confidence_delta):.2f}"
            )

        if exp.novelty_score > 0.3:
            what_was_learned.append(f"Input valutato come nuovo (novità={exp.novelty_score:.2f})")

        try:
            if engine and hasattr(engine, 'vocab'):
                curr_vocab = len(engine.vocab)
                vocab_delta = curr_vocab - self._prev_vocab_size
                if vocab_delta > 0:
                    what_was_learned.append(f"{vocab_delta} nuovi termini nel vocabolario")
                    what_changed.append(f"Vocabolario espanso: {self._prev_vocab_size}→{curr_vocab}")
                self._prev_vocab_size = curr_vocab
        except Exception as exc:
            log_silent_error("cognitive_transparency", "internal", exc=exc)

        try:
            if memory:
                curr_items = len(memory.consolidated.items) if hasattr(memory, 'consolidated') else 0
                mem_delta = curr_items - self._prev_memory_items
                if mem_delta > 0:
                    report.memory_consolidated = mem_delta
                    what_was_learned.append(f"{mem_delta} nuovi item memorizzati")
                self._prev_memory_items = curr_items
        except Exception as exc:
            log_silent_error("cognitive_transparency", "internal", exc=exc)

        try:
            if ontology and hasattr(ontology, 'entities'):
                curr_concepts = len(ontology.entities)
                concept_delta = curr_concepts - self._prev_concept_count
                if concept_delta > 0:
                    report.new_concepts_emerged = list(ontology.entities.keys())[-concept_delta:]
                    what_was_learned.append(f"{concept_delta} nuovi concetti: {', '.join(report.new_concepts_emerged[:3])}")
                self._prev_concept_count = curr_concepts
        except Exception as exc:
            log_silent_error("cognitive_transparency", "internal", exc=exc)

        if knowledge_gaps:
            report.knowledge_gaps_identified = knowledge_gaps[:3]
            uncertainties.extend(knowledge_gaps[:2])

        if curiosity_questions:
            report.exploration_triggered = exploration_triggered
            if curiosity_questions:
                what_was_learned.append(
                    f"{len(curiosity_questions)} domande di curiosità generate"
                )

        if reasoning_output:
            what_was_updated.append("Modello di ragionamento aggiornato")

        report.what_was_learned = what_was_learned
        report.what_was_updated = what_was_updated
        report.what_changed = what_changed
        report.what_remains_uncertain = uncertainties
        report.confidence_delta = confidence_delta
        report.exploration_triggered = exploration_triggered
        report.goals_updated = goals_updated or []

        self._reports.append(report)
        if len(self._reports) > self._max_reports:
            self._reports = self._reports[-self._max_reports:]

        return report

    def last_reports(self, n: int = 10) -> List[TransparencyReport]:
        return self._reports[-n:]

    def clear(self) -> None:
        self._reports.clear()
