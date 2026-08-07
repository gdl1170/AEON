from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional

import numpy as np


class LearningStrategy(str, Enum):
    DOCUMENT_ACQUISITION = "document_acquisition"
    COMPARATIVE_STUDY = "comparative_study"
    PROBLEM_SOLVING = "problem_solving"
    SIMULATION = "simulation"
    DISCUSSION = "discussion"
    EXPERIENCE = "experience"
    TUTORIAL = "tutorial"


class EducationPhase(str, Enum):
    GOAL = "goal"
    PLANNING = "planning"
    ACQUISITION = "acquisition"
    COMPREHENSION = "comprehension"
    APPLICATION = "application"
    VERIFICATION = "verification"
    REFLECTION = "reflection"
    CONSOLIDATION = "consolidation"
    CURRICULUM_UPDATE = "curriculum_update"


class ConceptComponent(str, Enum):
    UNDERSTANDING = "understanding"
    RECALL = "recall"
    APPLICATION = "application"
    REASONING = "reasoning"
    TRANSFER = "transfer"
    CONFIDENCE = "confidence"


@dataclass
class ConceptMastery:
    concept: str
    understanding: float = 0.0
    recall: float = 0.0
    application: float = 0.0
    reasoning: float = 0.0
    transfer: float = 0.0
    confidence: float = 0.0

    @property
    def mastery_index(self) -> float:
        return (self.understanding + self.application + self.reasoning + self.confidence) / 4.0

    def to_dict(self) -> Dict:
        return {
            "concept": self.concept,
            "understanding": round(self.understanding, 4),
            "recall": round(self.recall, 4),
            "application": round(self.application, 4),
            "reasoning": round(self.reasoning, 4),
            "transfer": round(self.transfer, 4),
            "confidence": round(self.confidence, 4),
            "mastery_index": round(self.mastery_index, 4),
        }


@dataclass
class CognitiveProfile:
    domain: str = ""
    knowledge_level: float = 0.0
    gaps: List[str] = field(default_factory=list)
    recommended_action: str = ""
    strengths: List[str] = field(default_factory=list)
    weak_areas: List[str] = field(default_factory=list)
    recurring_errors: List[str] = field(default_factory=list)
    mature_concepts: List[str] = field(default_factory=list)
    available_capabilities: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict:
        return {
            "domain": self.domain,
            "knowledge_level": round(self.knowledge_level, 4),
            "gaps": self.gaps[:10],
            "recommended_action": self.recommended_action,
            "strengths": self.strengths[:10],
            "weak_areas": self.weak_areas[:10],
            "recurring_errors": self.recurring_errors[:10],
            "mature_concepts": self.mature_concepts[:10],
            "available_capabilities": self.available_capabilities[:10],
        }


@dataclass
class CurriculumNode:
    node_id: str
    topic: str
    domain: str
    prerequisites: List[str] = field(default_factory=list)
    children: List[str] = field(default_factory=list)
    depth: int = 0
    importance: float = 0.5
    mastery: Optional[ConceptMastery] = None
    strategy: LearningStrategy = LearningStrategy.DOCUMENT_ACQUISITION
    status: str = "pending"
    created_at: float = field(default_factory=time.time)
    completed_at: Optional[float] = None

    def to_dict(self) -> Dict:
        return {
            "node_id": self.node_id,
            "topic": self.topic,
            "domain": self.domain,
            "prerequisites": self.prerequisites,
            "children": self.children,
            "depth": self.depth,
            "importance": round(self.importance, 4),
            "mastery": self.mastery.to_dict() if self.mastery else None,
            "strategy": self.strategy.value,
            "status": self.status,
            "created_at": self.created_at,
            "completed_at": self.completed_at,
        }


@dataclass
class KnowledgeGap:
    concept: str
    expected_level: float
    current_level: float
    severity: float = 0.5
    detected_at: float = field(default_factory=time.time)
    related_questions: List[str] = field(default_factory=list)
    related_errors: List[str] = field(default_factory=list)

    @property
    def gap(self) -> float:
        return max(0.0, self.expected_level - self.current_level)

    def to_dict(self) -> Dict:
        return {
            "concept": self.concept,
            "expected_level": round(self.expected_level, 4),
            "current_level": round(self.current_level, 4),
            "gap": round(self.gap, 4),
            "severity": round(self.severity, 4),
            "detected_at": self.detected_at,
            "related_questions": self.related_questions[:5],
            "related_errors": self.related_errors[:5],
        }


