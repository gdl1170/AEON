from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

import numpy as np

from models.state import CognitiveMaturity


class MaturityEngine:
    def __init__(self) -> None:
        self.maturity = CognitiveMaturity()
        self.history: List[float] = []

    def compute_maturity(self, knowledge_count: int,
                          experience_count: int,
                          autonomy_level: float,
                          stability: float,
                          reflection_cycles: int,
                          progression_composite: float) -> float:
        k = min(1.0, knowledge_count / 100.0) * 0.2
        e = min(1.0, experience_count / 50.0) * 0.15
        a = autonomy_level * 0.2
        s = stability * 0.15
        r = min(1.0, reflection_cycles / 20.0) * 0.15
        p = progression_composite * 0.15

        raw = k + e + a + s + r + p
        score = float(np.clip(raw, 0.0, 1.0))

        self.maturity = CognitiveMaturity(
            maturity_score=score,
            knowledge_factor=k,
            experience_factor=e,
            autonomy_factor=a,
            stability_factor=s,
            reflection_factor=r,
            progression_factor=p,
            last_updated=time.time(),
        )
        self.history.append(score)
        if len(self.history) > 200:
            self.history = self.history[-100:]
        return score

    def get_phase_requirement(self, target_phase: str) -> float:
        phase_map = {
            "formation": 0.0,
            "assisted": 0.2,
            "evolutionary": 0.5,
            "reflective": 0.75,
        }
        return phase_map.get(target_phase, 1.0)

    def can_transition_to(self, target_phase: str) -> bool:
        required = self.get_phase_requirement(target_phase)
        return self.maturity.maturity_score >= required

    def get_growth_rate(self) -> float:
        if len(self.history) < 2:
            return 0.0
        recent = self.history[-10:] if len(self.history) >= 10 else self.history
        if len(recent) < 2:
            return 0.0
        return (recent[-1] - recent[0]) / len(recent)

    def get_state(self) -> Dict[str, Any]:
        return {
            "maturity_score": round(float(self.maturity.maturity_score), 4),
            "factors": {
                "knowledge": round(float(self.maturity.knowledge_factor), 4),
                "experience": round(float(self.maturity.experience_factor), 4),
                "autonomy": round(float(self.maturity.autonomy_factor), 4),
                "stability": round(float(self.maturity.stability_factor), 4),
                "reflection": round(float(self.maturity.reflection_factor), 4),
                "progression": round(float(self.maturity.progression_factor), 4),
            },
            "growth_rate": round(float(self.get_growth_rate()), 6),
            "can_transition": {
                "assisted": self.can_transition_to("assisted"),
                "evolutionary": self.can_transition_to("evolutionary"),
                "reflective": self.can_transition_to("reflective"),
            },
            "history": [round(v, 4) for v in self.history[-20:]],
        }
