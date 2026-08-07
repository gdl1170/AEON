from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .cognitive_event import CognitiveEvent, EventRelation, EventSource, MemoryUpdateInfo
from .cognitive_event_types import (
    AttentionEventType,  DriveEventType,  ErrorEventType,
    EvolutionEventType,  IdentityEventType,  LearningEventType,
    MemoryEventType,  PerceptionEventType,  ReasoningEventType,
    SimulationEventType,  UnderstandingEventType,
)
from .concept_extractor import ConceptExtractionResult, ExtractedConcept, ExtractedRelation
from .knowledge_graph_builder import KnowledgeGraphBuildResult
from .language_understanding import LanguageUnderstandingResult


@dataclass
class EventGenerationResult:
    events: List[CognitiveEvent] = field(default_factory=list)
    event_count: int = 0


class CognitiveEventGenerator:
    def __init__(self):
        self.event_counter: int = 0

    def generate(self, text: str, source_origin: str, source_document: str,
                 language_result: LanguageUnderstandingResult,
                 concept_result: ConceptExtractionResult,
                 graph_result: KnowledgeGraphBuildResult) -> EventGenerationResult:
        result = EventGenerationResult()

        result.events.append(self._new_information_event(
            text, source_origin, source_document, language_result,
        ))

        for concept in concept_result.concepts:
            result.events.append(self._concept_formed_event(
                concept, source_origin, source_document,
            ))

        for entity in language_result.entities:
            result.events.append(self._entity_detected_event(
                entity["text"], source_origin, source_document,
            ))

        for rel in concept_result.relations:
            result.events.append(self._relation_discovered_event(
                rel.subject, rel.predicate, rel.object, rel.confidence,
                source_origin, source_document,
            ))

        for attr in concept_result.attributes:
            result.events.append(self._attribute_learned_event(
                attr.entity, attr.attribute, attr.value, attr.confidence,
                source_origin, source_document,
            ))

        if language_result.sentence_count > 0:
            result.events.append(self._meaning_extracted_event(
                language_result, source_origin, source_document,
            ))

        if concept_result.relations:
            rule_text = concept_result.relations[0].predicate
            result.events.append(self._rule_discovered_event(
                rule_text, source_origin, source_document,
            ))

        result.event_count = len(result.events)

        return result

    def _next_id(self) -> str:
        self.event_counter += 1
        return f"evt_{self.event_counter:06d}"

    def _new_information_event(self, text: str, origin: str, document: str,
                                language: LanguageUnderstandingResult) -> CognitiveEvent:
        return CognitiveEvent(
            event_id=self._next_id(),
            type="NEW_INFORMATION_RECEIVED",
            source=EventSource(origin=origin, document=document),
            input=text[:200],
            content=text[:500],
            concepts=[],
            confidence=language.avg_confidence,
            memory_update=MemoryUpdateInfo(working=True, semantic=False, episodic=True),
        )

    def _entity_detected_event(self, entity_text: str, origin: str, document: str) -> CognitiveEvent:
        return CognitiveEvent(
            event_id=self._next_id(),
            type="ENTITY_DETECTED",
            source=EventSource(origin=origin, document=document),
            input=entity_text,
            concepts=[entity_text],
            confidence=0.7,
            memory_update=MemoryUpdateInfo(working=True, semantic=False, episodic=False),
        )

    def _concept_formed_event(self, concept: ExtractedConcept, origin: str, document: str) -> CognitiveEvent:
        return CognitiveEvent(
            event_id=self._next_id(),
            type="CONCEPT_FORMED",
            source=EventSource(origin=origin, document=document),
            input=concept.label,
            concepts=[concept.label],
            confidence=concept.confidence,
            memory_update=MemoryUpdateInfo(working=True, semantic=True, episodic=False),
        )

    def _relation_discovered_event(self, subject: str, predicate: str, obj: str,
                                    confidence: float, origin: str, document: str) -> CognitiveEvent:
        return CognitiveEvent(
            event_id=self._next_id(),
            type="RELATION_DISCOVERED",
            source=EventSource(origin=origin, document=document),
            input=f"{subject} {predicate} {obj}",
            concepts=[subject, obj],
            relations=[EventRelation(subject=subject, predicate=predicate, object=obj, confidence=confidence)],
            confidence=confidence,
            memory_update=MemoryUpdateInfo(working=True, semantic=True, episodic=False),
        )

    def _attribute_learned_event(self, entity: str, attribute: str, value: str,
                                  confidence: float, origin: str, document: str) -> CognitiveEvent:
        return CognitiveEvent(
            event_id=self._next_id(),
            type="ATTRIBUTE_LEARNED",
            source=EventSource(origin=origin, document=document),
            input=f"{entity} {attribute} {value}",
            concepts=[entity, attribute],
            confidence=confidence,
            memory_update=MemoryUpdateInfo(working=True, semantic=True, episodic=False),
        )

    def _meaning_extracted_event(self, language: LanguageUnderstandingResult,
                                  origin: str, document: str) -> CognitiveEvent:
        return CognitiveEvent(
            event_id=self._next_id(),
            type="MEANING_EXTRACTED",
            source=EventSource(origin=origin, document=document),
            input=f"{language.sentence_count} frasi, {language.word_count} parole",
            concepts=[],
            confidence=language.avg_confidence,
            memory_update=MemoryUpdateInfo(working=True, semantic=False, episodic=True),
        )

    def _rule_discovered_event(self, rule_text: str, origin: str, document: str) -> CognitiveEvent:
        return CognitiveEvent(
            event_id=self._next_id(),
            type="RULE_DISCOVERED",
            source=EventSource(origin=origin, document=document),
            input=rule_text,
            confidence=0.5,
            memory_update=MemoryUpdateInfo(working=True, semantic=True, episodic=False),
        )

    def create_event(self, event_type: str, source_origin: str = "",
                     source_document: str = "", content: str = "",
                     concepts: Optional[List[str]] = None,
                     relations: Optional[List[EventRelation]] = None,
                     confidence: float = 0.5,
                     memory_working: bool = False,
                     memory_semantic: bool = False,
                     memory_episodic: bool = False) -> CognitiveEvent:
        if concepts is None:
            concepts = []
        return CognitiveEvent(
            event_id=self._next_id(),
            type=event_type,
            source=EventSource(origin=source_origin, document=source_document),
            input=content[:200],
            content=content,
            concepts=concepts,
            relations=relations or [],
            confidence=confidence,
            memory_update=MemoryUpdateInfo(
                working=memory_working,
                semantic=memory_semantic,
                episodic=memory_episodic,
            ),
        )

    def create_contradiction_event(self, previous_belief: str, previous_source: str,
                                    previous_confidence: float, new_evidence: str,
                                    new_source: str, new_confidence: float) -> CognitiveEvent:
        from .cognitive_event import ContradictionInfo

        event = CognitiveEvent(
            event_id=self._next_id(),
            type="CONTRADICTION_DETECTED",
            source=EventSource(origin="import_engine", document=""),
            input=f"Contraddizione: {previous_belief} vs {new_evidence}",
            concepts=[previous_belief, new_evidence],
            confidence=min(previous_confidence, new_confidence),
            memory_update=MemoryUpdateInfo(working=True, semantic=False, episodic=True),
        )
        event.contradiction = ContradictionInfo(
            previous_belief=previous_belief,
            previous_source=previous_source,
            previous_confidence=previous_confidence,
            new_evidence=new_evidence,
            new_source=new_source,
            new_confidence=new_confidence,
            status="open",
        )
        return event
