from __future__ import annotations
import uuid
import time
from enum import Enum
from dataclasses import dataclass, field
from typing import Optional


class TaskStatus(Enum):
    PENDING = "pending"
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    INTERRUPTED = "interrupted"
    CANCELLED = "cancelled"


@dataclass
class CognitiveTask:
    task_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    name: str = ""
    description: str = ""
    priority: int = 5
    status: TaskStatus = TaskStatus.PENDING
    created: float = field(default_factory=time.time)
    deadline: float = 0.0
    estimated_cost: float = 0.1
    expected_benefit: float = 0.3
    motivation: str = ""
    depends_on: list[str] = field(default_factory=list)
    context: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "task_id": self.task_id,
            "name": self.name,
            "description": self.description,
            "priority": self.priority,
            "status": self.status.value,
            "created": self.created,
            "deadline": self.deadline,
            "estimated_cost": self.estimated_cost,
            "expected_benefit": self.expected_benefit,
            "motivation": self.motivation,
            "depends_on": list(self.depends_on),
        }


@dataclass
class Goal:
    goal_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    label: str = ""
    description: str = ""
    priority: int = 5
    source: str = ""
    created: float = field(default_factory=time.time)
    achieved: bool = False
    tasks: list[str] = field(default_factory=list)


class Planner:

    def __init__(self):
        self.goals: list[Goal] = []
        self.tasks: dict[str, CognitiveTask] = {}
        self.max_tasks: int = 50

    def plan_from_gaps(self, gaps: list[dict], curiosity_score: float) -> list[CognitiveTask]:
        tasks = []
        for gap in gaps:
            task = CognitiveTask(
                name=f"explore_{gap.get('type', 'unknown')}",
                description=f"Colmare gap conoscitivo: {gap.get('type', '')} (count: {gap.get('count', 0)})",
                priority=min(10, int(curiosity_score * 10)),
                estimated_cost=0.15,
                expected_benefit=min(0.9, 0.3 + curiosity_score * 0.3),
                motivation=f"Gap di conoscenza rilevato: {gap.get('type', '')}",
            )
            tasks.append(task)
        return tasks

    def plan_from_curiosity(self, questions: list[str], score: float) -> list[CognitiveTask]:
        tasks = []
        for q in questions[:3]:
            task = CognitiveTask(
                name="curiosity_investigation",
                description=q,
                priority=min(10, int(score * 8)),
                estimated_cost=0.1,
                expected_benefit=score * 0.5,
                motivation=f"Curiosità: {q}",
            )
            tasks.append(task)
        return tasks

    def plan_from_goals(self) -> list[CognitiveTask]:
        tasks = []
        for goal in self.goals:
            if goal.achieved:
                continue
            task = CognitiveTask(
                name=f"goal_{goal.label}",
                description=goal.description,
                priority=goal.priority,
                estimated_cost=0.2,
                expected_benefit=0.6,
                motivation=f"Obiettivo: {goal.label}",
            )
            tasks.append(task)
        return tasks

    def plan_from_reflection(self, report) -> list[CognitiveTask]:
        tasks = []
        if report.conflicts:
            for c in report.conflicts[:2]:
                task = CognitiveTask(
                    name="resolve_conflict",
                    description=f"Conflitto tra {c.get('label_a', '?')} e {c.get('label_b', '?')}",
                    priority=8,
                    estimated_cost=0.2,
                    expected_benefit=0.7,
                    motivation=f"Conflitto: {c.get('property', '')}",
                )
                tasks.append(task)
        if report.missing_relations:
            for r in report.missing_relations[:2]:
                task = CognitiveTask(
                    name="add_relation",
                    description=f"Relazione mancante tra {r.get('source_label', '?')} e {r.get('target_label', '?')}",
                    priority=4,
                    estimated_cost=0.1,
                    expected_benefit=0.4,
                    motivation="Relazione suggerita dalla riflessione",
                )
                tasks.append(task)
        return tasks

    def add_goal(self, label: str, description: str, priority: int = 5, source: str = "user"):
        goal = Goal(label=label, description=description, priority=priority, source=source)
        self.goals.append(goal)
        return goal

    def add_task(self, task: CognitiveTask) -> bool:
        if len(self.tasks) >= self.max_tasks:
            return False
        self.tasks[task.task_id] = task
        return True

    def queued_tasks(self) -> list[CognitiveTask]:
        return [t for t in self.tasks.values() if t.status == TaskStatus.QUEUED]

    def pending_tasks(self) -> list[CognitiveTask]:
        return [t for t in self.tasks.values() if t.status == TaskStatus.PENDING]

    def next_task(self) -> Optional[CognitiveTask]:
        candidates = [t for t in self.tasks.values() if t.status in (TaskStatus.PENDING, TaskStatus.QUEUED)]
        if not candidates:
            return None
        candidates.sort(key=lambda x: (x.priority, -x.created))
        return candidates[0]

    def complete_task(self, task_id: str):
        task = self.tasks.get(task_id)
        if task:
            task.status = TaskStatus.COMPLETED

    def cancel_task(self, task_id: str):
        task = self.tasks.get(task_id)
        if task:
            task.status = TaskStatus.CANCELLED

    def plan_cycle(self, reflection_report, curiosity_output, state: dict) -> list[CognitiveTask]:
        all_tasks = []
        all_tasks.extend(self.plan_from_goals())
        all_tasks.extend(self.plan_from_gaps(
            reflection_report.gaps if hasattr(reflection_report, 'gaps') else [],
            state.get("curiosity_score", 0.5),
        ))
        all_tasks.extend(self.plan_from_curiosity(
            curiosity_output.questions if hasattr(curiosity_output, 'questions') else [],
            curiosity_output.curiosity_score if hasattr(curiosity_output, 'curiosity_score') else 0.5,
        ))
        if reflection_report:
            all_tasks.extend(self.plan_from_reflection(reflection_report))
        return all_tasks

    def stats(self) -> dict:
        return {
            "goals": len(self.goals),
            "goals_achieved": sum(1 for g in self.goals if g.achieved),
            "tasks_total": len(self.tasks),
            "tasks_pending": len(self.pending_tasks()),
            "tasks_queued": len(self.queued_tasks()),
            "tasks_completed": sum(1 for t in self.tasks.values() if t.status == TaskStatus.COMPLETED),
        }
