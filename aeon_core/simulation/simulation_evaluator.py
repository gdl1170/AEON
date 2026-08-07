from __future__ import annotations
from typing import Optional
from ..models.cognitive_object import CognitiveObject
from ..models.knowledge_graph import KnowledgeGraph
from ..models.cognitive_state import CognitiveState
from .scenario import Scenario
from .causal_model import CausalModel


class SimulationEvaluator:

    def __init__(self):
        self.evaluation_history: list[dict] = []

    def evaluate(
        self,
        scenario: Scenario,
        objects: dict[str, CognitiveObject],
        graph: KnowledgeGraph,
        state: CognitiveState,
        causal: Optional[CausalModel] = None,
    ) -> dict:
        coherence = self._measure_coherence(scenario, objects, graph)
        plausibility = self._measure_plausibility(scenario, objects, state)
        conflicts = self._find_conflicts(scenario, objects, graph)
        confidence = self._compute_confidence(coherence, plausibility, conflicts, state)

        evaluation = {
            "coherence": round(coherence, 3),
            "plausibility": round(plausibility, 3),
            "confidence": round(confidence, 3),
            "conflicts": conflicts,
            "conflict_count": len(conflicts),
        }
        scenario.evaluation = evaluation
        scenario.confidence = confidence

        self.evaluation_history.append({
            "scenario_id": scenario.scenario_id,
            "evaluation": evaluation,
            "timestamp": scenario.creation_time,
        })
        return evaluation

    def _measure_coherence(
        self,
        scenario: Scenario,
        objects: dict[str, CognitiveObject],
        graph: KnowledgeGraph,
    ) -> float:
        if not scenario.changed_variables:
            return 1.0

        score = 1.0
        total = len(scenario.changed_variables)

        for var in scenario.changed_variables:
            obj = objects.get(var.entity_id)
            if not obj:
                score -= 0.1
                continue
            if var.property_name == "confidence" and hasattr(obj, "confidence"):
                current = obj.confidence
                new_val = var.new_value
                if abs(new_val - current) > 0.5:
                    score -= 0.1

        predicted_ids = {r.entity_id for r in scenario.predicted_results}
        for pid in predicted_ids:
            if pid not in objects:
                score -= 0.1

        return max(0.0, score / max(total, 1))

    def _measure_plausibility(
        self,
        scenario: Scenario,
        objects: dict[str, CognitiveObject],
        state: CognitiveState,
    ) -> float:
        if not scenario.changed_variables:
            return 0.5

        score = 0.5

        known_entities = sum(1 for v in scenario.changed_variables if v.entity_id in objects)
        if known_entities > 0:
            score += 0.2 * min(1.0, known_entities / max(len(scenario.changed_variables), 1))

        if scenario.assumptions:
            score += 0.1 * min(1.0, len(scenario.assumptions) / 3)

        if scenario.predicted_results:
            score += 0.1 * min(1.0, len(scenario.predicted_results) / 5)

        return min(1.0, score)

    def _find_conflicts(
        self,
        scenario: Scenario,
        objects: dict[str, CognitiveObject],
        graph: KnowledgeGraph,
    ) -> list[str]:
        conflicts = []
        for var in scenario.changed_variables:
            obj = objects.get(var.entity_id)
            if not obj:
                conflicts.append(f"{var.entity_id} non trovato nel mondo reale")
                continue
            if var.property_name == "confidence" and hasattr(obj, "confidence"):
                if var.new_value is not None and var.new_value > 1.0:
                    conflicts.append(f"Confidenza {var.new_value} > 1.0 per {var.entity_id}")

        predicted_confidences = [r.confidence for r in scenario.predicted_results]
        low_conf = [c for c in predicted_confidences if c < 0.2]
        if low_conf:
            conflicts.append(f"{len(low_conf)} previsioni con confidenza molto bassa")

        return conflicts

    def _compute_confidence(
        self,
        coherence: float,
        plausibility: float,
        conflicts: list[str],
        state: CognitiveState,
    ) -> float:
        base = (coherence * 0.4 + plausibility * 0.3 + state.average_confidence * 0.3)
        penalty = len(conflicts) * 0.1
        return max(0.0, min(1.0, base - penalty))

    def compare_scenarios(self, scenarios: list[Scenario]) -> dict:
        if not scenarios:
            return {"best": None, "rankings": []}

        ranked = sorted(
            scenarios,
            key=lambda s: (
                s.evaluation.get("confidence", 0) if s.evaluation else 0
            ),
            reverse=True,
        )
        return {
            "best": ranked[0].scenario_id,
            "best_label": ranked[0].label,
            "rankings": [
                {
                    "scenario_id": s.scenario_id,
                    "label": s.label,
                    "confidence": s.evaluation.get("confidence", 0) if s.evaluation else 0,
                    "coherence": s.evaluation.get("coherence", 0) if s.evaluation else 0,
                    "plausibility": s.evaluation.get("plausibility", 0) if s.evaluation else 0,
                }
                for s in ranked
            ],
        }

    def stats(self) -> dict:
        if not self.evaluation_history:
            return {"total_evaluations": 0}
        confs = [e["evaluation"]["confidence"] for e in self.evaluation_history]
        return {
            "total_evaluations": len(self.evaluation_history),
            "avg_confidence": sum(confs) / len(confs),
            "last_evaluation": self.evaluation_history[-1],
        }
