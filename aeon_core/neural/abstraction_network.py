from __future__ import annotations
import numpy as np
from .base_network import BaseNetwork, NetworkOutput
from ..models.cognitive_object import CognitiveObject, ObjectType


class AbstractionNetwork(BaseNetwork):

    def __init__(self, n_dims: int = 64):
        super().__init__("abstraction_network", n_dims)
        self.cluster_threshold: float = 0.65

    def forward(self, workspace, objects, graph, memory) -> NetworkOutput:
        output = NetworkOutput()
        all_objects = list(objects.values())

        if len(all_objects) < 3:
            return output

        concept_objects = [o for o in all_objects if o.object_type in (ObjectType.CONCEPT, ObjectType.FACT)]
        if len(concept_objects) < 2:
            return output

        clusters = self._cluster(concept_objects)

        for i, cluster in enumerate(clusters):
            if len(cluster) < 2:
                continue

            labels = [o.label for o in cluster]
            centroid = self._centroid(cluster)
            abstract_label = self._generate_label(labels)

            existing_abstractions = graph.find_by_label(abstract_label, exact=True)
            if existing_abstractions:
                continue

            output.add_proposal(
                "create_abstraction",
                abstract_label,
                {
                    "label": abstract_label,
                    "vector": centroid,
                    "members": [o.object_id for o in cluster],
                    "member_labels": labels,
                    "cluster_id": i,
                },
                confidence=min(0.9, 0.5 + 0.1 * len(cluster)),
                source=self.name,
            )

        return output

    def _cluster(self, objects: list) -> list[list]:
        if not objects:
            return []
        clusters = []
        assigned = set()
        for i, o1 in enumerate(objects):
            if o1.object_id in assigned:
                continue
            cluster = [o1]
            assigned.add(o1.object_id)
            for j, o2 in enumerate(objects):
                if o2.object_id in assigned:
                    continue
                sim = o1.similarity(o2)
                if sim >= self.cluster_threshold:
                    cluster.append(o2)
                    assigned.add(o2.object_id)
            clusters.append(cluster)
        return clusters

    def _centroid(self, cluster: list) -> list[float]:
        vectors = [o.vector for o in cluster if o.vector]
        if not vectors:
            return [0.0] * self.n_dims
        avg = np.mean(vectors, axis=0)
        norm = np.linalg.norm(avg)
        if norm > 0:
            avg = avg / norm
        return avg.tolist()

    def _generate_label(self, labels: list[str]) -> str:
        known_categories = {
            ("cane", "gatto", "cavallo", "mucca", "pecora", "maiale", "gallina", "topo"): "mammifero",
            ("acqua", "fuoco", "terra", "aria"): "elemento",
            ("codice", "programma", "software", "app", "applicazione"): "software",
            ("rete", "network", "connessione", "collegamento"): "rete",
        }
        label_set = set(l.lower() for l in labels if l)
        for keywords, category in known_categories.items():
            if any(kw in label_set for kw in keywords):
                return category
        return f"astrazione_{'_'.join(labels[:3])}"
