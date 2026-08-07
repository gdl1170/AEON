from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class IdentityEventType(str, Enum):
    IDENTITY_CREATED = "identity_created"
    IDENTITY_UPDATED = "identity_updated"
    CAPABILITY_CHANGED = "capability_changed"
    LIMITATION_DISCOVERED = "limitation_discovered"
    SELF_EVALUATION_COMPLETED = "self_evaluation_completed"
    IDENTITY_CONFLICT = "identity_conflict"
    SELF_IMPROVEMENT_DETECTED = "self_improvement_detected"
    VALUE_SHIFT = "value_shift"
    GOAL_REVISION = "goal_revision"
    CONFIDENCE_CALIBRATION = "confidence_calibration"
    KNOWLEDGE_MILESTONE = "knowledge_milestone"
    STRATEGY_EVOLUTION = "strategy_evolution"


@dataclass
class IdentitySnapshot:
    timestamp: float = field(default_factory=time.time)
    knowledge_profile: Dict[str, float] = field(default_factory=dict)
    understanding_profile: Dict[str, float] = field(default_factory=dict)
    goal_profile: Dict[str, float] = field(default_factory=dict)
    value_profile: Dict[str, float] = field(default_factory=dict)
    capability_profile: Dict[str, float] = field(default_factory=dict)
    confidence_profile: Dict[str, float] = field(default_factory=dict)
    memory_signature: Dict[str, Any] = field(default_factory=dict)
    identity_vector_hash: str = ""

    def to_dict(self) -> Dict:
        return {
            "timestamp": self.timestamp,
            "knowledge_profile": dict(self.knowledge_profile),
            "understanding_profile": dict(self.understanding_profile),
            "goal_profile": dict(self.goal_profile),
            "value_profile": dict(self.value_profile),
            "capability_profile": dict(self.capability_profile),
            "confidence_profile": dict(self.confidence_profile),
            "memory_signature": dict(self.memory_signature),
            "identity_vector_hash": self.identity_vector_hash,
        }


@dataclass
class IdentityEvent:
    event_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    time: float = field(default_factory=time.time)
    trigger: str = ""
    previous_state: Optional[IdentitySnapshot] = None
    new_state: Optional[IdentitySnapshot] = None
    reason: str = ""
    impact: Dict[str, float] = field(default_factory=dict)
    event_type: IdentityEventType = IdentityEventType.IDENTITY_UPDATED
    narrative: str = ""

    def to_dict(self) -> Dict:
        return {
            "event_id": self.event_id,
            "time": self.time,
            "trigger": self.trigger,
            "previous_state": self.previous_state.to_dict() if self.previous_state else None,
            "new_state": self.new_state.to_dict() if self.new_state else None,
            "reason": self.reason,
            "impact": dict(self.impact),
            "event_type": self.event_type.value,
            "narrative": self.narrative,
        }


@dataclass
class SelfEvaluation:
    timestamp: float = field(default_factory=time.time)
    domain: str = ""
    ability: str = "unknown"
    confidence: float = 0.0
    limitation: str = ""
    improvement_strategy: str = ""
    evidence: str = ""

    def to_dict(self) -> Dict:
        return {
            "timestamp": self.timestamp,
            "domain": self.domain,
            "ability": self.ability,
            "confidence": round(self.confidence, 4),
            "limitation": self.limitation,
            "improvement_strategy": self.improvement_strategy,
            "evidence": self.evidence,
        }


@dataclass
class SelfKnowledgeRow:
    capability: str = ""
    knowledge: str = "low"
    understanding: str = "low"
    confidence: float = 0.0

    def to_dict(self) -> Dict:
        return {
            "capability": self.capability,
            "knowledge": self.knowledge,
            "understanding": self.understanding,
            "confidence": round(self.confidence, 4),
        }


@dataclass
class IdentityConflict:
    detected: bool = False
    timestamp: float = 0.0
    decision_a: str = ""
    decision_b: str = ""
    conflicting_values: List[str] = field(default_factory=list)
    conflicting_goals: List[str] = field(default_factory=list)
    resolution: str = ""

    def to_dict(self) -> Dict:
        return {
            "detected": self.detected,
            "timestamp": self.timestamp,
            "decision_a": self.decision_a,
            "decision_b": self.decision_b,
            "conflicting_values": self.conflicting_values,
            "conflicting_goals": self.conflicting_goals,
            "resolution": self.resolution,
        }


@dataclass
class CognitiveAutobiographyEntry:
    event_id: str = ""
    event_type: str = ""
    timestamp: float = 0.0
    title: str = ""
    description: str = ""
    effect: str = ""
    change_description: str = ""
    significance: float = 0.0

    def to_dict(self) -> Dict:
        return {
            "event_id": self.event_id,
            "event_type": self.event_type,
            "timestamp": self.timestamp,
            "title": self.title,
            "description": self.description,
            "effect": self.effect,
            "change_description": self.change_description,
            "significance": round(self.significance, 4),
        }


@dataclass
class SelfAwarenessReport:
    identity_stability: float = 0.0
    self_knowledge: float = 0.0
    known_limitations: int = 0
    learning_events: int = 0
    growth_rate: float = 0.0
    confidence_calibration: float = 0.0
    timestamp: float = field(default_factory=time.time)
    total_identity_events: int = 0
    conflicts_detected: int = 0
    improvements_applied: int = 0

    def to_dict(self) -> Dict:
        return {
            "identity_stability": round(self.identity_stability, 4),
            "self_knowledge": round(self.self_knowledge, 4),
            "known_limitations": self.known_limitations,
            "learning_events": self.learning_events,
            "growth_rate": round(self.growth_rate, 4),
            "confidence_calibration": round(self.confidence_calibration, 4),
            "timestamp": self.timestamp,
            "total_identity_events": self.total_identity_events,
            "conflicts_detected": self.conflicts_detected,
            "improvements_applied": self.improvements_applied,
        }


@dataclass
class IdentityPrediction:
    timestamp: float = field(default_factory=time.time)
    predicted_capabilities: Dict[str, float] = field(default_factory=dict)
    predicted_limitations: List[str] = field(default_factory=list)
    predicted_confidence: float = 0.0
    prediction_horizon: str = "short_term"
    confidence_in_prediction: float = 0.0

    def to_dict(self) -> Dict:
        return {
            "timestamp": self.timestamp,
            "predicted_capabilities": dict(self.predicted_capabilities),
            "predicted_limitations": self.predicted_limitations,
            "predicted_confidence": round(self.predicted_confidence, 4),
            "prediction_horizon": self.prediction_horizon,
            "confidence_in_prediction": round(self.confidence_in_prediction, 4),
        }
