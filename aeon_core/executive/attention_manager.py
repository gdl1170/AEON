from __future__ import annotations
import time
from dataclasses import dataclass, field
from typing import Optional
from ..models.cognitive_object import CognitiveObject
from ..models.workspace import Workspace


@dataclass
class WorkspaceContent:
    active_objects: dict[str, float] = field(default_factory=dict)
    active_goals: list[str] = field(default_factory=list)
    active_context: dict = field(default_factory=dict)
    available_resources: float = 1.0

    def to_dict(self) -> dict:
        return {
            "active_objects_count": len(self.active_objects),
            "active_goals": list(self.active_goals),
            "context_keys": list(self.active_context.keys()),
            "available_resources": self.available_resources,
        }


class AttentionManager:

    def __init__(self, workspace: Workspace):
        self.workspace = workspace
        self.content = WorkspaceContent()
        self.goal_weight: float = 1.5
        self.context_weight: float = 1.2
        self.decay_rate: float = 0.03

    def focus_on_goal(self, goal_id: str, related_objects: list[CognitiveObject]):
        if goal_id not in self.content.active_goals:
            self.content.active_goals.append(goal_id)
        for obj in related_objects:
            self.workspace.load(obj.object_id, self.goal_weight)

    def set_context(self, context: dict):
        self.content.active_context.update(context)

    def focus_on_objects(self, objects: list[CognitiveObject], score: float = 1.0):
        for obj in objects:
            self.workspace.load(obj.object_id, score)

    def focus_by_ids(self, object_ids: list[str], score: float = 1.0):
        for oid in object_ids:
            self.workspace.load(oid, score)

    def set_resources(self, available: float):
        self.content.available_resources = available

    def get_focus(self) -> list[str]:
        sorted_ids = sorted(
            self.workspace.activation_scores.items(),
            key=lambda x: x[1],
            reverse=True,
        )
        return [oid for oid, _ in sorted_ids[:10]]

    def get_active(self, objects: dict[str, CognitiveObject], min_score: float = 0.1) -> list[CognitiveObject]:
        return self.workspace.get_active(objects, min_score)

    def tick(self):
        self.workspace.tick_decay()

    def clear_focus(self):
        self.workspace.clear()
        self.content.active_goals.clear()

    def stats(self) -> dict:
        ws_stats = self.workspace.stats()
        return {
            "workspace": ws_stats,
            "active_goals": len(self.content.active_goals),
            "context_size": len(self.content.active_context),
            "top_focus": self.get_focus()[:5],
        }

    def to_dict(self) -> dict:
        return {
            "workspace": self.workspace.to_dict(),
            "content": self.content.to_dict(),
        }
