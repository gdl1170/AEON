from __future__ import annotations
import math


class InformationGainCuriosity:

    def __init__(self):
        self.history: list[dict] = []

    def compute(self, expected_info_gain: float, goal_relevance: float,
                uncertainty: float, novelty: float = 0.0) -> float:
        curiosity = expected_info_gain * goal_relevance * uncertainty
        if novelty > 0:
            curiosity *= (1.0 + novelty * 0.5)
        return min(1.0, max(0.0, curiosity))

    def evaluate_information(self, current_uncertainty: float,
                             expected_reduction: float, knowledge_gap: float) -> float:
        if current_uncertainty <= 0:
            return 0.0
        info_gain = expected_reduction * knowledge_gap
        return info_gain

    def select_query(self, candidates: list[dict]) -> dict:
        scored = []
        for c in candidates:
            ig = c.get("info_gain", 0.5)
            gr = c.get("goal_relevance", 0.5)
            unc = c.get("uncertainty", 0.5)
            nov = c.get("novelty", 0.0)
            curiosity = self.compute(ig, gr, unc, nov)
            scored.append({**c, "curiosity": round(curiosity, 4)})
        scored.sort(key=lambda x: x["curiosity"], reverse=True)
        self.history.append({
            "candidates": len(scored),
            "top_score": scored[0]["curiosity"] if scored else 0.0,
        })
        return scored[0] if scored else {}

    def stats(self) -> dict:
        return {
            "history_size": len(self.history),
            "avg_top_curiosity": sum(h["top_score"] for h in self.history[-50:]) / max(len(self.history[-50:]), 1) if self.history else 0.0,
        }
