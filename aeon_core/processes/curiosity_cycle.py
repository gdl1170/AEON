from __future__ import annotations
from dataclasses import dataclass, field
from ..models.cognitive_object import CognitiveObject, ObjectType
from ..models.cognitive_state import CognitiveState
from ..models.knowledge_graph import KnowledgeGraph


@dataclass
class CuriosityOutput:
    questions: list[str] = field(default_factory=list)
    goals: list[dict] = field(default_factory=list)
    explorations: list[str] = field(default_factory=list)
    curiosity_score: float = 0.0


class CuriosityCycle:

    def __init__(self):
        self.base_curiosity: float = 0.5
        self.novelty_bonus: float = 0.2
        self.gap_threshold: float = 0.3

    def run(self, objects: dict[str, CognitiveObject], state: CognitiveState, graph: KnowledgeGraph) -> CuriosityOutput:
        output = CuriosityOutput()

        knowledge_gaps = self._find_gaps(objects, graph)

        novelty = self._compute_novelty(objects)

        score = min(1.0, self.base_curiosity + novelty * self.novelty_bonus)
        output.curiosity_score = score

        if score > 0.5:
            for gap in knowledge_gaps[:3]:
                output.questions.append(f"Cosa sono i {gap['type']}?")
                output.goals.append({
                    "type": "explore",
                    "target": gap["type"],
                    "reason": f"Solo {gap['count']} oggetti di tipo {gap['type']}",
                    "priority": min(1.0, 0.3 + gap.get("ratio", 0) * 0.5),
                })

        if score > 0.7:
            type_distribution = {}
            for obj in objects.values():
                t = obj.object_type.value
                type_distribution[t] = type_distribution.get(t, 0) + 1
            rarest_type = min(type_distribution, key=type_distribution.get) if type_distribution else None
            if rarest_type:
                output.explorations.append(f"Esplorare {rarest_type}")

        return output

    def _find_gaps(self, objects: dict, graph: KnowledgeGraph) -> list[dict]:
        gaps = []
        type_counts = {}
        for obj in objects.values():
            t = obj.object_type.value
            type_counts[t] = type_counts.get(t, 0) + 1

        total = len(objects)
        if total > 0:
            for obj_type, count in type_counts.items():
                ratio = count / total
                if ratio < self.gap_threshold:
                    gaps.append({"type": obj_type, "count": count, "ratio": ratio})

        relation_counts = sum(len(o.relations) for o in objects.values())
        avg_relations = relation_counts / max(len(objects), 1)
        isolated = [o.label for o in objects.values() if len(o.relations) < avg_relations * 0.3 and o.label]
        if isolated:
            gaps.append({"type": "isolated_objects", "count": len(isolated), "ratio": len(isolated) / max(total, 1)})

        return gaps

    def _compute_novelty(self, objects: dict) -> float:
        obj_list = list(objects.values())
        if len(obj_list) < 2:
            return 1.0
        recent = sorted(obj_list, key=lambda x: x.created, reverse=True)[:5]
        if len(recent) < 2:
            return 0.5
        avg_sim = sum(recent[0].similarity(r) for r in recent[1:]) / max(len(recent) - 1, 1)
        return 1.0 - avg_sim
