from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class OperatorType(str, Enum):
    KNOWLEDGE_INTEGRATION = "knowledge_integration"
    BELIEF_REVISION = "belief_revision"
    UNDERSTANDING_MAPPING = "understanding_mapping"
    SIMULATION = "simulation"
    EVOLUTION = "evolution"
    METACOGNITION = "metacognition"


@dataclass
class KnowledgeDelta:
    new_knowledge_items: int = 0
    knowledge_growth: float = 0.0
    coherence_score: float = 1.0
    consistency_impact: float = 0.0
    new_concepts: int = 0
    new_relations: int = 0

    def to_dict(self) -> Dict:
        return {
            "new_knowledge_items": self.new_knowledge_items,
            "knowledge_growth": round(self.knowledge_growth, 4),
            "coherence_score": round(self.coherence_score, 4),
            "consistency_impact": round(self.consistency_impact, 4),
            "new_concepts": self.new_concepts,
            "new_relations": self.new_relations,
        }


@dataclass
class BeliefDelta:
    beliefs_updated: int = 0
    confidence_shift: float = 0.0
    hypotheses_revised: int = 0
    conflicts_detected: int = 0
    conflicts_resolved: int = 0
    belief_state_changed: bool = False

    def to_dict(self) -> Dict:
        return {
            "beliefs_updated": self.beliefs_updated,
            "confidence_shift": round(self.confidence_shift, 4),
            "hypotheses_revised": self.hypotheses_revised,
            "conflicts_detected": self.conflicts_detected,
            "conflicts_resolved": self.conflicts_resolved,
            "belief_state_changed": self.belief_state_changed,
        }


@dataclass
class UnderstandingDelta:
    understanding_gain: float = 0.0
    depth_increase: float = 0.0
    gaps_reduced: int = 0
    new_insights: int = 0

    def to_dict(self) -> Dict:
        return {
            "understanding_gain": round(self.understanding_gain, 4),
            "depth_increase": round(self.depth_increase, 4),
            "gaps_reduced": self.gaps_reduced,
            "new_insights": self.new_insights,
        }


@dataclass
class SimulationDelta:
    predictions_made: int = 0
    accuracy: float = 0.0
    confidence: float = 0.0
    alternative_outcomes: int = 0

    def to_dict(self) -> Dict:
        return {
            "predictions_made": self.predictions_made,
            "accuracy": round(self.accuracy, 4),
            "confidence": round(self.confidence, 4),
            "alternative_outcomes": self.alternative_outcomes,
        }


@dataclass
class EvolutionDelta:
    protocol_applied: str = ""
    events_created: int = 0
    growth_index: float = 0.0
    identity_shift: float = 0.0

    def to_dict(self) -> Dict:
        return {
            "protocol_applied": self.protocol_applied,
            "events_created": self.events_created,
            "growth_index": round(self.growth_index, 4),
            "identity_shift": round(self.identity_shift, 4),
        }


@dataclass
class MetacognitionDelta:
    known_unknowns: int = 0
    understanding_level: float = 0.0
    limits_identified: int = 0
    uncertainties: int = 0
    self_awareness_gain: float = 0.0

    def to_dict(self) -> Dict:
        return {
            "known_unknowns": self.known_unknowns,
            "understanding_level": round(self.understanding_level, 4),
            "limits_identified": self.limits_identified,
            "uncertainties": self.uncertainties,
            "self_awareness_gain": round(self.self_awareness_gain, 4),
        }


@dataclass
class CognitiveAlgebraState:
    knowledge_space: Dict[str, Any] = field(default_factory=dict)
    belief_space: Dict[str, Any] = field(default_factory=dict)
    understanding_space: Dict[str, Any] = field(default_factory=dict)
    identity_space: Dict[str, Any] = field(default_factory=dict)
    goal_space: Dict[str, Any] = field(default_factory=dict)
    memory_space: Dict[str, Any] = field(default_factory=dict)
    world_model: Dict[str, Any] = field(default_factory=dict)
    metacognition_space: Dict[str, Any] = field(default_factory=dict)
    cognitive_fitness: Dict[str, float] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict:
        return {
            "knowledge_space": self.knowledge_space,
            "belief_space": self.belief_space,
            "understanding_space": self.understanding_space,
            "identity_space": self.identity_space,
            "goal_space": self.goal_space,
            "memory_space": self.memory_space,
            "world_model": self.world_model,
            "metacognition_space": self.metacognition_space,
            "cognitive_fitness": dict(self.cognitive_fitness),
            "timestamp": self.timestamp,
        }


@dataclass
class AlgebraEvent:
    event_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    operator: OperatorType = OperatorType.KNOWLEDGE_INTEGRATION
    input_state_hash: str = ""
    output_state_hash: str = ""
    delta: Dict[str, Any] = field(default_factory=dict)
    confidence: float = 0.0
    timestamp: float = field(default_factory=time.time)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict:
        return {
            "event_id": self.event_id,
            "operator": self.operator.value,
            "input_state_hash": self.input_state_hash,
            "output_state_hash": self.output_state_hash,
            "delta": self.delta,
            "confidence": round(self.confidence, 4),
            "timestamp": self.timestamp,
            "metadata": self.metadata,
        }


@dataclass
class CognitiveFitnessScore:
    knowledge: float = 0.0
    belief: float = 0.0
    understanding: float = 0.0
    self_knowledge: float = 0.0
    prediction: float = 0.0
    simulation: float = 0.0
    overall: float = 0.0
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict:
        return {
            "knowledge": round(self.knowledge, 4),
            "belief": round(self.belief, 4),
            "understanding": round(self.understanding, 4),
            "self_knowledge": round(self.self_knowledge, 4),
            "prediction": round(self.prediction, 4),
            "simulation": round(self.simulation, 4),
            "overall": round(self.overall, 4),
            "timestamp": self.timestamp,
        }


@dataclass
class CognitiveDistanceResult:
    distance: float = 0.0
    knowledge_distance: float = 0.0
    belief_distance: float = 0.0
    understanding_distance: float = 0.0
    identity_distance: float = 0.0
    fitness_distance: float = 0.0
    state_a_id: str = ""
    state_b_id: str = ""
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict:
        return {
            "distance": round(self.distance, 4),
            "knowledge_distance": round(self.knowledge_distance, 4),
            "belief_distance": round(self.belief_distance, 4),
            "understanding_distance": round(self.understanding_distance, 4),
            "identity_distance": round(self.identity_distance, 4),
            "fitness_distance": round(self.fitness_distance, 4),
            "state_a_id": self.state_a_id,
            "state_b_id": self.state_b_id,
            "timestamp": self.timestamp,
        }


@dataclass
class EvolutionTransformation:
    transformation_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    source_snapshot_id: str = ""
    target_snapshot_id: str = ""
    operator_used: OperatorType = OperatorType.EVOLUTION
    experience: Dict[str, Any] = field(default_factory=dict)
    delta_state: Dict[str, Any] = field(default_factory=dict)
    metrics: Dict[str, float] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict:
        return {
            "transformation_id": self.transformation_id,
            "source_snapshot_id": self.source_snapshot_id,
            "target_snapshot_id": self.target_snapshot_id,
            "operator_used": self.operator_used.value,
            "experience": self.experience,
            "delta_state": self.delta_state,
            "metrics": dict(self.metrics),
            "timestamp": self.timestamp,
        }
