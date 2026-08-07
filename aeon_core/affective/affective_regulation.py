from __future__ import annotations
from .affective_state import AffectiveState


class AffectiveRegulation:

    def __init__(self):
        self.state = AffectiveState()

    def evaluate(self, uncertainty: float, risk: float, cognitive_load: float):
        self.state.uncertainty_level = uncertainty
        self.state.cognitive_load = cognitive_load
        self.state.risk_state = risk

        if uncertainty > 0.6 and risk > 0.5:
            self.state.caution_mode = True
            self.state.exploration_mode = False
        elif uncertainty > 0.4 and risk < 0.3:
            self.state.caution_mode = False
            self.state.exploration_mode = True
        elif cognitive_load > 0.7:
            self.state.caution_mode = True
            self.state.exploration_mode = False
        else:
            self.state.caution_mode = False
            self.state.exploration_mode = False

    def decide_verification(self, confidence: float, risk: float) -> bool:
        if self.state.uncertainty_level > 0.6 and risk > 0.4:
            return True
        if confidence < 0.3 and risk > 0.3:
            return True
        return False

    def modulate_risk_taking(self, base_risk: float) -> float:
        if self.state.caution_mode:
            return base_risk * 0.5
        if self.state.exploration_mode:
            return min(1.0, base_risk * 1.3)
        return base_risk

    def select_mode(self, performance: float) -> str:
        if self.state.caution_mode:
            return "cautious"
        if self.state.exploration_mode:
            return "exploratory"
        if performance > 0.7:
            return "exploitative"
        return "balanced"

    def stats(self) -> dict:
        return self.state.to_dict()
