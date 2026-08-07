from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional
from ..models.cognitive_object import CognitiveObject, RelationType, ObjectType


@dataclass
class OntologyRelation:
    source_id: str = ""
    target_id: str = ""
    relation_type: RelationType = RelationType.RELATED_TO
    confidence: float = 0.5
    weight: float = 0.5
    motivation: str = ""

    def to_dict(self) -> dict:
        return {
            "source": self.source_id[:12],
            "target": self.target_id[:12],
            "type": self.relation_type.value,
            "confidence": self.confidence,
            "weight": self.weight,
            "motivation": self.motivation,
        }


class OntologyBuilder:

    def __init__(self):
        self.relation_threshold: float = 0.4
        self.is_a_threshold: float = 0.7

    def build_relations(
        self,
        objects: list[CognitiveObject],
        all_objects: dict[str, CognitiveObject],
    ) -> list[OntologyRelation]:
        relations: list[OntologyRelation] = []

        relations.extend(self._find_is_a_relations(objects, all_objects))
        relations.extend(self._find_part_of_relations(objects))
        relations.extend(self._find_domain_relations(objects))
        relations.extend(self._find_co_occurrence_relations(objects))

        return relations

    def _find_is_a_relations(
        self, objects: list[CognitiveObject], all_objects: dict[str, CognitiveObject]
    ) -> list[OntologyRelation]:
        relations = []
        for obj in objects:
            for other_id, other in all_objects.items():
                if other.object_id == obj.object_id:
                    continue
                if other.object_type == ObjectType.ABSTRACTION:
                    sim = obj.similarity(other)
                    if sim >= self.is_a_threshold:
                        relations.append(OntologyRelation(
                            source_id=obj.object_id,
                            target_id=other.object_id,
                            relation_type=RelationType.IS_A,
                            confidence=sim * 0.9,
                            weight=sim,
                            motivation=f"{obj.label} è un tipo di {other.label} (sim={sim:.2f})",
                        ))
        return relations

    def _find_part_of_relations(self, objects: list[CognitiveObject]) -> list[OntologyRelation]:
        relations = []
        labels = [(o.object_id, o.label.lower()) for o in objects if o.label]
        for i in range(len(labels)):
            for j in range(len(labels)):
                if i == j:
                    continue
                id_i, label_i = labels[i]
                id_j, label_j = labels[j]
                if label_i in label_j and len(label_i) < len(label_j) * 0.8:
                    relations.append(OntologyRelation(
                        source_id=id_i,
                        target_id=id_j,
                        relation_type=RelationType.PART_OF,
                        confidence=0.6,
                        weight=0.5,
                        motivation=f"{label_i} è parte di {label_j}",
                    ))
                if label_j in label_i and len(label_j) < len(label_i) * 0.8:
                    relations.append(OntologyRelation(
                        source_id=id_j,
                        target_id=id_i,
                        relation_type=RelationType.PART_OF,
                        confidence=0.6,
                        weight=0.5,
                        motivation=f"{label_j} è parte di {label_i}",
                    ))
        return relations

    def _find_domain_relations(self, objects: list[CognitiveObject]) -> list[OntologyRelation]:
        relations = []
        domain_groups: dict[str, list[CognitiveObject]] = {}
        for obj in objects:
            domain = obj.properties.get("domain", "general")
            if domain not in domain_groups:
                domain_groups[domain] = []
            domain_groups[domain].append(obj)

        for domain, group in domain_groups.items():
            if len(group) >= 2:
                for i in range(len(group)):
                    for j in range(i + 1, len(group)):
                        sim = group[i].similarity(group[j])
                        rel_type = RelationType.RELATED_TO
                        if sim > 0.6:
                            rel_type = RelationType.IS_A
                        relations.append(OntologyRelation(
                            source_id=group[i].object_id,
                            target_id=group[j].object_id,
                            relation_type=rel_type,
                            confidence=min(0.8, 0.4 + sim * 0.4),
                            weight=sim,
                            motivation=f"Stesso dominio '{domain}' (sim={sim:.2f})",
                        ))
        return relations

    def _find_co_occurrence_relations(self, objects: list[CognitiveObject]) -> list[OntologyRelation]:
        relations = []
        fragments: dict[str, list[CognitiveObject]] = {}
        for obj in objects:
            fid = obj.properties.get("fragment_id", "")
            if fid:
                if fid not in fragments:
                    fragments[fid] = []
                fragments[fid].append(obj)

        for fid, group in fragments.items():
            if len(group) >= 2:
                for i in range(len(group)):
                    for j in range(i + 1, len(group)):
                        relations.append(OntologyRelation(
                            source_id=group[i].object_id,
                            target_id=group[j].object_id,
                            relation_type=RelationType.RELATED_TO,
                            confidence=0.4,
                            weight=0.4,
                            motivation=f"Co-occorrenza nel frammento {fid[:12]}",
                        ))
        return relations
