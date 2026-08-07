from __future__ import annotations
from dataclasses import dataclass, field
from ..models.cognitive_state import CognitiveState
from ..models.identity import Identity


@dataclass
class IdentityUpdate:
    stability: float
    autonomy_trend: float
    knowledge_trend: float
    curiosity_trend: float
    dominant_trait: str
    state_snapshot: dict


class IdentityCycle:

    def __init__(self):
        self.history_window: int = 20

    def run(self, state: CognitiveState, identity: Identity) -> IdentityUpdate:
        state_snapshot = state.to_dict()
        identity.update(state_snapshot)

        stability = identity.stability()

        history = identity.history
        if len(history) >= 3:
            recent = history[-3:]
            autonomy_trend = self._trend(recent, "autonomy_level")
            knowledge_trend = self._trend(recent, "knowledge_growth")
            curiosity_trend = self._trend(recent, "curiosity_score")
        else:
            autonomy_trend = 0.0
            knowledge_trend = 0.0
            curiosity_trend = 0.0

        traits = {"autonomy": autonomy_trend, "knowledge": knowledge_trend, "curiosity": curiosity_trend}
        dominant = max(traits, key=traits.get)

        state.update(
            identity_stability=stability,
            autonomy_level=max(0.0, min(1.0, state.autonomy_level + autonomy_trend * 0.05)),
            curiosity_score=max(0.0, min(1.0, state.curiosity_score + curiosity_trend * 0.05)),
            knowledge_growth=max(0.0, state.knowledge_growth + knowledge_trend * 0.02),
        )

        return IdentityUpdate(
            stability=stability,
            autonomy_trend=autonomy_trend,
            knowledge_trend=knowledge_trend,
            curiosity_trend=curiosity_trend,
            dominant_trait=dominant,
            state_snapshot=state_snapshot,
        )

    def _trend(self, history: list[dict], key: str) -> float:
        values = [h.get("state", {}).get(key, 0.5) for h in history if "state" in h]
        if len(values) >= 2:
            return values[-1] - values[0]
        return 0.0