@dataclass
class LearningTask:
    task_id: str
    topic: str
    domain: str
    strategy: LearningStrategy
    status: str = "pending"
    priority: float = 0.5
    created_at: float = field(default_factory=time.time)
    started_at: Optional[float] = None
    completed_at: Optional[float] = None
    result: Optional[Dict] = None
    mastery_before: Optional[ConceptMastery] = None
    mastery_after: Optional[ConceptMastery] = None
    source_node_id: Optional[str] = None

    def to_dict(self) -> Dict:
        return {
            "task_id": self.task_id,
            "topic": self.topic,
            "domain": self.domain,
            "strategy": self.strategy.value,
            "status": self.status,
            "priority": round(self.priority, 4),
            "created_at": self.created_at,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "result": self.result,
            "mastery_before": self.mastery_before.to_dict() if self.mastery_before else None,
            "mastery_after": self.mastery_after.to_dict() if self.mastery_after else None,
            "source_node_id": self.source_node_id,
        }


@dataclass
class EducationGoal:
    goal_id: str
    domain: str
    description: str
    target_level: float = 0.8
    current_progress: float = 0.0
    priority: float = 0.5
    source: str = "system"
    created_at: float = field(default_factory=time.time)
    completed_at: Optional[float] = None
    active: bool = True
    sub_goals: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict:
        return {
            "goal_id": self.goal_id,
            "domain": self.domain,
            "description": self.description,
            "target_level": round(self.target_level, 4),
            "current_progress": round(self.current_progress, 4),
            "priority": round(self.priority, 4),
            "source": self.source,
            "created_at": self.created_at,
            "completed_at": self.completed_at,
            "active": self.active,
            "sub_goals": self.sub_goals,
        }


@dataclass
class LearningMemoryEntry:
    concept: str
    attempts: int = 0
    errors: int = 0
    best_strategy: str = ""
    level: str = "beginner"
    first_encountered: float = field(default_factory=time.time)
    last_reviewed: float = field(default_factory=time.time)
    strategies_tried: List[str] = field(default_factory=list)
    strategy_performance: Dict[str, float] = field(default_factory=dict)
    common_errors: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict:
        return {
            "concept": self.concept,
            "attempts": self.attempts,
            "errors": self.errors,
            "best_strategy": self.best_strategy,
            "level": self.level,
            "first_encountered": self.first_encountered,
            "last_reviewed": self.last_reviewed,
            "strategies_tried": self.strategies_tried,
            "strategy_performance": self.strategy_performance,
            "common_errors": self.common_errors[:5],
        }


@dataclass
class LearningMaterial:
    material_id: str
    material_type: str  # exercise, question, test, simulation, case_study
    topic: str
    domain: str
    content: str
    difficulty: float = 0.5
    target_gap: Optional[str] = None
    created_at: float = field(default_factory=time.time)
    usage_count: int = 0
    effectiveness: float = 0.0

    def to_dict(self) -> Dict:
        return {
            "material_id": self.material_id,
            "material_type": self.material_type,
            "topic": self.topic,
            "domain": self.domain,
            "content": self.content[:200],
            "difficulty": round(self.difficulty, 4),
            "target_gap": self.target_gap,
            "created_at": self.created_at,
            "usage_count": self.usage_count,
            "effectiveness": round(self.effectiveness, 4),
        }


@dataclass
class EducationCycleRecord:
    cycle_id: str
    goal_id: str
    phases: List[Dict] = field(default_factory=list)
    current_phase: EducationPhase = EducationPhase.GOAL
    started_at: float = field(default_factory=time.time)
    completed_at: Optional[float] = None
    knowledge_gain: float = 0.0

    def to_dict(self) -> Dict:
        return {
            "cycle_id": self.cycle_id,
            "goal_id": self.goal_id,
            "phases": self.phases,
            "current_phase": self.current_phase.value,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "knowledge_gain": round(self.knowledge_gain, 4),
        }


@dataclass
class ACEFMetrics:
    total_cycles: int = 0
    active_cycles: int = 0
    total_tasks: int = 0
    completed_tasks: int = 0
    total_goals: int = 0
    active_goals: int = 0
    gaps_detected: int = 0
    gaps_resolved: int = 0
    materials_created: int = 0
    avg_mastery: float = 0.0
    learning_efficiency: float = 0.0
    cognitive_growth: float = 0.0
    curriculum_adaptations: int = 0

    def to_dict(self) -> Dict:
        return {
            "total_cycles": self.total_cycles,
            "active_cycles": self.active_cycles,
            "total_tasks": self.total_tasks,
            "completed_tasks": self.completed_tasks,
            "total_goals": self.total_goals,
            "active_goals": self.active_goals,
            "gaps_detected": self.gaps_detected,
            "gaps_resolved": self.gaps_resolved,
            "materials_created": self.materials_created,
            "avg_mastery": round(self.avg_mastery, 4),
            "learning_efficiency": round(self.learning_efficiency, 4),
            "cognitive_growth": round(self.cognitive_growth, 4),
            "curriculum_adaptations": self.curriculum_adaptations,
        }
