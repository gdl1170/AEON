from __future__ import annotations

import time
import uuid
from typing import Any, Dict, List, Optional

import numpy as np


class Goal:
    def __init__(self, goal_type: str, description: str, priority: float = 0.5,
                 source: str = "external", target_metric: Optional[str] = None,
                 target_value: float = 0.8, deadline: Optional[float] = None):
        self.id = str(uuid.uuid4())[:8]
        self.goal_type = goal_type
        self.description = description
        self.priority = priority
        self.source = source
        self.target_metric = target_metric
        self.target_value = target_value
        self.deadline = deadline
        self.progress = 0.0
        self.created_at = time.time()
        self.completed_at: Optional[float] = None
        self.active = True

    def update_progress(self, current_value: float) -> float:
        if self.target_metric and self.target_value > 0:
            self.progress = min(1.0, current_value / self.target_value)
        if self.progress >= 1.0 and self.active:
            self.active = False
            self.completed_at = time.time()
        return self.progress


class GoalManager:
    def __init__(self) -> None:
        self.goals: List[Goal] = []
        self.completed_goals: List[Goal] = []
        self.max_active_goals = 10

    def add_goal(self, goal_type: str, description: str, priority: float = 0.5,
                 source: str = "external", target_metric: Optional[str] = None,
                 target_value: float = 0.8) -> str:
        goal = Goal(goal_type, description, priority, source, target_metric, target_value)
        self.goals.append(goal)
        if len(self.goals) > self.max_active_goals:
            self.goals.sort(key=lambda g: g.priority, reverse=True)
            removed = self.goals[self.max_active_goals:]
            self.goals = self.goals[:self.max_active_goals]
            for r in removed:
                self.completed_goals.append(r)
        return goal.id

    def derive_goals_from_experience(self, error: float, doubt: float,
                                      avg_confidence: float, progression_composite: float,
                                      vocab_size: int) -> List[str]:
        derived = []
        if error > 0.4:
            gid = self.add_goal("improvement", f"Reduce error from {error:.2f} to below 0.3",
                                priority=error, source="derived",
                                target_metric="error", target_value=0.3)
            derived.append(gid)
        if doubt > 0.5:
            gid = self.add_goal("knowledge", f"Reduce doubt from {doubt:.2f} by acquiring knowledge",
                                priority=doubt, source="derived",
                                target_metric="doubt", target_value=0.3)
            derived.append(gid)
        if avg_confidence < 0.4:
            gid = self.add_goal("improvement", f"Raise confidence from {avg_confidence:.2f} to 0.6",
                                priority=0.6, source="derived",
                                target_metric="confidence", target_value=0.6)
            derived.append(gid)
        if progression_composite < 0.2:
            gid = self.add_goal("growth", "Accelerate overall progression",
                                priority=0.5, source="derived",
                                target_metric="progression", target_value=0.4)
            derived.append(gid)
        if vocab_size < 50:
            gid = self.add_goal("exploration", "Expand vocabulary and knowledge base",
                                priority=0.7, source="derived",
                                target_metric="vocab", target_value=100)
            derived.append(gid)
        return derived

    def generate_exploration_goals(self, curiosity_score: float,
                                     knowledge_gaps: List[str]) -> List[str]:
        generated = []
        if curiosity_score > 0.5 and knowledge_gaps:
            for gap in knowledge_gaps[:3]:
                gid = self.add_goal("exploration", f"Explore: {gap}",
                                    priority=curiosity_score * 0.8, source="curiosity",
                                    target_metric="knowledge", target_value=0.6)
                generated.append(gid)
        return generated

    def update_goals(self, metrics: Dict[str, float]) -> List[Goal]:
        completed = []
        for goal in self.goals[:]:
            if not goal.active:
                continue
            current = metrics.get(goal.target_metric or "", 0.0)
            goal.update_progress(current)
            if not goal.active:
                self.goals.remove(goal)
                self.completed_goals.append(goal)
                completed.append(goal)
        if len(self.completed_goals) > 100:
            self.completed_goals = self.completed_goals[-50:]
        return completed

    def get_highest_priority_goal(self) -> Optional[Goal]:
        active = [g for g in self.goals if g.active]
        if not active:
            return None
        return max(active, key=lambda g: g.priority)

    def get_state(self) -> Dict[str, Any]:
        return {
            "active_goals": [
                {"id": g.id, "type": g.goal_type, "description": g.description[:80],
                 "priority": round(g.priority, 3), "progress": round(g.progress, 3),
                 "source": g.source}
                for g in self.goals if g.active
            ],
            "completed_count": len(self.completed_goals),
            "total_goals_created": len(self.goals) + len(self.completed_goals),
            "highest_priority": (
                {"description": self.get_highest_priority_goal().description[:80],
                 "priority": self.get_highest_priority_goal().priority}
                if self.get_highest_priority_goal() else None
            ),
        }
