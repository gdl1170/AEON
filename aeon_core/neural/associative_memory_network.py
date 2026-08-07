from __future__ import annotations
import numpy as np
from .base_network import BaseNetwork, NetworkOutput
from ..models.cognitive_object import RelationType


class AssociativeMemoryNetwork(BaseNetwork):

    def __init__(self, n_dims: int = 64):
        super().__init__("associative_memory", n_dims)
        self.hebbian_matrix: dict[tuple[str, str], float] = {}
        self.learning_rate: float = 0.05
        self.decay_rate: float = 0.01

    def forward(self, workspace, objects, graph, memory) -> NetworkOutput:
        output = NetworkOutput()
        active = workspace.get_active(objects, min_score=0.1)

        if len(active) < 2:
            return output

        for i in range(len(active)):
            for j in range(i + 1, len(active)):
                o1, o2 = active[i], active[j]
                key = self._key(o1.object_id, o2.object_id)
                sim = o1.similarity(o2)
                reinforcement = sim * self.learning_rate
                self.hebbian_matrix[key] = self.hebbian_matrix.get(key, 0) + reinforcement

                if self.hebbian_matrix[key] > 0.3:
                    existing_relations = o1.get_relations(RelationType.RELATED_TO)
                    already_connected = any(r.target_id == o2.object_id for r in existing_relations)
                    if not already_connected:
                        output.add_proposal(
                            "create_relation",
                            o1.object_id,
                            {
                                "target_id": o2.object_id,
                                "relation_type": RelationType.RELATED_TO.value,
                                "weight": min(1.0, self.hebbian_matrix[key]),
                                "confidence": min(1.0, sim * 0.8 + 0.2),
                            },
                            confidence=min(1.0, self.hebbian_matrix[key]),
                            source=self.name,
                        )

        self._decay()
        output.metadata["association_count"] = len(self.hebbian_matrix)
        return output

    def learn(self, error: float, context: dict):
        if error > 0.3:
            self.learning_rate = min(0.2, self.learning_rate * 1.1)
        else:
            self.learning_rate = max(0.01, self.learning_rate * 0.95)

    def _key(self, id1: str, id2: str) -> tuple[str, str]:
        return (id1, id2) if id1 < id2 else (id2, id1)

    def _decay(self):
        to_remove = []
        for key, strength in self.hebbian_matrix.items():
            self.hebbian_matrix[key] = strength - self.decay_rate
            if self.hebbian_matrix[key] <= 0:
                to_remove.append(key)
        for key in to_remove:
            del self.hebbian_matrix[key]

    def reset(self):
        self.hebbian_matrix.clear()
