from __future__ import annotations
from typing import Optional
from .motivation_state import MotivationState


class MotivationEngine:

    def __init__(self):
        self.goals: list[dict] = []
        self.history: list[dict] = []

    def evaluate_goal(self, goal: str, importance: float = 0.5, expected_value: float = 0.5,
                      info_gain: float = 0.0, risk: float = 0.0,
                      identity_consistency: float = 1.0, resource_cost: float = 0.0) -> MotivationState:
        state = MotivationState(
            goal_importance=importance,
            expected_value=expected_value,
            information_gain=info_gain,
            risk=risk,
            identity_consistency=identity_consistency,
            resource_cost=resource_cost,
        )
        return state

    def rank_goals(self) -> list[dict]:
        scored = []
        for g in self.goals:
            ms = self.evaluate_goal(
                goal=g.get("goal", ""),
                importance=g.get("importance", 0.5),
                expected_value=g.get("expected_value", 0.5),
                info_gain=g.get("info_gain", 0.0),
                risk=g.get("risk", 0.0),
                identity_consistency=g.get("identity_consistency", 1.0),
                resource_cost=g.get("resource_cost", 0.0),
            )
            scored.append({**g, "motivation_score": ms.motivation_score()})
        scored.sort(key=lambda x: x["motivation_score"], reverse=True)
        return scored

    def select_best_goal(self) -> Optional[dict]:
        ranked = self.rank_goals()
        return ranked[0] if ranked else None

    def add_goal(self, goal: str, importance: float = 0.5, expected_value: float = 0.5,
                 info_gain: float = 0.0, risk: float = 0.0,
                 identity_consistency: float = 1.0, resource_cost: float = 0.0):
        self.goals.append({
            "goal": goal,
            "importance": importance,
            "expected_value": expected_value,
            "info_gain": info_gain,
            "risk": risk,
            "identity_consistency": identity_consistency,
            "resource_cost": resource_cost,
        })

    def remove_goal(self, goal: str):
        self.goals = [g for g in self.goals if g["goal"] != goal]

    def is_worth_doing(self, motivation_score: float, threshold: float = 0.4) -> bool:
        return motivation_score >= threshold

    def stats(self) -> dict:
        return {
            "total_goals": len(self.goals),
            "top_goal": self.select_best_goal().get("goal", "") if self.select_best_goal() else "",
            "top_score": self.select_best_goal().get("motivation_score", 0.0) if self.select_best_goal() else 0.0,
        }
