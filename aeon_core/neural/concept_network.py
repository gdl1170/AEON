from __future__ import annotations
import numpy as np
from typing import Optional
from .base_network import BaseNetwork, NetworkOutput
from ..models.cognitive_object import CognitiveObject, ObjectType


class ConceptNetwork(BaseNetwork):

    def __init__(self, n_dims: int = 64):
        super().__init__("concept_network", n_dims)
        self.similarity_threshold: float = 0.5

    def forward(self, workspace, objects, graph, memory) -> NetworkOutput:
        output = NetworkOutput()
        active_objs = workspace.get_active(objects)

        if not active_objs:
            return output

        query_vec = self._compute_context_vector(active_objs)

        candidates = graph.search(query_vec, top_k=10)
        for obj, sim in candidates:
            if sim >= self.similarity_threshold:
                output.activations[obj.object_id] = float(sim)
                output.add_proposal(
                    "activate_object",
                    obj.object_id,
                    {"similarity": float(sim), "label": obj.label},
                    confidence=float(sim),
                    source=self.name,
                )

        for obj in active_objs:
            related = graph.get_related(obj.object_id)
            for rel_obj in related:
                rel_sim = obj.similarity(rel_obj)
                if rel_sim > self.activation_threshold:
                    output.activations[rel_obj.object_id] = max(
                        output.activations.get(rel_obj.object_id, 0), float(rel_sim)
                    )

        return output

    def _compute_context_vector(self, objects: list[CognitiveObject]) -> list[float]:
        vectors = [o.vector for o in objects if o.vector]
        if not vectors:
            return [0.0] * self.n_dims
        avg = np.mean(vectors, axis=0)
        norm = np.linalg.norm(avg)
        if norm > 0:
            avg = avg / norm
        return avg.tolist()
