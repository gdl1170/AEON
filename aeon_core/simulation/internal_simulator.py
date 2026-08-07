from __future__ import annotations
import uuid
import time
from typing import Optional

from ..models.cognitive_object import CognitiveObject
from ..models.knowledge_graph import KnowledgeGraph
from ..models.cognitive_state import CognitiveState

from .world_model import WorldModel
from .scenario import Scenario, ChangedVariable, PredictedResult
from .causal_model import CausalModel
from .prediction import SimulationResult, PredictionProposal, PredictionHistory
from .simulation_evaluator import SimulationEvaluator


class InternalSimulator:

    def __init__(
        self,
        world_model: Optional[WorldModel] = None,
        causal: Optional[CausalModel] = None,
    ):
        self.world = world_model or WorldModel(causal)
        self.evaluator = SimulationEvaluator()
        self.history = PredictionHistory()
        self.scenarios: dict[str, Scenario] = {}

    def simulate(
        self,
        hypothesis: str,
        objects: dict[str, CognitiveObject],
        graph: KnowledgeGraph,
        state: CognitiveState,
        changed_variables: Optional[list[ChangedVariable]] = None,
        actions: Optional[list[str]] = None,
        assumptions: Optional[list[str]] = None,
    ) -> SimulationResult:
        scenario = Scenario(
            label=hypothesis,
            initial_state={oid: obj.to_dict() for oid, obj in objects.items()},
            changed_variables=changed_variables or [],
            actions=actions or [],
            assumptions=assumptions or [],
            creation_time=time.time(),
        )

        propagated = []
        for var in scenario.changed_variables:
            chain = self.world.causal.propagate_change(
                var.entity_id, var.new_value or 0.5
            )
            propagated.extend(chain)

        for pc in propagated[:10]:
            scenario.predicted_results.append(PredictedResult(
                entity_id=pc["effect"],
                description=f"Change propagated from {pc['cause']} to {pc['effect']}",
                probability=abs(pc["delta"]),
                causal_chain=pc["chain"],
                confidence=pc["confidence"],
            ))

        evaluation = self.evaluator.evaluate(scenario, objects, graph, state, self.world.causal)

        proposal = PredictionProposal(
            scenario_id=scenario.scenario_id,
            predictions=[r.to_dict() for r in scenario.predicted_results],
            probability=evaluation["confidence"],
            confidence=evaluation["confidence"],
            source="internal_simulator",
        )
        self.history.add_proposal(proposal)

        result = SimulationResult(
            scenario=scenario,
            predicted_changes=propagated,
            overall_confidence=evaluation["confidence"],
            coherence_score=evaluation["coherence"],
            plausibility_score=evaluation["plausibility"],
            conflicts=evaluation["conflicts"],
            proposal=proposal,
        )
        self.history.add_result(result)
        self.scenarios[scenario.scenario_id] = scenario
        return result

    def create_scenario(
        self,
        label: str = "",
        changed_variables: Optional[list[ChangedVariable]] = None,
        actions: Optional[list[str]] = None,
        assumptions: Optional[list[str]] = None,
    ) -> Scenario:
        scenario = Scenario(
            label=label,
            changed_variables=changed_variables or [],
            actions=actions or [],
            assumptions=assumptions or [],
            creation_time=time.time(),
        )
        self.scenarios[scenario.scenario_id] = scenario
        return scenario

    def run_scenario(
        self,
        scenario: Scenario,
        objects: dict[str, CognitiveObject],
        graph: KnowledgeGraph,
        state: CognitiveState,
    ) -> SimulationResult:
        propagated = []
        for var in scenario.changed_variables:
            chain = self.world.causal.propagate_change(
                var.entity_id, var.new_value or 0.5
            )
            propagated.extend(chain)

        for pc in propagated[:10]:
            scenario.predicted_results.append(PredictedResult(
                entity_id=pc["effect"],
                description=f"Change propagated from {pc['cause']} to {pc['effect']}",
                probability=abs(pc["delta"]),
                causal_chain=pc["chain"],
                confidence=pc["confidence"],
            ))

        evaluation = self.evaluator.evaluate(scenario, objects, graph, state, self.world.causal)

        proposal = PredictionProposal(
            scenario_id=scenario.scenario_id,
            predictions=[r.to_dict() for r in scenario.predicted_results],
            probability=evaluation["confidence"],
            confidence=evaluation["confidence"],
            source="scenario_runner",
        )
        self.history.add_proposal(proposal)

        result = SimulationResult(
            scenario=scenario,
            predicted_changes=propagated,
            overall_confidence=evaluation["confidence"],
            coherence_score=evaluation["coherence"],
            plausibility_score=evaluation["plausibility"],
            conflicts=evaluation["conflicts"],
            proposal=proposal,
        )
        self.history.add_result(result)
        return result

    def compare_scenarios(self, scenario_ids: list[str]) -> dict:
        scenarios = [self.scenarios[sid] for sid in scenario_ids if sid in self.scenarios]
        return self.evaluator.compare_scenarios(scenarios)

    def get_scenario(self, scenario_id: str) -> Optional[Scenario]:
        return self.scenarios.get(scenario_id)

    def learn_from_prediction_error(
        self,
        predicted: SimulationResult,
        actual_outcome: list[dict],
    ) -> dict:
        error = 0.0
        total = max(len(predicted.predicted_changes), len(actual_outcome))
        if total == 0:
            return {"error": 0.0, "correction": None}

        for pc, ac in zip(predicted.predicted_changes[:total], actual_outcome[:total]):
            pred_val = abs(pc.get("delta", 0) if isinstance(pc, dict) else 0)
            actual_val = abs(ac.get("delta", 0) if isinstance(ac, dict) else 0)
            error += abs(pred_val - actual_val)

        avg_error = error / total
        return {
            "error": avg_error,
            "source": "prediction_learning",
            "scenario_id": predicted.scenario.scenario_id if predicted.scenario else "",
            "correction": {
                "confidence_adjustment": max(0.0, 1.0 - avg_error * 2),
            },
        }

    def validate_prediction(
        self,
        proposal: PredictionProposal,
        actual_outcome: list[dict],
    ) -> PredictionProposal:
        error = 0.0
        total = max(len(proposal.predictions), len(actual_outcome))
        if total > 0:
            for pp, ac in zip(proposal.predictions[:total], actual_outcome[:total]):
                pred_prob = pp.get("probability", 0.5) if isinstance(pp, dict) else 0.5
                actual_prob = ac.get("probability", 0.5) if isinstance(ac, dict) else 0.5
                error += abs(pred_prob - actual_prob)
            avg_error = error / total
            proposal.confidence = max(0.0, 1.0 - avg_error * 2)
        proposal.validated = True
        return proposal

    def stats(self) -> dict:
        return {
            "scenarios": len(self.scenarios),
            "history": self.history.stats(),
            "world_model": self.world.stats(),
            "evaluator": self.evaluator.stats(),
        }
