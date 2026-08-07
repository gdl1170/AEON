from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional

import numpy as np


class GoalStatus(str, Enum):
    ACTIVE = "active"
    COMPLETED = "completed"
    FAILED = "failed"
    SUSPENDED = "suspended"
    ABANDONED = "abandoned"


class GoalPriority(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    EXPLORATORY = "exploratory"


@dataclass
class Goal:
    id: str
    description: str
    priority: str
    status: str = GoalStatus.ACTIVE.value
    progress: float = 0.0
    confidence: float = 0.5
    source: str = "user"
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    deadline: Optional[float] = None
    dependencies: List[str] = field(default_factory=list)
    subgoals: List[str] = field(default_factory=list)
    parent_id: Optional[str] = None
    outcome: Optional[float] = None
    metadata: Dict = field(default_factory=dict)

    def to_dict(self) -> Dict:
        return {
            "id": self.id[:8], "description": self.description[:80],
            "priority": self.priority, "status": self.status,
            "progress": round(self.progress, 2), "confidence": round(self.confidence, 3),
            "source": self.source, "age": round(time.time() - self.created_at, 1),
            "subgoals": len(self.subgoals), "dependencies": self.dependencies[:5],
        }


class GoalGenerator:
    def __init__(self, embed_fn=None):
        self.embed_fn = embed_fn or (lambda x: np.zeros(384))
        self.goals: Dict[str, Goal] = {}
        self._active_limit: int = 20

    def add_goal(self, description: str, priority: str = GoalPriority.MEDIUM.value,
                 source: str = "user", dependencies: List[str] = None,
                 parent_id: str = None, deadline: float = None) -> str:
        existing = [g for g in self.goals.values()
                    if g.description.lower() == description.lower() and g.status == GoalStatus.ACTIVE.value]
        if existing:
            existing[0].confidence = min(1.0, existing[0].confidence + 0.05)
            existing[0].updated_at = time.time()
            return existing[0].id

        gid = str(uuid.uuid4())[:8]
        goal = Goal(
            id=gid, description=description, priority=priority,
            source=source, dependencies=dependencies or [],
            parent_id=parent_id, deadline=deadline,
        )
        self.goals[gid] = goal
        if parent_id and parent_id in self.goals:
            self.goals[parent_id].subgoals.append(gid)
        self._enforce_limit()
        return gid

    def _enforce_limit(self) -> None:
        active = [g for g in self.goals.values() if g.status == GoalStatus.ACTIVE.value]
        if len(active) > self._active_limit:
            sorted_active = sorted(active, key=lambda g: (
                ["critical", "high", "medium", "low", "exploratory"].index(g.priority),
                -g.confidence,
            ))
            to_suspend = sorted_active[self._active_limit:]
            for g in to_suspend:
                g.status = GoalStatus.SUSPENDED.value

    def update_progress(self, goal_id: str, progress: float,
                        status: Optional[str] = None) -> bool:
        goal = self.goals.get(goal_id)
        if not goal:
            return False
        goal.progress = max(0.0, min(1.0, progress))
        goal.updated_at = time.time()
        if status:
            goal.status = status
            if status in (GoalStatus.COMPLETED.value, GoalStatus.FAILED.value):
                goal.outcome = progress if status == GoalStatus.COMPLETED.value else 0.0
                for sg_id in goal.subgoals:
                    sg = self.goals.get(sg_id)
                    if sg and sg.status == GoalStatus.ACTIVE.value:
                        sg.status = GoalStatus.SUSPENDED.value
        return True

    def get_active_goals(self, priority: Optional[str] = None) -> List[Goal]:
        active = [g for g in self.goals.values()
                  if g.status == GoalStatus.ACTIVE.value]
        if priority:
            active = [g for g in active if g.priority == priority]
        priority_order = ["critical", "high", "medium", "low", "exploratory"]
        return sorted(active, key=lambda g: (
            priority_order.index(g.priority) if g.priority in priority_order else 99,
            -g.confidence,
        ))

    def generate_curiosity_goal(self, gap_description: str,
                                 confidence: float = 0.5) -> str:
        return self.add_goal(
            description=f"Explore: {gap_description[:60]}",
            priority=GoalPriority.EXPLORATORY.value,
            source="curiosity",
        )

    def generate_improvement_goal(self, weakness: str,
                                   confidence: float = 0.5) -> str:
        return self.add_goal(
            description=f"Improve: {weakness[:60]}",
            priority=GoalPriority.MEDIUM.value,
            source="self_improvement",
        )

    def get_statistics(self) -> Dict:
        statuses = {}
        for g in self.goals.values():
            statuses[g.status] = statuses.get(g.status, 0) + 1
        return {
            "total": len(self.goals),
            "statuses": statuses,
            "active": len(self.get_active_goals()),
            "avg_progress": round(float(np.mean([g.progress for g in self.goals.values() if g.status == GoalStatus.ACTIVE.value])), 3) if any(g.status == GoalStatus.ACTIVE.value for g in self.goals.values()) else 0,
            "priorities": {p: len([g for g in self.goals.values() if g.priority == p]) for p in set(g.priority for g in self.goals.values())},
            "recent": [g.to_dict() for g in sorted(self.goals.values(), key=lambda x: x.created_at, reverse=True)[:10]],
        }

    def get_state(self) -> Dict:
        return self.get_statistics()
