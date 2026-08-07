from __future__ import annotations
import time
from typing import Optional
from ..models.cognitive_object import CognitiveObject
from ..models.knowledge_graph import KnowledgeGraph
from .understanding_state import UnderstandingState, ObjectUnderstanding, UnderstandingLevel


class UnderstandingEvaluator:

    W_EXPLANATION = 0.35
    W_RELATIONAL = 0.25
    W_PREDICTION = 0.25
    W_TRANSFER = 0.15

    def __init__(self, state: Optional[UnderstandingState] = None):
        self.state = state or UnderstandingState()

    def evaluate_understanding(
        self,
        obj: CognitiveObject,
        graph: KnowledgeGraph,
        all_objects: dict[str, CognitiveObject],
    ) -> ObjectUnderstanding:
        relational_richness = self._measure_relational(obj, graph)
        explanation = self._measure_explanation(obj, graph)
        prediction = self._measure_prediction(obj, graph)
        transfer = self._measure_transfer(obj, all_objects)

        u_score = (
            self.W_EXPLANATION * explanation +
            self.W_RELATIONAL * relational_richness +
            self.W_PREDICTION * prediction +
            self.W_TRANSFER * transfer
        )

        level = self._score_to_level(u_score)

        ou = ObjectUnderstanding(
            object_id=obj.object_id,
            understanding_level=level,
            explanation_level=explanation,
            prediction_level=prediction,
            causal_level=self._measure_causal(obj, graph),
            transfer_level=transfer,
            relational_richness=relational_richness,
            confidence=obj.confidence,
            updated=time.time(),
        )
        self.state.set(ou)
        return ou

    def evaluate_all(
        self,
        objects: dict[str, CognitiveObject],
        graph: KnowledgeGraph,
    ) -> list[ObjectUnderstanding]:
        results = []
        for obj in objects.values():
            ou = self.evaluate_understanding(obj, graph, objects)
            results.append(ou)
        return results

    def _measure_explanation(self, obj: CognitiveObject, graph: KnowledgeGraph) -> float:
        score = 0.0
        reasons = 0

        if obj.knowledge_level in ("validated", "consolidated"):
            score += 0.3
            reasons += 1

        if obj.relations:
            causal_rels = [
                r for r in obj.relations
                if hasattr(r, 'relation_type') and str(r.relation_type) in ("causes", "enables", "derived_from")
            ]
            score += min(0.4, len(causal_rels) * 0.1)
            reasons += 1

        if obj.importance > 0.6:
            score += 0.2
            reasons += 1

        if obj.access_count > 5:
            score += 0.1
            reasons += 1

        return score / max(reasons, 1)

    def _measure_relational(self, obj: CognitiveObject, graph: KnowledgeGraph) -> float:
        if not obj.relations:
            return 0.0
        n = len(obj.relations)
        if n >= 10:
            return 1.0
        if n >= 5:
            return 0.7
        if n >= 3:
            return 0.5
        return n / 10.0

    def _measure_prediction(self, obj: CognitiveObject, graph: KnowledgeGraph) -> float:
        score = 0.0
        reasons = 0

        if obj.knowledge_level in ("validated", "consolidated"):
            score += 0.3
            reasons += 1

        if obj.object_type in ("rule", "hypothesis"):
            score += 0.3
            reasons += 1

        if obj.confidence > 0.7:
            score += 0.2
            reasons += 1

        outgoing = [r for r in obj.relations]
        if len(outgoing) >= 3:
            score += 0.2
            reasons += 1

        if obj.access_count > 3:
            score += 0.1
            reasons += 1

        return score / max(reasons, 1)

    def _measure_transfer(
        self,
        obj: CognitiveObject,
        all_objects: dict[str, CognitiveObject],
    ) -> float:
        same_domain = 0
        other_domain = 0
        for other in all_objects.values():
            if other.object_id == obj.object_id:
                continue
            if other.domain == obj.domain:
                same_domain += 1
            else:
                related = [r for r in obj.relations if r.target_id == other.object_id]
                if related:
                    other_domain += 1
        if other_domain == 0:
            return 0.2 if same_domain > 0 else 0.0
        return min(1.0, other_domain / max(other_domain + same_domain, 1) * 1.5)

    def _measure_causal(self, obj: CognitiveObject, graph: KnowledgeGraph) -> float:
        if not obj.relations:
            return 0.0
        causal_rels = [
            r for r in obj.relations
            if hasattr(r, 'relation_type') and str(r.relation_type) in ("causes", "enables", "derived_from")
        ]
        if not causal_rels:
            return 0.0
        return min(1.0, len(causal_rels) * 0.2)

    def _score_to_level(self, score: float) -> UnderstandingLevel:
        if score >= 0.9:
            return UnderstandingLevel.TRANSFERABLE
        if score >= 0.75:
            return UnderstandingLevel.PREDICTIVE
        if score >= 0.6:
            return UnderstandingLevel.EXPLAINED
        if score >= 0.4:
            return UnderstandingLevel.STRUCTURED
        if score >= 0.2:
            return UnderstandingLevel.DESCRIBED
        if score > 0.0:
            return UnderstandingLevel.RECOGNIZED
        return UnderstandingLevel.UNKNOWN

    def find_understanding_gaps(
        self,
        objects: dict[str, CognitiveObject],
    ) -> list[dict]:
        gaps = []
        for obj in objects.values():
            ou = self.state.get(obj.object_id)
            if ou is None:
                gaps.append({
                    "object_id": obj.object_id,
                    "label": obj.label,
                    "level": 0,
                    "gap": "non valutato",
                })
                continue
            if ou.understanding_level.value < 2:
                gaps.append({
                    "object_id": obj.object_id,
                    "label": obj.label,
                    "level": ou.understanding_level.value,
                    "gap": "manca descrizione",
                })
            if ou.explanation_level < 0.3 and ou.understanding_level.value >= 2:
                gaps.append({
                    "object_id": obj.object_id,
                    "label": obj.label,
                    "level": ou.understanding_level.value,
                    "gap": "mancano relazioni causali",
                })
            if ou.transfer_level < 0.2 and ou.understanding_level.value >= 4:
                gaps.append({
                    "object_id": obj.object_id,
                    "label": obj.label,
                    "level": ou.understanding_level.value,
                    "gap": "bassa trasferibilità",
                })
        return gaps

    def get_understanding_summary(self, object_id: str) -> dict:
        ou = self.state.get(object_id)
        if ou is None:
            return {"object_id": object_id, "level": 0, "label": "UNKNOWN"}
        return {
            "object_id": ou.object_id,
            "level": ou.understanding_level.value,
            "label": ou.understanding_level.name,
            "explanation": round(ou.explanation_level, 3),
            "prediction": round(ou.prediction_level, 3),
            "causal": round(ou.causal_level, 3),
            "transfer": round(ou.transfer_level, 3),
            "relational": round(ou.relational_richness, 3),
        }
