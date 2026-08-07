from __future__ import annotations
import time
from typing import Optional
from ..models.cognitive_object import CognitiveObject
from ..models.knowledge_graph import KnowledgeGraph
from ..simulation.causal_model import CausalModel, CausalRelation
from .counterfactual_scenario import CounterfactualScenario


class CounterfactualEngine:

    def __init__(self, causal: Optional[CausalModel] = None):
        self.causal = causal or CausalModel()
        self.scenarios: dict[str, CounterfactualScenario] = {}

    def generate_counterfactual(
        self,
        base_world: dict[str, CognitiveObject],
        graph: KnowledgeGraph,
        changed_variable: str = "",
        removed_event: str = "",
    ) -> CounterfactualScenario:
        alternative_chain = []

        if removed_event:
            affected = self._find_affected_by_removal(removed_event, graph)
            alternative_chain = self._build_alternative_chain(
                removed_event, affected, graph
            )
            predicted_outcome = self._predict_outcome(removed_event, alternative_chain)

        elif changed_variable:
            affected = self._find_affected_by_change(changed_variable, graph)
            alternative_chain = self._build_alternative_chain(
                changed_variable, affected, graph
            )
            predicted_outcome = self._predict_outcome(changed_variable, alternative_chain)

        scenario = CounterfactualScenario(
            base_world={oid: obj.to_dict() for oid, obj in base_world.items()},
            changed_variable=changed_variable,
            removed_event=removed_event,
            alternative_causal_chain=alternative_chain,
            predicted_outcome=predicted_outcome,
            confidence=self._compute_confidence(alternative_chain, graph),
        )
        self.scenarios[scenario.scenario_id] = scenario
        return scenario

    def remove_cause(
        self,
        base_world: dict[str, CognitiveObject],
        graph: KnowledgeGraph,
        event_id: str,
    ) -> CounterfactualScenario:
        return self.generate_counterfactual(
            base_world, graph, removed_event=event_id
        )

    def alter_variable(
        self,
        base_world: dict[str, CognitiveObject],
        graph: KnowledgeGraph,
        variable_id: str,
    ) -> CounterfactualScenario:
        return self.generate_counterfactual(
            base_world, graph, changed_variable=variable_id
        )

    def compare_worlds(
        self,
        scenario: CounterfactualScenario,
        actual_outcome: str = "",
    ) -> dict:
        return {
            "scenario_id": scenario.scenario_id,
            "changed_variable": scenario.changed_variable,
            "removed_event": scenario.removed_event,
            "predicted": scenario.predicted_outcome[:100] if scenario.predicted_outcome else "",
            "actual": actual_outcome[:100] if actual_outcome else "",
            "chain_length": len(scenario.alternative_causal_chain),
            "confidence": scenario.confidence,
        }

    def evaluate_difference(self, scenario: CounterfactualScenario) -> dict:
        return {
            "scenario_id": scenario.scenario_id,
            "changed_variable": scenario.changed_variable,
            "alternative_chain": scenario.alternative_causal_chain,
            "outcome": scenario.predicted_outcome[:100] if scenario.predicted_outcome else "",
            "confidence": scenario.confidence,
            "chain_complexity": len(scenario.alternative_causal_chain),
        }

    def _find_affected_by_removal(
        self,
        event_id: str,
        graph: KnowledgeGraph,
    ) -> list[str]:
        affected = []
        effects = self.causal.find_effects(event_id)
        for rel in effects:
            affected.append(rel.effect_id)
            downstream = self.causal.find_effects(rel.effect_id)
            for d in downstream:
                affected.append(d.effect_id)
        return affected

    def _find_affected_by_change(
        self,
        variable_id: str,
        graph: KnowledgeGraph,
    ) -> list[str]:
        return self._find_affected_by_removal(variable_id, graph)

    def _build_alternative_chain(
        self,
        source_id: str,
        affected_ids: list[str],
        graph: KnowledgeGraph,
    ) -> list[dict]:
        chain = []
        for affected_id in affected_ids:
            chain.append({
                "step": len(chain) + 1,
                "source": source_id,
                "affected": affected_id,
                "type": "removed" if affected_id in affected_ids else "altered",
                "confidence": 0.5,
            })
            if len(chain) >= 10:
                break
        return chain

    def _predict_outcome(
        self,
        source_id: str,
        chain: list[dict],
    ) -> str:
        if not chain:
            return f"L'evento {source_id} non ha effetti noti."
        affected_names = [c.get("affected", "?") for c in chain[:5]]
        return f"Senza {source_id}: {', '.join(affected_names)} non vengono influenzati come previsto."

    def _compute_confidence(
        self,
        chain: list[dict],
        graph: KnowledgeGraph,
    ) -> float:
        if not chain:
            return 0.5
        return max(0.1, min(0.9, sum(
            c.get("confidence", 0.5) for c in chain
        ) / max(len(chain), 1)))

    def stats(self) -> dict:
        return {
            "total_scenarios": len(self.scenarios),
            "avg_confidence": (
                sum(s.confidence for s in self.scenarios.values()) / max(len(self.scenarios), 1)
            ),
        }

    def to_dict(self) -> dict:
        return {sid: s.to_dict() for sid, s in self.scenarios.items()}
