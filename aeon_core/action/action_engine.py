from __future__ import annotations
import time
from typing import Optional
from ..models.cognitive_object import CognitiveObject
from ..models.knowledge_graph import KnowledgeGraph
from ..models.cognitive_state import CognitiveState
from ..simulation.causal_model import CausalModel
from .action_object import Action, Observation, ActionStatus
from .calibration_engine import CalibrationEngine


class ActionEngine:

    def __init__(
        self,
        causal: Optional[CausalModel] = None,
        calibration: Optional[CalibrationEngine] = None,
    ):
        self.causal = causal or CausalModel()
        self.calibration = calibration or CalibrationEngine()
        self.actions: dict[str, Action] = {}
        self.observations: list[Observation] = []

    def plan_action(
        self,
        goal: str,
        expected_result: str = "",
        risk: float = 0.5,
        simulation_ref: str = "",
    ) -> Action:
        action = Action(
            goal=goal,
            expected_result=expected_result,
            risk=risk,
            simulation_reference=simulation_ref,
        )
        self.actions[action.action_id] = action
        return action

    def precheck(
        self,
        action: Action,
        objects: dict[str, CognitiveObject],
        state: CognitiveState,
    ) -> dict:
        action.status = ActionStatus.PRECHECKED
        action.updated = time.time()

        uncertainty = 1.0 - state.average_confidence
        benefit = 0.5 + state.curiosity_score * 0.3
        ethical = True

        decision = {
            "action_id": action.action_id,
            "goal": action.goal,
            "simulated": bool(action.simulation_reference),
            "risk": action.risk,
            "uncertainty": round(uncertainty, 3),
            "estimated_benefit": round(benefit, 3),
            "ethical": ethical,
            "can_execute": ethical and risk < 0.8 and benefit > risk * 0.5,
            "reason": "",
        }

        if not ethical:
            decision["reason"] = "Bloccato dal controllo etico"
            action.status = ActionStatus.BLOCKED
        elif risk >= 0.8:
            decision["reason"] = "Rischio troppo alto"
            action.status = ActionStatus.BLOCKED
        elif benefit <= risk * 0.5:
            decision["reason"] = "Beneficio insufficiente rispetto al rischio"
            action.status = ActionStatus.BLOCKED
        else:
            decision["reason"] = "Precheck superato"

        action.ethical_check = ethical
        return decision

    def execute(self, action: Action) -> Action:
        action.status = ActionStatus.EXECUTING
        action.updated = time.time()
        return action

    def complete(self, action: Action, result: str = "") -> Action:
        action.status = ActionStatus.COMPLETED
        action.updated = time.time()
        return action

    def fail(self, action: Action, reason: str = "") -> Action:
        action.status = ActionStatus.FAILED
        action.updated = time.time()
        return action

    def observe(
        self,
        action: Action,
        observed_result: str,
        difference: str = "",
    ) -> Observation:
        prediction_error = 0.0
        if action.expected_result and observed_result:
            expected_len = len(action.expected_result)
            observed_len = len(observed_result)
            if expected_len > 0:
                prediction_error = abs(expected_len - observed_len) / max(expected_len, observed_len)

        obs = Observation(
            action_id=action.action_id,
            expected_result=action.expected_result,
            observed_result=observed_result,
            difference=difference or (
                f"Expected: {action.expected_result[:50]}, Got: {observed_result[:50]}"
            ),
            prediction_error=min(1.0, prediction_error),
        )
        self.observations.append(obs)

        self.calibration.record_prediction(
            confidence=1.0 - action.risk,
            accuracy=1.0 - prediction_error,
        )

        return obs

    def get_action(self, action_id: str) -> Optional[Action]:
        return self.actions.get(action_id)

    def recent_observations(self, n: int = 10) -> list[Observation]:
        return self.observations[-n:]

    def stats(self) -> dict:
        if not self.actions:
            return {"total_actions": 0}
        completed = sum(1 for a in self.actions.values() if a.status == ActionStatus.COMPLETED)
        failed = sum(1 for a in self.actions.values() if a.status == ActionStatus.FAILED)
        blocked = sum(1 for a in self.actions.values() if a.status == ActionStatus.BLOCKED)
        avg_error = (
            sum(o.prediction_error for o in self.observations) / max(len(self.observations), 1)
        )
        return {
            "total_actions": len(self.actions),
            "completed": completed,
            "failed": failed,
            "blocked": blocked,
            "avg_prediction_error": round(avg_error, 3),
            "observations": len(self.observations),
            "calibration": self.calibration.stats(),
        }
