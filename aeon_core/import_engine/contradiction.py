from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

from .cognitive_event import CognitiveEvent, ContradictionInfo
from .cognitive_event_types import ErrorEventType
from .concept_extractor import ExtractedRelation
from .event_generator import CognitiveEventGenerator


@dataclass
class ContradictionCheckResult:
    contradictions: List[CognitiveEvent] = field(default_factory=list)
    count: int = 0


class ContradictionDetector:
    def __init__(self):
        self.opposite_pairs: List[Tuple[str, str]] = [
            ("vero", "falso"),
            ("presente", "assente"),
            ("positivo", "negativo"),
            ("grande", "piccolo"),
            ("alto", "basso"),
            ("veloce", "lento"),
            ("caldo", "freddo"),
            ("nuovo", "vecchio"),
            ("aperto", "chiuso"),
            ("dentro", "fuori"),
            ("vita", "morte"),
            ("creazione", "distruzione"),
            ("ordine", "caos"),
            ("sì", "no"),
            ("vero", "falso"),
        ]

    def check_relations(self, new_relations: List[ExtractedRelation],
                        existing_concepts: Dict[str, List[str]],
                        generator: CognitiveEventGenerator,
                        source_origin: str = "import_engine") -> ContradictionCheckResult:
        result = ContradictionCheckResult()

        for rel in new_relations:
            subj_lower = rel.subject.lower()
            obj_lower = rel.object.lower()

            for existing_pred, existing_objects in existing_concepts.items():
                if subj_lower in existing_concepts:
                    for existing_obj in existing_concepts[subj_lower]:
                        if self._is_contradictory(rel.predicate, existing_pred, obj_lower, existing_obj):
                            event = generator.create_contradiction_event(
                                previous_belief=f"{rel.subject} {existing_pred} {existing_obj}",
                                previous_source="memoria_esistente",
                                previous_confidence=0.8,
                                new_evidence=f"{rel.subject} {rel.predicate} {rel.object}",
                                new_source=source_origin,
                                new_confidence=rel.confidence,
                            )
                            result.contradictions.append(event)

            for pair in self.opposite_pairs:
                if (obj_lower == pair[0] and any(pair[1] in str(objs).lower() for objs in existing_concepts.get(subj_lower, []))):
                    event = generator.create_contradiction_event(
                        previous_belief=f"{rel.subject} è {pair[1]}",
                        previous_source="memoria_esistente",
                        previous_confidence=0.7,
                        new_evidence=f"{rel.subject} è {rel.object}",
                        new_source=source_origin,
                        new_confidence=rel.confidence,
                    )
                    result.contradictions.append(event)
                    break

        result.count = len(result.contradictions)
        return result

    def _is_contradictory(self, pred1: str, pred2: str, obj1: str, obj2: str) -> bool:
        obj1_lower = obj1.lower()
        obj2_lower = obj2.lower()

        for a, b in self.opposite_pairs:
            if (obj1_lower == a and obj2_lower == b) or (obj1_lower == b and obj2_lower == a):
                return True

        negation_patterns = ["non è", "non ha", "non può"]
        for pat in negation_patterns:
            if pat in pred1.lower() and pat not in pred2.lower():
                if obj1_lower == obj2_lower:
                    return True

        return False

    def check_event_against_knowledge(self, event: CognitiveEvent,
                                       known_facts: Dict[str, Dict],
                                       generator: CognitiveEventGenerator) -> ContradictionCheckResult:
        result = ContradictionCheckResult()

        for concept in event.concepts:
            concept_lower = concept.lower()
            if concept_lower in known_facts:
                fact = known_facts[concept_lower]
                for rel in event.relations:
                    known_rels = fact.get("relations", [])
                    for known_rel in known_rels:
                        if (rel.subject.lower() == known_rel.get("subject", "").lower() and
                                rel.object.lower() != known_rel.get("object", "").lower()):
                            contradiction_event = generator.create_contradiction_event(
                                previous_belief=f"{rel.subject} {known_rel.get('predicate', '?')} {known_rel.get('object', '?')}",
                                previous_source=fact.get("source", "memoria_esistente"),
                                previous_confidence=known_rel.get("confidence", 0.5),
                                new_evidence=f"{rel.subject} {rel.predicate} {rel.object}",
                                new_source=event.source.origin,
                                new_confidence=rel.confidence,
                            )
                            result.contradictions.append(contradiction_event)

        result.count = len(result.contradictions)
        return result
