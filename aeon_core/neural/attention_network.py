from __future__ import annotations
import numpy as np
from .base_network import BaseNetwork, NetworkOutput
from ..models.cognitive_object import CognitiveObject


class AttentionNetwork(BaseNetwork):

    def __init__(self, n_dims: int = 64):
        super().__init__("attention_network", n_dims)
        self.focus_bias: float = 0.2

    def forward(self, workspace, objects, graph, memory) -> NetworkOutput:
        output = NetworkOutput()
        all_objects = list(objects.values())
        if not all_objects:
            return output

        query_vec = self._build_query_vector(workspace, objects)

        max_updated = max(o.updated for o in all_objects)

        scores = []
        for obj in all_objects:
            if obj.vector is not None and len(obj.vector) == len(query_vec):
                dot = sum(a * b for a, b in zip(obj.vector, query_vec))
                n1 = sum(a * a for a in obj.vector) ** 0.5
                n2 = sum(b * b for b in query_vec) ** 0.5
                vec_sim = dot / (n1 * n2) if n1 > 0 and n2 > 0 else 0.0
            else:
                vec_sim = 0.0

            # Recency normalised against the most recently updated object in
            # the set: that object gets 1.0, older ones decay gently. A long
            # age since *creation* must not penalise a just-touched object.
            age = max_updated - obj.updated
            recency = 1.0 / (1.0 + age) if age > 0 else 1.0
            importance = obj.importance
            confidence = obj.confidence

            score = vec_sim * 0.4 + recency * 0.15 + importance * 0.25 + confidence * 0.2
            scores.append((obj.object_id, score))

        scores.sort(key=lambda x: x[1], reverse=True)

        for oid, score in scores:
            if score >= self.activation_threshold:
                output.activations[oid] = score
                if score > 0.6:
                    output.add_proposal(
                        "focus_attention",
                        oid,
                        {"attention_score": score, "label": objects[oid].label},
                        confidence=score,
                        source=self.name,
                    )

        output.metadata["attention_distribution"] = {
            "mean": float(np.mean([s[1] for s in scores])),
            "max": float(np.max([s[1] for s in scores])),
            "active_focus": [s[0] for s in scores[:5]],
        }

        return output

    def _build_query_vector(self, workspace, objects) -> list[float]:
        active = workspace.get_active(objects, min_score=0.1)
        vectors = [o.vector for o in active if o.vector]
        if not vectors:
            return [0.0] * self.n_dims
        avg = np.mean(vectors, axis=0)
        norm = np.linalg.norm(avg)
        if norm > 0:
            avg = avg / norm
        return avg.tolist()
