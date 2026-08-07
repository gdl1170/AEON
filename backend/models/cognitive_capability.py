from __future__ import annotations

import math
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional


@dataclass
class CognitiveCapabilityState:
    reasoning_depth: float = 0.5
    abstraction_level: float = 0.5
    causal_reasoning: float = 0.5
    simulation_capability: float = 0.5
    planning_capability: float = 0.5
    prediction_capability: float = 0.5
    transfer_learning: float = 0.5
    explanation_capability: float = 0.5
    metacognition_level: float = 0.5
    curiosity_profile: float = 0.5
    uncertainty_management: float = 0.5
    learning_strategy: float = 0.5
    belief_revision_strategy: float = 0.5
    ontology_growth_strategy: float = 0.5
    executive_complexity: float = 0.5
    autonomy_level: float = 0.5
    ethical_maturity: float = 0.5
    creativity_level: float = 0.5
    confidence_calibration: float = 0.5

    def to_dict(self) -> Dict[str, float]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> CognitiveCapabilityState:
        valid = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        return cls(**valid)

    def get_profile(self) -> List[dict]:
        return [
            {"name": "Reasoning", "key": "reasoning_depth", "value": self.reasoning_depth},
            {"name": "Abstraction", "key": "abstraction_level", "value": self.abstraction_level},
            {"name": "Causal Reasoning", "key": "causal_reasoning", "value": self.causal_reasoning},
            {"name": "Simulation", "key": "simulation_capability", "value": self.simulation_capability},
            {"name": "Planning", "key": "planning_capability", "value": self.planning_capability},
            {"name": "Prediction", "key": "prediction_capability", "value": self.prediction_capability},
            {"name": "Transfer Learning", "key": "transfer_learning", "value": self.transfer_learning},
            {"name": "Explanation", "key": "explanation_capability", "value": self.explanation_capability},
            {"name": "Metacognition", "key": "metacognition_level", "value": self.metacognition_level},
            {"name": "Curiosity", "key": "curiosity_profile", "value": self.curiosity_profile},
            {"name": "Uncertainty Management", "key": "uncertainty_management", "value": self.uncertainty_management},
            {"name": "Learning Strategy", "key": "learning_strategy", "value": self.learning_strategy},
            {"name": "Belief Revision", "key": "belief_revision_strategy", "value": self.belief_revision_strategy},
            {"name": "Ontology Growth", "key": "ontology_growth_strategy", "value": self.ontology_growth_strategy},
            {"name": "Executive Complexity", "key": "executive_complexity", "value": self.executive_complexity},
            {"name": "Autonomy", "key": "autonomy_level", "value": self.autonomy_level},
            {"name": "Ethical Maturity", "key": "ethical_maturity", "value": self.ethical_maturity},
            {"name": "Creativity", "key": "creativity_level", "value": self.creativity_level},
            {"name": "Confidence Calibration", "key": "confidence_calibration", "value": self.confidence_calibration},
        ]

    def summarize_dashboard(self) -> List[dict]:
        items = [
            ("Reasoning", self.reasoning_depth),
            ("Simulation", self.simulation_capability),
            ("Planning", self.planning_capability),
            ("Prediction", self.prediction_capability),
            ("Metacognition", self.metacognition_level),
            ("Curiosity", self.curiosity_profile),
            ("Transfer Learning", self.transfer_learning),
            ("Explanation", self.explanation_capability),
            ("Creativity", self.creativity_level),
            ("Autonomy", self.autonomy_level),
            ("Ethical Maturity", self.ethical_maturity),
        ]
        return [{"name": n, "value": round(v, 4)} for n, v in items]


@dataclass
class KnowledgeCoverage:
    coverage_pct: float = 0.0
    domain_count: int = 0
    concept_count: int = 0
    document_count: int = 0
    experience_count: int = 0
    missing_domains: List[str] = field(default_factory=list)
    domains: Dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class CapabilityHistoryEntry:
    timestamp: float = 0.0
    capabilities: Dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"timestamp": self.timestamp, "capabilities": self.capabilities}


COGNITIVE_MATURITY_MAP: Dict[str, CognitiveCapabilityState] = {
    "empty": CognitiveCapabilityState(
        reasoning_depth=0.15, abstraction_level=0.1, causal_reasoning=0.1,
        simulation_capability=0.05, planning_capability=0.05, prediction_capability=0.1,
        transfer_learning=0.05, explanation_capability=0.05, metacognition_level=0.05,
        curiosity_profile=0.8, uncertainty_management=0.1, learning_strategy=0.1,
        belief_revision_strategy=0.1, ontology_growth_strategy=0.05, executive_complexity=0.1,
        autonomy_level=0.1, ethical_maturity=0.05, creativity_level=0.3,
        confidence_calibration=0.1,
    ),
    "foundation": CognitiveCapabilityState(
        reasoning_depth=0.4, abstraction_level=0.35, causal_reasoning=0.3,
        simulation_capability=0.25, planning_capability=0.3, prediction_capability=0.35,
        transfer_learning=0.2, explanation_capability=0.25, metacognition_level=0.2,
        curiosity_profile=0.7, uncertainty_management=0.3, learning_strategy=0.3,
        belief_revision_strategy=0.3, ontology_growth_strategy=0.2, executive_complexity=0.3,
        autonomy_level=0.3, ethical_maturity=0.2, creativity_level=0.4,
        confidence_calibration=0.35,
    ),
    "scholar": CognitiveCapabilityState(
        reasoning_depth=0.65, abstraction_level=0.6, causal_reasoning=0.55,
        simulation_capability=0.5, planning_capability=0.55, prediction_capability=0.6,
        transfer_learning=0.4, explanation_capability=0.5, metacognition_level=0.5,
        curiosity_profile=0.65, uncertainty_management=0.5, learning_strategy=0.55,
        belief_revision_strategy=0.55, ontology_growth_strategy=0.5, executive_complexity=0.55,
        autonomy_level=0.55, ethical_maturity=0.4, creativity_level=0.5,
        confidence_calibration=0.55,
    ),
    "domain_expert": CognitiveCapabilityState(
        reasoning_depth=0.85, abstraction_level=0.8, causal_reasoning=0.85,
        simulation_capability=0.82, planning_capability=0.8, prediction_capability=0.82,
        transfer_learning=0.6, explanation_capability=0.8, metacognition_level=0.75,
        curiosity_profile=0.6, uncertainty_management=0.8, learning_strategy=0.8,
        belief_revision_strategy=0.8, ontology_growth_strategy=0.75, executive_complexity=0.8,
        autonomy_level=0.75, ethical_maturity=0.65, creativity_level=0.6,
        confidence_calibration=0.8,
    ),
    "enterprise": CognitiveCapabilityState(
        reasoning_depth=0.92, abstraction_level=0.88, causal_reasoning=0.9,
        simulation_capability=0.9, planning_capability=0.95, prediction_capability=0.88,
        transfer_learning=0.7, explanation_capability=0.85, metacognition_level=0.85,
        curiosity_profile=0.55, uncertainty_management=0.88, learning_strategy=0.85,
        belief_revision_strategy=0.88, ontology_growth_strategy=0.85, executive_complexity=0.9,
        autonomy_level=0.9, ethical_maturity=0.8, creativity_level=0.65,
        confidence_calibration=0.88,
    ),
}

SNAPSHOT_MATURITY_MAP: Dict[str, str] = {
    "New Birth": "empty",
    "Learning": "foundation",
    "Expert": "scholar",
    "Enterprise": "enterprise",
    "Continue": "domain_expert",
}
