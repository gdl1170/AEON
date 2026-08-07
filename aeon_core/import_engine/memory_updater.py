from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from .cognitive_event import CognitiveEvent, EventRelation, MemoryUpdateInfo
from .cognitive_event_types import ErrorEventType, MemoryEventType
from .event_generator import CognitiveEventGenerator


@dataclass
class MemoryUpdateResult:
    events: List[CognitiveEvent] = field(default_factory=list)
    merged_count: int = 0
    new_count: int = 0
    contradiction_count: int = 0
    total_processed: int = 0


class MemoryUpdater:
    def __init__(self, similarity_threshold: float = 0.75):
        self.similarity_threshold = similarity_threshold

    def update(self, cognitive_events: List[CognitiveEvent],
               existing_knowledge: Dict[str, Any],
               generator: CognitiveEventGenerator) -> MemoryUpdateResult:
        result = MemoryUpdateResult()

        for event in cognitive_events:
            result.total_processed += 1

            for concept in event.concepts:
                concept_lower = concept.lower().strip()
                if not concept_lower:
                    continue

                match = self._find_most_similar(concept_lower, existing_knowledge)

                if match and match[1] >= self.similarity_threshold:
                    existing_label, similarity = match
                    merged_event = self._create_merged_event(event, concept, existing_label, similarity)
                    result.events.append(merged_event)
                    result.merged_count += 1
                    self._merge_into_knowledge(existing_knowledge, existing_label, event)
                else:
                    new_event = self._create_new_event(event, concept)
                    result.events.append(new_event)
                    result.new_count += 1
                    self._add_to_knowledge(existing_knowledge, concept, event)

            for rel in event.relations:
                rel_key = (rel.subject.lower(), rel.predicate.lower(), rel.object.lower())
                if self._relation_exists(existing_knowledge, rel_key):
                    continue
                if self._is_contradictory_relation(existing_knowledge, rel):
                    result.contradiction_count += 1

        return result

    def _find_most_similar(self, concept: str, knowledge: Dict) -> Optional[Tuple[str, float]]:
        best_match = None
        best_sim = 0.0

        for key in knowledge.get("concepts", {}):
            sim = self._text_similarity(concept, key)
            if sim > best_sim:
                best_sim = sim
                best_match = key

        if best_match and best_sim >= self.similarity_threshold:
            return (best_match, best_sim)
        return None

    def _text_similarity(self, a: str, b: str) -> float:
        a_words = set(a.lower().split())
        b_words = set(b.lower().split())
        if not a_words or not b_words:
            return 0.0
        intersection = a_words & b_words
        union = a_words | b_words
        jaccard = len(intersection) / max(len(union), 1)

        if a.lower() == b.lower():
            return 1.0
        if a.lower() in b.lower() or b.lower() in a.lower():
            return 0.85

        return jaccard

    def _merge_into_knowledge(self, knowledge: Dict, existing_label: str, event: CognitiveEvent) -> None:
        concepts = knowledge.setdefault("concepts", {})
        if existing_label in concepts:
            existing = concepts[existing_label]
            existing["confidence"] = max(existing.get("confidence", 0.5), event.confidence)
            existing["access_count"] = existing.get("access_count", 0) + 1
            existing["sources"] = list(set(
                existing.get("sources", []) + [event.source.origin]
            ))

    def _add_to_knowledge(self, knowledge: Dict, concept: str, event: CognitiveEvent) -> None:
        concepts = knowledge.setdefault("concepts", {})
        concept_lower = concept.lower().strip()
        if concept_lower and concept_lower not in concepts:
            concepts[concept_lower] = {
                "label": concept,
                "confidence": event.confidence,
                "access_count": 1,
                "sources": [event.source.origin],
                "created_by": event.event_id,
            }

    def _create_merged_event(self, event: CognitiveEvent, concept: str,
                              existing_label: str, similarity: float) -> CognitiveEvent:
        return CognitiveEvent(
            event_id=f"evt_merge_{event.event_id}",
            type="MEMORY_MERGED",
            source=event.source,
            input=f"Merge: {concept} → {existing_label} (sim: {similarity:.2f})",
            concepts=[concept, existing_label],
            confidence=max(event.confidence, 0.8),
            memory_update=MemoryUpdateInfo(working=True, semantic=True, episodic=True),
        )

    def _create_new_event(self, event: CognitiveEvent, concept: str) -> CognitiveEvent:
        return CognitiveEvent(
            event_id=f"evt_new_{event.event_id}",
            type="MEMORY_CREATED",
            source=event.source,
            input=f"Nuovo concetto: {concept}",
            concepts=[concept],
            confidence=event.confidence,
            memory_update=MemoryUpdateInfo(working=True, semantic=True, episodic=False),
        )

    def _relation_exists(self, knowledge: Dict, rel_key: Tuple[str, str, str]) -> bool:
        for existing in knowledge.get("relations", []):
            existing_key = (
                existing.get("subject", "").lower(),
                existing.get("predicate", "").lower(),
                existing.get("object", "").lower(),
            )
            if existing_key == rel_key:
                return True
        return False

    def _is_contradictory_relation(self, knowledge: Dict, rel: EventRelation) -> bool:
        opposite_pairs = [
            ("positivo", "negativo"), ("vero", "falso"),
            ("presente", "assente"), ("grande", "piccolo"),
        ]
        for existing in knowledge.get("relations", []):
            if existing.get("subject", "").lower() == rel.subject.lower():
                existing_obj = existing.get("object", "").lower()
                new_obj = rel.object.lower()
                for a, b in opposite_pairs:
                    if (existing_obj == a and new_obj == b) or (existing_obj == b and new_obj == a):
                        return True
        return False
