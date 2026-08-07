from __future__ import annotations

import time
from collections import defaultdict
from typing import Dict, List, Optional, Set, Tuple

from aeon_core.cognitive_object import (
    CognitiveObject, ObjectType, Relation, EvolutionEvent,
)
from aeon_core.neural.language_network import LanguageNetwork as NaiveLanguageNetwork


class KnowledgeGraph:
    def __init__(self, language: Optional[NaiveLanguageNetwork] = None):
        self._nodes: Dict[str, CognitiveObject] = {}
        self._concept_index: Dict[str, str] = {}
        self._type_index: Dict[str, Set[str]] = defaultdict(set)
        self._relation_index: Dict[str, Set[str]] = defaultdict(set)
        self._lang = language or NaiveLanguageNetwork()

    def get(self, obj_id: str) -> Optional[CognitiveObject]:
        return self._nodes.get(obj_id)

    def find_by_concept(self, concept: str) -> Optional[CognitiveObject]:
        oid = self._concept_index.get(concept.lower())
        return self._nodes.get(oid) if oid else None

    def find_by_type(self, obj_type: ObjectType) -> List[CognitiveObject]:
        return [self._nodes[oid] for oid in self._type_index.get(obj_type.value, set()) if oid in self._nodes]

    def find_related(self, obj_id: str, predicate: Optional[str] = None) -> List[CognitiveObject]:
        obj = self._nodes.get(obj_id)
        if not obj:
            return []
        results = []
        for rel in obj.relations:
            if predicate and rel.predicate != predicate:
                continue
            target = self._nodes.get(rel.target_id)
            if target:
                results.append(target)
        for other in self._nodes.values():
            for rel in other.relations:
                if predicate and rel.predicate != predicate:
                    continue
                if rel.target_id == obj_id:
                    results.append(other)
        return results

    def get_all(self) -> List[CognitiveObject]:
        return list(self._nodes.values())

    def size(self) -> int:
        return len(self._nodes)

    def add_object(self, obj: CognitiveObject) -> None:
        self._nodes[obj.id] = obj
        self._concept_index[obj.concept.lower()] = obj.id
        self._type_index[obj.type.value].add(obj.id)
        for rel in obj.relations:
            self._relation_index[rel.predicate].add(obj.id)

    def add_relation(self, source_id: str, predicate: str, target_id: str, confidence: float = 1.0) -> None:
        source = self._nodes.get(source_id)
        target = self._nodes.get(target_id)
        if source and target:
            source.relations.append(Relation(predicate=predicate, target_id=target_id, confidence=confidence, source="manual"))
            self._relation_index[predicate].add(source_id)

    def remove_object(self, obj_id: str) -> None:
        obj = self._nodes.pop(obj_id, None)
        if obj:
            self._concept_index.pop(obj.concept.lower(), None)
            self._type_index[obj.type.value].discard(obj_id)
            for other in self._nodes.values():
                other.relations = [r for r in other.relations if r.target_id != obj_id]

    def merge_similar(self, threshold: float = 0.85) -> List[str]:
        merged_ids: List[str] = []
        items = list(self._nodes.values())
        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                a, b = items[i], items[j]
                if a.id in merged_ids or b.id in merged_ids:
                    continue
                if a.type != b.type:
                    continue
                sim = self._lang.similarity(a.concept, b.concept)
                if sim >= threshold:
                    self._merge_into(a, b)
                    merged_ids.append(b.id)
                    self._nodes.pop(b.id, None)
                    self._concept_index.pop(b.concept.lower(), None)
                    self._type_index[b.type.value].discard(b.id)
        return merged_ids

    def _merge_into(self, target: CognitiveObject, source: CognitiveObject) -> None:
        for k, v in source.properties.items():
            if k not in target.properties:
                target.properties[k] = v
        existing_targets = {(r.predicate, r.target_id) for r in target.relations}
        for r in source.relations:
            if (r.predicate, r.target_id) not in existing_targets:
                target.relations.append(r)
        total_imp = target.importance + source.importance
        if total_imp > 0:
            target.confidence = (target.confidence * target.importance + source.confidence * source.importance) / total_imp
        target.importance = max(target.importance, source.importance)
        target.access_count += source.access_count
        target.evolution_history.append(EvolutionEvent(timestamp=time.time(), event_type="merged",
                                                        description=f"merged {source.concept} into {target.concept}"))
        for other in self._nodes.values():
            if other.id == target.id:
                continue
            for rel in other.relations:
                if rel.target_id == source.id:
                    rel.target_id = target.id

    def to_dict(self) -> dict:
        return {"objects": [o.to_dict() for o in self._nodes.values()]}

    @classmethod
    def from_dict(cls, data: dict, language: Optional[NaiveLanguageNetwork] = None) -> KnowledgeGraph:
        kg = cls(language=language)
        for od in data.get("objects", []):
            kg.add_object(CognitiveObject.from_dict(od))
        return kg
