from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional


class ThinkingEventType(str, Enum):
    REFLECTION = "reflection"
    CURIOSITY = "curiosity"
    HYPOTHESIS = "hypothesis"
    EXPERIMENT = "experiment"
    CONFLICT = "conflict"
    PLANNING = "planning"
    SELF_EVALUATION = "self_evaluation"


class TellingEventType(str, Enum):
    LEARNING = "learning"
    DISCOVERY = "discovery"
    KNOWLEDGE_UPDATE = "knowledge_update"
    EVOLUTION = "evolution"
    SECURITY = "security"
    GOAL_COMPLETED = "goal_completed"


class EventPriority(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class EventStatus(str, Enum):
    ACTIVE = "active"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    PENDING = "pending"


@dataclass
class BaseEvent:
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    title: str = ""
    description: str = ""
    confidence: float = 0.0
    priority: EventPriority = EventPriority.MEDIUM
    status: EventStatus = EventStatus.ACTIVE
    timestamp: float = field(default_factory=time.time)
    related_modules: list[str] = field(default_factory=list)
    source: str = ""


@dataclass
class ThinkingEvent(BaseEvent):
    event_type: ThinkingEventType = ThinkingEventType.REFLECTION
    workspace_id: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class TellingEvent(BaseEvent):
    event_type: TellingEventType = TellingEventType.LEARNING
    narrative_text: str = ""
    metrics: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class Reflection:
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    content: str = ""
    confidence: float = 0.0
    impact: float = 0.0
    priority: EventPriority = EventPriority.MEDIUM
    timestamp: float = field(default_factory=time.time)
    resolved: bool = False
    related_events: list[str] = field(default_factory=list)


@dataclass
class Experiment:
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    name: str = ""
    description: str = ""
    status: EventStatus = EventStatus.PENDING
    progress: float = 0.0
    hypothesis: str = ""
    datasets_analyzed: int = 0
    results: dict[str, Any] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)
    completed_at: Optional[float] = None


@dataclass
class Hypothesis:
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    content: str = ""
    confidence: float = 0.0
    status: EventStatus = EventStatus.PENDING
    experiment_id: str = ""
    timestamp: float = field(default_factory=time.time)
    verified: Optional[bool] = None


@dataclass
class Discovery:
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    content: str = ""
    event_type: str = "causal_relation"
    confidence: float = 0.0
    source_module: str = ""
    timestamp: float = field(default_factory=time.time)
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class LearningEvent:
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    concept: str = ""
    description: str = ""
    accuracy_before: float = 0.0
    accuracy_after: float = 0.0
    module: str = ""
    timestamp: float = field(default_factory=time.time)


@dataclass
class Curiosity:
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    question: str = ""
    description: str = ""
    priority: EventPriority = EventPriority.MEDIUM
    status: EventStatus = EventStatus.ACTIVE
    timestamp: float = field(default_factory=time.time)
    related_concepts: list[str] = field(default_factory=list)


@dataclass
class Workspace:
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    name: str = ""
    description: str = ""
    active: bool = True
    created_at: float = field(default_factory=time.time)
    events: list[str] = field(default_factory=list)


@dataclass
class NarrativeEvent:
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    narrative_text: str = ""
    period_start: float = 0.0
    period_end: float = 0.0
    events_summarized: int = 0
    metrics: dict[str, Any] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)


@dataclass
class ThinkingState:
    active_processes: int = 0
    total_reflections: int = 0
    total_hypotheses: int = 0
    total_experiments: int = 0
    total_conflicts: int = 0
    active_curiosities: int = 0
    avg_confidence: float = 0.0
    memory_usage: int = 0
    cognitive_load: float = 0.0
    reasoning_active: int = 0


@dataclass
class TellingState:
    total_learnings: int = 0
    total_discoveries: int = 0
    knowledge_base_size: int = 0
    relations_count: int = 0
    evolution_score: float = 0.0
    avg_narrative_quality: float = 0.0
    last_narrative: str = ""
