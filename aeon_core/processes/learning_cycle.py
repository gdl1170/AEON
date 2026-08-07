from __future__ import annotations
import numpy as np
from dataclasses import dataclass, field
from ..models.cognitive_object import CognitiveObject, ObjectType, RelationType, SourceInfo
from ..models.memory import Memory, MemoryLevel
from ..models.knowledge_graph import KnowledgeGraph
from ..models.workspace import Workspace


@dataclass
class LearningResult:
    new_objects: list[str] = field(default_factory=list)
    new_relations: list[tuple[str, str, str]] = field(default_factory=list)
    updated_confidence: list[tuple[str, float]] = field(default_factory=list)
    error_reduced: float = 0.0
    insight: str = ""


class LearningCycle:

    def __init__(self):
        self.learning_threshold: float = 0.3
        self.base_learning_rate: float = 0.1

    def run(
        self,
        experience_vector: list[float],
        error: float,
        doubt: float,
        objects: dict[str, CognitiveObject],
        graph: KnowledgeGraph,
        memory: Memory,
        workspace: Workspace,
    ) -> LearningResult:
        result = LearningResult()

        if error < self.learning_threshold and doubt < self.learning_threshold:
            self._reinforce_confidence(objects, workspace, result)
            return result

        lr = self.base_learning_rate * (1.0 + error)

        candidate = self._create_from_experience(experience_vector, error, doubt, objects)
        objects[candidate.object_id] = candidate
        graph.add_object(candidate)
        memory.store(candidate.object_id, MemoryLevel.WORKING, candidate.confidence, candidate.importance)
        result.new_objects.append(candidate.object_id)

        connections = self._find_connections(experience_vector, objects, top_k=4)
        for target_id, sim in connections:
            candidate.add_relation(target_id, RelationType.RELATED_TO, weight=float(sim), confidence=float(sim))
            result.new_relations.append((candidate.object_id, target_id, RelationType.RELATED_TO.value))

        result.error_reduced = error * 0.3

        if error > 0.5:
            result.insight = f"Apprendimento significativo: errore={error:.2f}, {len(connections)} connessioni create"
        elif error > self.learning_threshold:
            result.insight = f"Apprendimento lieve: errore={error:.2f}"

        return result

    def _reinforce_confidence(self, objects: dict, workspace: Workspace, result: LearningResult):
        active = workspace.get_active(objects, min_score=0.1)
        for obj in active:
            old = obj.confidence
            obj.confidence = min(1.0, obj.confidence + 0.02)
            obj.access_count += 1
            result.updated_confidence.append((obj.object_id, obj.confidence))

    def _create_from_experience(self, vec: list[float], error: float, doubt: float, objects: dict) -> CognitiveObject:
        noise = np.random.randn(len(vec)).tolist() if vec else []
        state = [
            v * 0.7 + n * 0.03
            for v, n in zip(vec, noise)
        ] if vec and noise else (vec or [])
        return CognitiveObject(
            label=f"learning_{len(objects) + 1}",
            object_type=ObjectType.EXPERIENCE,
            vector=state,
            confidence=max(0.3, 1.0 - error),
            importance=min(1.0, 0.3 + error * 0.5),
        )

    def _find_connections(self, vec: list[float], objects: dict, top_k: int = 4) -> list[tuple[str, float]]:
        scored = []
        for oid, obj in objects.items():
            if obj.vector and vec and len(obj.vector) == len(vec):
                dot = sum(a * b for a, b in zip(obj.vector, vec))
                n1 = sum(a * a for a in obj.vector) ** 0.5
                n2 = sum(b * b for b in vec) ** 0.5
                sim = dot / (n1 * n2) if n1 > 0 and n2 > 0 else 0.0
                scored.append((oid, sim))
        scored.sort(key=lambda x: x[1], reverse=True)
        return scored[:top_k]
