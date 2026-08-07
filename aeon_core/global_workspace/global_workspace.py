from __future__ import annotations
import time
from typing import Optional
from .workspace_state import GlobalWorkspaceState


class GlobalWorkspace:

    def __init__(self):
        self.state = GlobalWorkspaceState()
        self.representations: dict[str, float] = {}
        self.history: list[dict] = []

    def select_focus(self, candidate: str, salience: float):
        self.state.current_focus = candidate
        self.state.attention_state = "focused"
        if candidate not in self.state.active_concepts:
            self.state.active_concepts.append(candidate)

    def compete(self, representations: dict[str, float]) -> str:
        if not representations:
            return ""
        winner = max(representations, key=representations.get)
        self.representations = dict(sorted(representations.items(), key=lambda x: x[1], reverse=True))
        self.select_focus(winner, representations[winner])
        return winner

    def broadcast(self, content: str) -> dict:
        entry = {
            "timestamp": time.time(),
            "content": content,
            "focus": self.state.current_focus,
            "active": list(self.state.active_concepts),
        }
        self.history.append(entry)
        if len(self.history) > 100:
            self.history.pop(0)
        return entry

    def set_goal(self, goal: str):
        self.state.current_goal = goal

    def set_problem(self, problem: str):
        self.state.active_problem = problem

    def register_conflict(self, conflict: dict):
        self.state.conflicts.append(conflict)
        if len(self.state.conflicts) > 50:
            self.state.conflicts.pop(0)

    def resolve_conflicts(self) -> int:
        count = len(self.state.conflicts)
        self.state.conflicts.clear()
        return count

    def conscious_state(self) -> dict:
        return {
            "focus": self.state.current_focus,
            "goal": self.state.current_goal,
            "problem": self.state.active_problem,
            "uncertainty": self.state.uncertainty,
            "attention": self.state.attention_state,
        }

    def stats(self) -> dict:
        return {
            "active_concepts": len(self.state.active_concepts),
            "conflicts": len(self.state.conflicts),
            "history_size": len(self.history),
            "current_focus": self.state.current_focus,
            "attention": self.state.attention_state,
        }
