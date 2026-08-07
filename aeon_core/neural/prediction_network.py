from __future__ import annotations
import numpy as np
from .base_network import BaseNetwork, NetworkOutput
from ..models.cognitive_object import ObjectType, RelationType


class PredictionNetwork(BaseNetwork):

    def __init__(self, n_dims: int = 64):
        super().__init__("prediction_network", n_dims)
        self.prediction_cache: dict[str, float] = {}

    def forward(self, workspace, objects, graph, memory) -> NetworkOutput:
        output = NetworkOutput()
        active = workspace.get_active(objects, min_score=0.1)

        for obj in active:
            related = self._get_strongly_related(obj, graph)
            for rel_obj in related:
                predicted_properties = self._predict_properties(obj, rel_obj, graph)
                if predicted_properties:
                    output.add_proposal(
                        "predicted_property",
                        obj.object_id,
                        {
                            "source_object": rel_obj.object_id,
                            "predicted_properties": predicted_properties,
                            "relation_type": "is_a_inheritance",
                        },
                        confidence=predicted_properties.get("_confidence", 0.5),
                        source=self.name,
                    )

            if obj.object_type == ObjectType.CONCEPT and len(active) >= 2:
                completion = self._complete_concept_set(obj, active, graph)
                if completion:
                    output.add_proposal(
                        "concept_completion",
                        obj.object_id,
                        completion,
                        confidence=completion.get("_confidence", 0.4),
                        source=self.name,
                    )

        return output

    def _get_strongly_related(self, obj, graph) -> list:
        related = []
        for rel in obj.relations:
            if rel.weight > 0.5:
                target = graph.get_object(rel.target_id)
                if target:
                    related.append(target)
        return related

    def _predict_properties(self, obj, source, graph) -> dict:
        predictions = {}
        if source.object_type == ObjectType.CONCEPT and obj.object_type == ObjectType.CONCEPT:
            inheritance = []
            for rel in source.relations:
                if rel.relation_type == RelationType.HAS_PROPERTY:
                    inheritance.append({
                        "property": rel.target_id,
                        "confidence": rel.confidence * 0.9,
                    })
            if inheritance:
                predictions["inherited_properties"] = inheritance
                predictions["_confidence"] = max(i["confidence"] for i in inheritance)
        return predictions

    def _complete_concept_set(self, obj, active, graph) -> dict:
        labels = [o.label for o in active if o.label]
        if len(labels) >= 2:
            return {
                "suggested_label": f"{'_'.join(labels)}_composite",
                "source_concepts": [o.object_id for o in active],
                "_confidence": 0.4,
            }
        return {}

    def learn(self, error: float, context: dict):
        pass
