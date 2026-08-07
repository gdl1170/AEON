from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from aeon_core.cognitive_object import CognitiveObject
from aeon_core.memory.memory_system import MemorySystem, WorkingMemory, SemanticMemory, EpisodicMemory
from aeon_core.ontology.knowledge_graph import KnowledgeGraph
from aeon_core.ethics.ethical_core import EthicalCore
from aeon_core.identity import Identity


@dataclass
class Goals:
    active: List[dict] = field(default_factory=list)
    completed: List[dict] = field(default_factory=list)
    pending: List[dict] = field(default_factory=list)

    def snapshot(self) -> dict:
        return {
            "active_count": len(self.active),
            "completed_count": len(self.completed),
            "pending_count": len(self.pending),
        }


@dataclass
class EthicalState:
    total_evaluations: int = 0
    blocked: int = 0
    warnings: int = 0
    last_evaluation_time: float = 0.0
    principles_triggered: Dict[str, int] = field(default_factory=dict)

    def snapshot(self) -> dict:
        return {
            "total_evaluations": self.total_evaluations,
            "blocked": self.blocked,
            "warnings": self.warnings,
            "principles_triggered": dict(self.principles_triggered),
        }


@dataclass
class MetacognitiveState:
    total_objects_evaluated: int = 0
    total_conflicts: int = 0
    total_gaps: int = 0
    average_knowledge_level: str = "hypothesis"
    last_evaluation_time: float = 0.0

    def snapshot(self) -> dict:
        return {
            "total_objects_evaluated": self.total_objects_evaluated,
            "total_conflicts": self.total_conflicts,
            "total_gaps": self.total_gaps,
            "average_knowledge_level": self.average_knowledge_level,
        }


@dataclass
class CognitiveState:
    version: int = 2
    cycle_count: int = 0
    total_objects_created: int = 0
    total_deductions: int = 0
    total_events: int = 0
    average_confidence: float = 0.0
    last_experience_time: float = 0.0
    creation_time: float = field(default_factory=time.time)
    working_memory: Optional[WorkingMemory] = None
    semantic_memory: Optional[SemanticMemory] = None
    episodic_memory: Optional[EpisodicMemory] = None
    memory: Optional[MemorySystem] = None
    graph: Optional[KnowledgeGraph] = None
    ethics: Optional[EthicalCore] = None
    identity: Optional[Identity] = None
    goals: Goals = field(default_factory=Goals)
    ethical_state: EthicalState = field(default_factory=EthicalState)
    metacognitive_state: MetacognitiveState = field(default_factory=MetacognitiveState)

    def snapshot(self) -> dict:
        return {
            "version": self.version,
            "cycle_count": self.cycle_count,
            "total_objects_created": self.total_objects_created,
            "total_deductions": self.total_deductions,
            "total_events": self.total_events,
            "average_confidence": self.average_confidence,
            "last_experience_time": self.last_experience_time,
            "creation_time": self.creation_time,
            "memory": {
                "working": self.working_memory.size() if self.working_memory else 0,
                "semantic": self.semantic_memory.size() if self.semantic_memory else 0,
                "episodic": self.episodic_memory.size() if self.episodic_memory else 0,
            } if self.memory else {},
            "graph_size": self.graph.size() if self.graph else 0,
            "identity": self.identity.snapshot() if self.identity else {},
            "goals": self.goals.snapshot(),
            "ethical_state": self.ethical_state.snapshot(),
            "metacognitive_state": self.metacognitive_state.snapshot(),
        }
