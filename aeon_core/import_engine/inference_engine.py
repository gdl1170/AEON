from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .cognitive_event import CognitiveEvent, EventRelation, EventSource, MemoryUpdateInfo
from .cognitive_event_types import ReasoningEventType


@dataclass
class InferenceResult:
    events: List[CognitiveEvent] = field(default_factory=list)
    deductions: List[str] = field(default_factory=list)
    abductions: List[str] = field(default_factory=list)
    conclusions: List[str] = field(default_factory=list)
    count: int = 0


class InferenceEngine:
    def __init__(self):
        self.inference_counter: int = 0

    def process(self, cognitive_events: List[CognitiveEvent],
                existing_knowledge: Optional[Dict] = None) -> InferenceResult:
        result = InferenceResult()

        all_concepts = self._collect_concepts(cognitive_events)
        all_relations = self._collect_relations(cognitive_events)

        deductions = self._deduce(all_concepts, all_relations, existing_knowledge or {})
        for deduction in deductions:
            event = CognitiveEvent(
                event_id=f"inf_{self.inference_counter:06d}",
                type="DEDUCTION_PERFORMED",
                source=EventSource(origin="inference_engine", document=""),
                input=deduction,
                concepts=[deduction.split()[0]] if deduction else [],
                confidence=0.6,
                memory_update=MemoryUpdateInfo(working=True, semantic=True, episodic=False),
            )
            result.events.append(event)
            result.deductions.append(deduction)
            self.inference_counter += 1

        abductions = self._abduce(all_concepts, all_relations)
        for abduction in abductions:
            event = CognitiveEvent(
                event_id=f"inf_{self.inference_counter:06d}",
                type="ABDUCTION_PERFORMED",
                source=EventSource(origin="inference_engine", document=""),
                input=abduction,
                concepts=[abduction.split()[0]] if abduction else [],
                confidence=0.4,
                memory_update=MemoryUpdateInfo(working=True, semantic=False, episodic=True),
            )
            result.events.append(event)
            result.abductions.append(abduction)
            self.inference_counter += 1

        conclusions = self._conclude(all_concepts, all_relations)
        for conclusion in conclusions:
            event = CognitiveEvent(
                event_id=f"inf_{self.inference_counter:06d}",
                type="CONCLUSION_REACHED",
                source=EventSource(origin="inference_engine", document=""),
                input=conclusion,
                concepts=[],
                confidence=0.5,
                memory_update=MemoryUpdateInfo(working=True, semantic=True, episodic=True),
            )
            result.events.append(event)
            result.conclusions.append(conclusion)
            self.inference_counter += 1

        result.count = len(result.events)
        return result

    def _collect_concepts(self, events: List[CognitiveEvent]) -> set:
        concepts = set()
        for event in events:
            for c in event.concepts:
                concepts.add(c.lower())
        return concepts

    def _collect_relations(self, events: List[CognitiveEvent]) -> List[EventRelation]:
        relations = []
        for event in events:
            relations.extend(event.relations)
        return relations

    def _deduce(self, concepts: set, relations: List[EventRelation],
                knowledge: Dict) -> List[str]:
        deductions = []

        for rel in relations:
            subj = rel.subject.lower()
            obj = rel.object.lower()
            pred = rel.predicate

            if pred == "IS_A":
                deductions.append(f"{subj} è un tipo di {obj}")
            elif pred == "PART_OF":
                deductions.append(f"{obj} contiene {subj}")
            elif pred == "CAUSES":
                deductions.append(f"Se {subj} allora {obj}")
            elif pred == "USES":
                deductions.append(f"{subj} richiede {obj}")
            elif pred == "PRODUCES":
                deductions.append(f"{subj} genera {obj}")
            elif pred == "COMPOSED_OF":
                deductions.append(f"{obj} è un componente di {subj}")

        return deductions[:10]

    def _abduce(self, concepts: set, relations: List[EventRelation]) -> List[str]:
        abductions = []
        for rel in relations:
            if rel.predicate == "CAUSES":
                abductions.append(
                    f"Osservato: {rel.object}. Possibile causa: {rel.subject}."
                )
            elif rel.predicate == "PRODUCES":
                abductions.append(
                    f"Osservato: {rel.object}. Potrebbe essere prodotto da: {rel.subject}."
                )
        return abductions[:5]

    def _conclude(self, concepts: set, relations: List[EventRelation]) -> List[str]:
        conclusions = []

        for rel in relations:
            subj = rel.subject.lower()
            obj = rel.object.lower()
            pred = rel.predicate

            if pred == "IS_A" and obj:
                conclusions.append(f"Conclusione: {rel.subject} appartiene alla categoria {rel.object}")
            if pred == "CAUSES":
                conclusions.append(f"Conclusione: {rel.subject} influenza {rel.object}")

        if not conclusions and concepts:
            concepts_list = sorted(concepts)[:3]
            conclusions.append(f"Acquisiti {len(concepts)} concetti: {', '.join(concepts_list)}")

        return conclusions[:5]
