from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional
from ..models.cognitive_object import CognitiveObject, ObjectType, RelationType
from ..models.cognitive_state import CognitiveState
from ..models.knowledge_graph import KnowledgeGraph
from ..models.workspace import Workspace


@dataclass
class ReflectionReport:
    conflicts: list[dict] = field(default_factory=list)
    inconsistencies: list[dict] = field(default_factory=list)
    missing_relations: list[dict] = field(default_factory=list)
    gaps: list[dict] = field(default_factory=list)
    suggestions: list[dict] = field(default_factory=list)

    def has_issues(self) -> bool:
        return bool(self.conflicts or self.inconsistencies or self.missing_relations or self.gaps)


class ReflectionCycle:

    def __init__(self):
        self.confidence_threshold: float = 0.3
        self.similarity_threshold: float = 0.85

    def run(self, objects: dict[str, CognitiveObject], state: CognitiveState, graph: KnowledgeGraph, workspace: Workspace) -> ReflectionReport:
        report = ReflectionReport()
        all_objects = list(objects.values())

        self._detect_conflicts(all_objects, report)
        self._detect_inconsistencies(all_objects, graph, report)
        self._detect_missing_relations(all_objects, graph, report)
        self._detect_knowledge_gaps(all_objects, state, report)

        return report

    def _detect_conflicts(self, all_objects: list, report: ReflectionReport):
        for i in range(len(all_objects)):
            for j in range(i + 1, len(all_objects)):
                o1, o2 = all_objects[i], all_objects[j]
                if o1.object_type == ObjectType.FACT and o2.object_type == ObjectType.FACT:
                    sim = o1.similarity(o2)
                    if sim > self.similarity_threshold:
                        shared_keys = set(o1.properties) & set(o2.properties)
                        for key in shared_keys:
                            if o1.properties[key] != o2.properties[key]:
                                report.conflicts.append({
                                    "object_a": o1.object_id,
                                    "label_a": o1.label,
                                    "object_b": o2.object_id,
                                    "label_b": o2.label,
                                    "property": key,
                                    "value_a": o1.properties[key],
                                    "value_b": o2.properties[key],
                                    "severity": "high" if o1.confidence > 0.5 and o2.confidence > 0.5 else "medium",
                                })

    def _detect_inconsistencies(self, all_objects: list, graph: KnowledgeGraph, report: ReflectionReport):
        for obj in all_objects:
            if obj.object_type == ObjectType.DEDUCTION:
                for rel in obj.get_relations(RelationType.DERIVED_FROM):
                    premises = [
                        graph.get_object(rel.target_id)
                        for rel in obj.get_relations(RelationType.DERIVED_FROM)
                    ]
                    conclusions = [
                        graph.get_object(rel.target_id)
                        for rel in obj.get_relations(RelationType.IS_A)
                    ]
                    for premise in premises:
                        if premise:
                            for conclusion in conclusions:
                                if conclusion:
                                    p_sim = obj.similarity(premise)
                                    c_sim = obj.similarity(conclusion)
                                    if p_sim < 0.3 or c_sim < 0.3:
                                        report.inconsistencies.append({
                                            "deduction_id": obj.object_id,
                                            "premise": premise.label,
                                            "conclusion": conclusion.label,
                                            "premise_similarity": float(p_sim),
                                            "conclusion_similarity": float(c_sim),
                                        })

    def _detect_missing_relations(self, all_objects: list, graph: KnowledgeGraph, report: ReflectionReport):
        for i in range(len(all_objects)):
            for j in range(i + 1, len(all_objects)):
                o1, o2 = all_objects[i], all_objects[j]
                sim = o1.similarity(o2)
                if sim > 0.7:
                    o1_labels = [r.target_id for r in o1.get_relations(RelationType.RELATED_TO)]
                    if o2.object_id not in o1_labels:
                        report.missing_relations.append({
                            "source_id": o1.object_id,
                            "source_label": o1.label,
                            "target_id": o2.object_id,
                            "target_label": o2.label,
                            "similarity": float(sim),
                            "suggested_type": RelationType.RELATED_TO.value,
                        })

    def _detect_knowledge_gaps(self, all_objects: list, state: CognitiveState, report: ReflectionReport):
        if state.curiosity_score > 0.6:
            type_counts = {}
            for obj in all_objects:
                t = obj.object_type.value
                type_counts[t] = type_counts.get(t, 0) + 1
            avg_per_type = len(all_objects) / max(len(type_counts), 1)
            for obj_type, count in type_counts.items():
                if count < avg_per_type * 0.5 and count < 3:
                    report.gaps.append({
                        "type": obj_type,
                        "count": count,
                        "expected": int(avg_per_type),
                        "suggestion": f"Pochi oggetti di tipo {obj_type}. Considerare acquisizione.",
                    })
