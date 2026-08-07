from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class EventPriority(Enum):
    LOW = 0
    NORMAL = 1
    HIGH = 2
    CRITICAL = 3


class ModuleStatus(Enum):
    IDLE = "idle"
    RUNNING = "running"
    PAUSED = "paused"
    ERROR = "error"
    SLEEPING = "sleeping"
    COMPLETED = "completed"


class ConflictResolution(Enum):
    FIRST_WINS = "first_wins"
    LAST_WINS = "last_wins"
    HIGHEST_CONFIDENCE = "highest_confidence"
    HIGHEST_PRIORITY = "highest_priority"
    MERGE = "merge"
    MANUAL = "manual"


@dataclass
class CognitiveFabricEvent:
    event_id: str
    timestamp: float
    source_module: str
    target_module: Optional[str]
    event_type: str
    priority: EventPriority
    correlation_id: Optional[str]
    before_state: Dict[str, Any]
    proposed_state: Dict[str, Any]
    confidence: float
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "event_id": self.event_id[:8],
            "timestamp": self.timestamp,
            "source_module": self.source_module,
            "target_module": self.target_module,
            "event_type": self.event_type,
            "priority": self.priority.value,
            "correlation_id": self.correlation_id[:8] if self.correlation_id else None,
            "confidence": round(self.confidence, 3),
            "metadata": self.metadata,
            "age": round(time.time() - self.timestamp, 1),
        }


@dataclass
class ModuleProposal:
    module_id: str
    event_type: str
    target_state_key: str
    proposed_value: Any
    confidence: float
    priority: EventPriority
    evidence: List[str] = field(default_factory=list)
    reasoning: str = ""
    estimated_cost: float = 0.1
    estimated_time_ms: float = 100.0
    estimated_memory_mb: float = 10.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "module_id": self.module_id,
            "event_type": self.event_type,
            "target_state_key": self.target_state_key,
            "confidence": round(self.confidence, 3),
            "priority": self.priority.value,
            "evidence_count": len(self.evidence),
            "reasoning": self.reasoning[:100] if self.reasoning else "",
            "estimated_cost": self.estimated_cost,
            "estimated_time_ms": self.estimated_time_ms,
        }


@dataclass
class ConflictRecord:
    conflict_id: str
    timestamp: float
    state_key: str
    proposals: List[ModuleProposal]
    resolution: ConflictResolution
    resolved_value: Any
    resolved: bool = False
    resolution_reasoning: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "conflict_id": self.conflict_id[:8],
            "timestamp": self.timestamp,
            "state_key": self.state_key,
            "proposals": [p.to_dict() for p in self.proposals],
            "resolution": self.resolution.value,
            "resolved": self.resolved,
            "resolution_reasoning": self.resolution_reasoning[:100],
        }


@dataclass
class CognitiveSnapshot:
    snapshot_id: str
    timestamp: float
    cycle: int
    state: Dict[str, Any]
    parent_id: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "snapshot_id": self.snapshot_id[:8],
            "timestamp": self.timestamp,
            "cycle": self.cycle,
            "parent_id": self.parent_id[:8] if self.parent_id else None,
            "age": round(time.time() - self.timestamp, 1),
            "state_keys": list(self.state.keys()),
        }


@dataclass
class ModuleMetrics:
    module_id: str
    execution_count: int = 0
    total_time_ms: float = 0.0
    error_count: int = 0
    last_error: Optional[str] = None
    last_execution_time: float = 0.0
    avg_confidence: float = 0.0
    quality_score: float = 0.5
    contribution_score: float = 0.0
    status: ModuleStatus = ModuleStatus.IDLE

    def record_execution(self, duration_ms: float, confidence: float,
                         error: Optional[str] = None) -> None:
        self.execution_count += 1
        self.total_time_ms += duration_ms
        self.last_execution_time = time.time()
        self.avg_confidence = (self.avg_confidence * (self.execution_count - 1) + confidence) / self.execution_count
        if error:
            self.error_count += 1
            self.last_error = error
            self.quality_score = max(0.0, self.quality_score - 0.1)
        else:
            self.quality_score = min(1.0, self.quality_score + 0.05)
        self.contribution_score = self.quality_score * self.avg_confidence

    def to_dict(self) -> Dict[str, Any]:
        return {
            "module_id": self.module_id,
            "execution_count": self.execution_count,
            "total_time_ms": round(self.total_time_ms, 2),
            "error_count": self.error_count,
            "last_error": self.last_error,
            "avg_confidence": round(self.avg_confidence, 3),
            "quality_score": round(self.quality_score, 3),
            "contribution_score": round(self.contribution_score, 3),
            "status": self.status.value,
            "last_execution_time": self.last_execution_time,
        }
