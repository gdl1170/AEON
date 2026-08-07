from __future__ import annotations
import time
from dataclasses import dataclass, field
from typing import Optional
from .cognitive_object import CognitiveObject, Relation, RelationType


@dataclass
class KnowledgeGraph:
    objects: dict[str, CognitiveObject] = field(default_factory=dict)
    indices: dict[str, set[str]] = field(default_factory=dict)

    def add_object(self, obj: CognitiveObject):
        self.objects[obj.object_id] = obj
        self._index_object(obj)

    def get_object(self, object_id: str) -> Optional[CognitiveObject]:
        return self.objects.get(object_id)

    def remove_object(self, object_id: str):
        self.objects.pop(object_id, None)
        for rel_type in self.indices:
            self.indices[rel_type].discard(object_id)

    def get_related(self, object_id: str, relation_type: Optional[RelationType] = None) -> list[CognitiveObject]:
        obj = self.objects.get(object_id)
        if not obj:
            return []
        relations = obj.get_relations(relation_type)
        related = []
        for rel in relations:
            target = self.objects.get(rel.target_id)
            if target:
                related.append(target)
        return related

    def find_by_label(self, label: str, exact: bool = True) -> list[CognitiveObject]:
        results = []
        for obj in self.objects.values():
            if exact and obj.label.lower() == label.lower():
                results.append(obj)
            elif not exact and label.lower() in obj.label.lower():
                results.append(obj)
        return results

    def find_by_type(self, object_type) -> list[CognitiveObject]:
        return [o for o in self.objects.values() if o.object_type == object_type]

    def search(self, query_vector: list[float], top_k: int = 10) -> list[tuple[CognitiveObject, float]]:
        scored = []
        for obj in self.objects.values():
            if obj.vector and len(obj.vector) == len(query_vector):
                dot = sum(a * b for a, b in zip(obj.vector, query_vector))
                n1 = sum(a * a for a in obj.vector) ** 0.5
                n2 = sum(b * b for b in query_vector) ** 0.5
                sim = dot / (n1 * n2) if n1 > 0 and n2 > 0 else 0.0
                scored.append((obj, sim))
        scored.sort(key=lambda x: x[1], reverse=True)
        return scored[:top_k]

    def merge_similar(self, threshold: float = 0.85) -> int:
        merged = 0
        ids = list(self.objects.keys())
        for i in range(len(ids)):
            if ids[i] not in self.objects:
                continue
            o1 = self.objects[ids[i]]
            for j in range(i + 1, len(ids)):
                if ids[j] not in self.objects:
                    continue
                o2 = self.objects[ids[j]]
                sim = o1.similarity(o2)
                if sim >= threshold:
                    for rel in o2.relations:
                        if rel.target_id != o1.object_id:
                            o1.add_relation(rel.target_id, rel.relation_type, rel.weight, max(o1.confidence, o2.confidence))
                    o1.access_count += o2.access_count
                    o1.confidence = max(o1.confidence, o2.confidence)
                    o1.importance = max(o1.importance, o2.importance)
                    self.remove_object(o2.object_id)
                    merged += 1
        return merged

    def _index_object(self, obj: CognitiveObject):
        for rel in obj.relations:
            rt = rel.relation_type.value
            if rt not in self.indices:
                self.indices[rt] = set()
            self.indices[rt].add(obj.object_id)

    def stats(self) -> dict:
        type_counts = {}
        for obj in self.objects.values():
            t = obj.object_type.value
            type_counts[t] = type_counts.get(t, 0) + 1
        return {
            "total_objects": len(self.objects),
            "total_relations": sum(len(o.relations) for o in self.objects.values()),
            "by_type": type_counts,
        }

    def to_dict(self) -> dict:
        return {
            "objects": {oid: obj.to_dict() for oid, obj in self.objects.items()},
        }

    @classmethod
    def from_dict(cls, data: dict) -> KnowledgeGraph:
        kg = cls()
        for oid, obj_data in data.get("objects", {}).items():
            kg.add_object(CognitiveObject.from_dict(obj_data))
        return kg
