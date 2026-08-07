from __future__ import annotations
import math
from typing import Optional
from .drive_state import DriveState


class DriveSystem:

    def __init__(self):
        self.state = DriveState()
        self.goal_queue: list[dict] = []

    def evaluate_drive(self, knowledge_uncertainty: float, novelty_score: float,
                       goal_value: float, risk_level: float, stability: float) -> DriveState:
        self.state.uncertainty = knowledge_uncertainty
        self.state.novelty = novelty_score
        self.state.utility = goal_value
        self.state.risk = risk_level
        self.state.stability = stability
        self.state.goal_relevance = goal_value * (1.0 - risk_level)
        info_gain = knowledge_uncertainty * novelty_score
        self.state.curiosity = min(1.0, info_gain * goal_value)
        return self.state

    def rank_goals(self, goals: list[dict]) -> list[dict]:
        scored = []
        for g in goals:
            value = g.get("value", 0.5)
            uncertainty = g.get("uncertainty", 0.5)
            info_gain = g.get("info_gain", 0.5)
            priority = value * uncertainty * info_gain
            scored.append({**g, "priority": round(priority, 4)})
        scored.sort(key=lambda x: x["priority"], reverse=True)
        self.goal_queue = scored
        return scored

    def select_priority(self, goals: list[dict]) -> Optional[dict]:
        ranked = self.rank_goals(goals)
        return ranked[0] if ranked else None

    def balance_exploration_exploitation(self, performance: float, total_cycles: int) -> str:
        if total_cycles < 10:
            return "explore"
        if performance < 0.3:
            return "explore"
        if self.state.curiosity > 0.7:
            return "explore"
        if performance > 0.7:
            return "exploit"
        return "balanced"

    def stats(self) -> dict:
        return self.state.to_dict()
