from __future__ import annotations

import asyncio
import logging
import time
from typing import Any, Optional

from core.dcf.accf.cognitive_event_bus import ACCFEventBus
from core.dcf.accf.config import ACCFConfig
from core.dcf.accf.models import (
    Curiosity,
    EventPriority,
    EventStatus,
    Experiment,
    Hypothesis,
    Reflection,
    ThinkingEvent,
    ThinkingEventType,
    ThinkingState,
    Workspace,
)
from core.dcf.accf.narrative_generator import NarrativeGenerator

log = logging.getLogger("accf.thinking")


class ThinkingEngine:
    def __init__(
        self,
        config: Optional[ACCFConfig] = None,
        event_bus: Optional[ACCFEventBus] = None,
        narrative_generator: Optional[NarrativeGenerator] = None,
    ) -> None:
        self._config = config or ACCFConfig()
        self._event_bus = event_bus or ACCFEventBus()
        self._narrative = narrative_generator or NarrativeGenerator()
        self._reflections: list[Reflection] = []
        self._experiments: list[Experiment] = []
        self._hypotheses: list[Hypothesis] = []
        self._curiosities: list[Curiosity] = []
        self._workspaces: list[Workspace] = []
        self._state = ThinkingState()
        self._running = False
        self._task: Optional[asyncio.Task] = None
        self._tick_count = 0

    @property
    def state(self) -> ThinkingState:
        return self._state

    @property
    def reflections(self) -> list[Reflection]:
        return list(self._reflections)

    @property
    def experiments(self) -> list[Experiment]:
        return list(self._experiments)

    @property
    def hypotheses(self) -> list[Hypothesis]:
        return list(self._hypotheses)

    @property
    def curiosities(self) -> list[Curiosity]:
        return list(self._curiosities)

    @property
    def workspaces(self) -> list[Workspace]:
        return list(self._workspaces)

    async def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._thinking_loop())
        log.info("Thinking Engine started")

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        log.info("Thinking Engine stopped")

    async def _thinking_loop(self) -> None:
        while self._running:
            try:
                self._tick_count += 1
                self._update_state()
                await asyncio.sleep(self._config.thinking_tick_interval)
            except asyncio.CancelledError:
                break
            except Exception:
                log.exception("Thinking Engine tick error")

    def _update_state(self) -> None:
        self._state.active_processes = (
            sum(1 for e in self._experiments if e.status == EventStatus.ACTIVE)
            + sum(1 for h in self._hypotheses if h.status == EventStatus.PENDING)
        )
        self._state.total_reflections = len(self._reflections)
        self._state.total_hypotheses = len(self._hypotheses)
        self._state.total_experiments = len(self._experiments)
        self._state.total_conflicts = 0
        self._state.active_curiosities = sum(
            1 for c in self._curiosities if c.status == EventStatus.ACTIVE
        )
        confidences = []
        for h in self._hypotheses:
            if h.confidence > 0:
                confidences.append(h.confidence)
        for r in self._reflections:
            if r.confidence > 0:
                confidences.append(r.confidence)
        self._state.avg_confidence = (
            sum(confidences) / len(confidences) if confidences else 0.0
        )
        self._state.cognitive_load = min(
            1.0, self._state.active_processes / 20.0
        )

    async def publish_thinking_event(
        self,
        event_type: ThinkingEventType,
        title: str = "",
        description: str = "",
        confidence: float = 0.0,
        priority: EventPriority = EventPriority.MEDIUM,
        source: str = "",
        workspace_id: str = "",
        metadata: Optional[dict] = None,
    ) -> ThinkingEvent:
        event = await self._event_bus.inject_thinking_event(
            event_type=event_type,
            title=title,
            description=description,
            confidence=confidence,
            priority=priority,
            source=source or "thinking_engine",
            workspace_id=workspace_id,
            metadata=metadata,
        )
        if self._config.narrative_enabled:
            narrative = self._narrative.generate_thinking_narrative(event)
            log.debug("[THINK] %s", narrative)

        if event_type == ThinkingEventType.REFLECTION:
            self._reflections.append(Reflection(
                content=description or title,
                confidence=confidence,
                priority=priority,
            ))
        elif event_type == ThinkingEventType.EXPERIMENT:
            self._experiments.append(Experiment(
                name=title,
                description=description,
                status=EventStatus.ACTIVE,
                progress=0.0,
            ))
        elif event_type == ThinkingEventType.HYPOTHESIS:
            self._hypotheses.append(Hypothesis(
                content=description or title,
                confidence=confidence,
            ))
        elif event_type == ThinkingEventType.CURIOSITY:
            self._curiosities.append(Curiosity(
                question=title,
                description=description,
                priority=priority,
            ))
        return event

    def add_reflection(self, content: str, confidence: float = 0.0,
                       priority: EventPriority = EventPriority.MEDIUM) -> Reflection:
        reflection = Reflection(
            content=content,
            confidence=confidence,
            priority=priority,
        )
        self._reflections.append(reflection)
        return reflection

    def add_experiment(self, name: str, description: str = "",
                       hypothesis: str = "") -> Experiment:
        experiment = Experiment(
            name=name,
            description=description,
            hypothesis=hypothesis,
            status=EventStatus.ACTIVE,
        )
        self._experiments.append(experiment)
        return experiment

    def update_experiment(self, experiment_id: str, progress: float,
                          status: Optional[EventStatus] = None) -> bool:
        for exp in self._experiments:
            if exp.id == experiment_id:
                exp.progress = min(1.0, max(0.0, progress))
                if status:
                    exp.status = status
                    if status in (EventStatus.COMPLETED, EventStatus.FAILED):
                        exp.completed_at = time.time()
                return True
        return False

    def add_hypothesis(self, content: str, confidence: float = 0.0) -> Hypothesis:
        hypothesis = Hypothesis(content=content, confidence=confidence)
        self._hypotheses.append(hypothesis)
        return hypothesis

    def add_curiosity(self, question: str, description: str = "",
                      priority: EventPriority = EventPriority.MEDIUM) -> Curiosity:
        curiosity = Curiosity(
            question=question,
            description=description,
            priority=priority,
        )
        self._curiosities.append(curiosity)
        return curiosity

    def create_workspace(self, name: str, description: str = "") -> Workspace:
        workspace = Workspace(name=name, description=description)
        self._workspaces.append(workspace)
        return workspace

    def get_workspace(self, workspace_id: str) -> Optional[Workspace]:
        for w in self._workspaces:
            if w.id == workspace_id:
                return w
        return None

    def get_active_experiments(self) -> list[Experiment]:
        return [e for e in self._experiments if e.status == EventStatus.ACTIVE]

    def get_state(self) -> dict[str, Any]:
        return {
            "state": {
                "active_processes": self._state.active_processes,
                "total_reflections": self._state.total_reflections,
                "total_hypotheses": self._state.total_hypotheses,
                "total_experiments": self._state.total_experiments,
                "active_curiosities": self._state.active_curiosities,
                "avg_confidence": round(self._state.avg_confidence, 4),
                "cognitive_load": round(self._state.cognitive_load, 4),
                "memory_usage": self._state.memory_usage,
                "reasoning_active": self._state.reasoning_active,
            },
            "reflections": [
                {"id": r.id, "content": r.content, "confidence": r.confidence,
                 "impact": r.impact, "priority": r.priority.value,
                 "timestamp": r.timestamp, "resolved": r.resolved}
                for r in self._reflections[-50:]
            ],
            "experiments": [
                {"id": e.id, "name": e.name, "description": e.description,
                 "status": e.status.value, "progress": e.progress,
                 "hypothesis": e.hypothesis, "datasets_analyzed": e.datasets_analyzed,
                 "timestamp": e.timestamp}
                for e in self._experiments[-50:]
            ],
            "hypotheses": [
                {"id": h.id, "content": h.content, "confidence": h.confidence,
                 "status": h.status.value, "experiment_id": h.experiment_id,
                 "timestamp": h.timestamp}
                for h in self._hypotheses[-50:]
            ],
            "curiosities": [
                {"id": c.id, "question": c.question, "description": c.description,
                 "priority": c.priority.value, "status": c.status.value,
                 "timestamp": c.timestamp}
                for c in self._curiosities[-50:]
            ],
            "workspaces": [
                {"id": w.id, "name": w.name, "description": w.description,
                 "active": w.active, "created_at": w.created_at}
                for w in self._workspaces
            ],
        }

    def to_dict(self) -> dict:
        return {
            "reflections": [r.__dict__ for r in self._reflections],
            "experiments": [e.__dict__ for e in self._experiments],
            "hypotheses": [h.__dict__ for h in self._hypotheses],
            "curiosities": [c.__dict__ for c in self._curiosities],
            "workspaces": [w.__dict__ for w in self._workspaces],
            "state": self._state.__dict__,
        }

    @classmethod
    def from_dict(cls, data: dict, config: Optional[ACCFConfig] = None,
                  event_bus: Optional[ACCFEventBus] = None,
                  narrative: Optional[NarrativeGenerator] = None) -> ThinkingEngine:
        engine = cls(config=config, event_bus=event_bus, narrative_generator=narrative)
        for r_data in data.get("reflections", []):
            engine._reflections.append(Reflection(**r_data))
        for e_data in data.get("experiments", []):
            engine._experiments.append(Experiment(**e_data))
        for h_data in data.get("hypotheses", []):
            engine._hypotheses.append(Hypothesis(**h_data))
        for c_data in data.get("curiosities", []):
            engine._curiosities.append(Curiosity(**c_data))
        for w_data in data.get("workspaces", []):
            engine._workspaces.append(Workspace(**w_data))
        if "state" in data:
            engine._state = ThinkingState(**data["state"])
        return engine
