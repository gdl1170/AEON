from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

import numpy as np

from models.state import CoherenceState


class CoherenceEngine:
    def __init__(self) -> None:
        self.coherence = CoherenceState()
        self.history: List[float] = []

    def compute_coherence(self, knowledge_consistency: float,
                           identity_stability: float,
                           contradictions_unresolved: int,
                           recent_decisions: List[Dict[str, Any]]) -> float:
        k = knowledge_consistency * 0.3
        i = identity_stability * 0.25
        contradiction_penalty = min(1.0, contradictions_unresolved * 0.15) * 0.25
        d = self._compute_decision_coherence(recent_decisions) * 0.2

        raw = k + i + d - contradiction_penalty
        score = float(np.clip(raw, 0.0, 1.0))

        self.coherence = CoherenceState(
            coherence=score,
            knowledge_consistency=knowledge_consistency,
            identity_stability_factor=identity_stability,
            contradictions_unresolved=contradictions_unresolved,
            decision_coherence=d,
            last_updated=time.time(),
        )
        self.history.append(score)
        if len(self.history) > 200:
            self.history = self.history[-100:]
        return score

    def _compute_decision_coherence(self, decisions: List[Dict[str, Any]]) -> float:
        if len(decisions) < 2:
            return 1.0
        recent = decisions[-20:] if len(decisions) >= 20 else decisions
        if len(recent) < 2:
            return 1.0
        scores = [d.get("score", 0.5) for d in recent]
        # Low variance means consistent decision-making
        variance = float(np.var(scores)) if len(scores) > 1 else 0.0
        return float(np.clip(1.0 - variance * 4, 0.0, 1.0))

    def get_coherence_impact(self, current_autonomy: float,
                              current_progression: float) -> Dict[str, float]:
        c = self.coherence.coherence
        autonomy_multiplier = 0.8 + c * 0.4
        progression_multiplier = 0.7 + c * 0.6
        return {
            "autonomy_multiplier": round(autonomy_multiplier, 4),
            "progression_multiplier": round(progression_multiplier, 4),
            "effective_autonomy": round(current_autonomy * autonomy_multiplier, 4),
            "effective_progression": round(current_progression * progression_multiplier, 4),
        }

    def get_state(self) -> Dict[str, Any]:
        return {
            "coherence": round(float(self.coherence.coherence), 4),
            "knowledge_consistency": round(float(self.coherence.knowledge_consistency), 4),
            "identity_stability_factor": round(float(self.coherence.identity_stability_factor), 4),
            "contradictions_unresolved": self.coherence.contradictions_unresolved,
            "decision_coherence": round(float(self.coherence.decision_coherence), 4),
            "history": [round(v, 4) for v in self.history[-30:]],
        }
