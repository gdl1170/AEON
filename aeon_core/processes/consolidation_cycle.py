from __future__ import annotations
import time
import heapq
from dataclasses import dataclass, field
from ..models.cognitive_object import CognitiveObject
from ..models.memory import Memory, MemoryLevel


@dataclass
class ConsolidationPlan:
    merge_candidates: list[tuple[str, str, float]] = field(default_factory=list)
    forget_candidates: list[str] = field(default_factory=list)
    promote_candidates: list[tuple[str, MemoryLevel, MemoryLevel]] = field(default_factory=list)
    reorganize: list[dict] = field(default_factory=list)


class ConsolidationCycle:

    def __init__(self):
        self.merge_threshold: float = 0.85
        self.forget_confidence_threshold: float = 0.05
        self.forget_importance_threshold: float = 0.1
        self.forget_age_threshold: float = 7200
        self.promote_confidence_threshold: float = 0.6
        self.promote_access_threshold: int = 3

    def run(self, objects: dict[str, CognitiveObject], memory: Memory) -> ConsolidationPlan:
        plan = ConsolidationPlan()

        self._find_merge_candidates(objects, plan)
        self._find_forget_candidates(objects, plan)
        self._find_promote_candidates(memory, plan)
        self._find_reorganization(objects, memory, plan)

        return plan

    def _find_merge_candidates(self, objects: dict, plan: ConsolidationPlan):
        obj_list = list(objects.values())
        for i in range(len(obj_list)):
            for j in range(i + 1, len(obj_list)):
                o1, o2 = obj_list[i], obj_list[j]
                sim = o1.similarity(o2)
                if sim >= self.merge_threshold:
                    plan.merge_candidates.append((o1.object_id, o2.object_id, float(sim)))

    def _find_forget_candidates(self, objects: dict, plan: ConsolidationPlan):
        now = time.time()
        for oid, obj in objects.items():
            age = now - obj.created
            if obj.confidence < self.forget_confidence_threshold and obj.importance < self.forget_importance_threshold:
                if age > self.forget_age_threshold:
                    plan.forget_candidates.append(oid)

    def _find_promote_candidates(self, memory: Memory, plan: ConsolidationPlan):
        for oid, item in memory.working.items():
            if item.confidence >= self.promote_confidence_threshold and item.access_count >= self.promote_access_threshold:
                plan.promote_candidates.append((oid, MemoryLevel.WORKING, MemoryLevel.SEMANTIC))
        for oid, item in memory.semantic.items():
            if item.access_count >= 5 and item.confidence >= 0.8:
                plan.promote_candidates.append((oid, MemoryLevel.SEMANTIC, MemoryLevel.EPISODIC))

    def _find_reorganization(self, objects: dict, memory: Memory, plan: ConsolidationPlan):
        type_counts = {}
        for obj in objects.values():
            t = obj.object_type.value
            type_counts[t] = type_counts.get(t, 0) + 1

        total = len(objects)
        if total > 0:
            for obj_type, count in type_counts.items():
                ratio = count / total
                if ratio > 0.8 and count > 10:
                    plan.reorganize.append({
                        "type": obj_type,
                        "count": count,
                        "ratio": ratio,
                        "action": "consider_split",
                        "suggestion": f"Tipo {obj_type} domina ({ratio:.0%}). Considerare sotto-categorizzazione.",
                    })
