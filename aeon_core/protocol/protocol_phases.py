from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class Phase1Output:
    tokens: list[str]
    entities: list[dict]
    structure: dict
    language: str


@dataclass
class Phase2Output:
    raw_objects: list[dict]


@dataclass
class Phase3Output:
    approved: bool
    warnings: list[str]
    action: str


@dataclass
class Phase4Output:
    stored: list[str]
    graph_updated: bool


@dataclass
class Phase5Output:
    deductions: list[dict]
    candidates: list[str]


@dataclass
class Phase6Output:
    merged_count: int
    decayed_count: int


@dataclass
class Phase7Output:
    confidence: float
    knowledge_level: str
    conflicts: list[dict]
    gaps: list[str]


@dataclass
class Phase8Output:
    identity_updated: bool
    delta: dict


@dataclass
class Phase9Output:
    average_confidence: float
    state_snapshot: dict


@dataclass
class Phase10Output:
    evolution_events: int
    growth_rate: float
    regression_rate: float
    learning_efficiency: float
    trajectory: dict


@dataclass
class Phase11Output:
    counterfactual_count: int
    alternative_scenarios: int


@dataclass
class Phase12Output:
    action_count: int
    completed_count: int
    failed_count: int
    avg_prediction_error: float
    calibration_bias: float
    calibration_error: float


@dataclass
class Phase13Output:
    observations_count: int
    model_accuracy: float
    avg_prediction_error: float
    model_validated: bool


@dataclass
class Phase14Output:
    curiosity: float
    uncertainty: float
    novelty: float
    utility: float
    risk: float
    stability: float
    priority_goal: str


@dataclass
class Phase15Output:
    current_focus: str
    active_concepts: int
    attention_state: str
    conflicts_resolved: int


@dataclass
class Phase16Output:
    capabilities_count: int
    limitations_count: int
    failure_patterns_count: int
    reliable_domains: list


@dataclass
class Phase17Output:
    uncertainty_level: float
    cognitive_load: float
    risk_state: float
    caution_mode: bool
    exploration_mode: bool


@dataclass
class Phase18Output:
    agents_known: int
    interactions_total: int


@dataclass
class Phase19Output:
    total_representations: int
    patterns_count: int
    causal_links_count: int


@dataclass
class Phase20Output:
    total_events: int
    high_impact_events: int
    learning_events: int
    error_events: int


@dataclass
class Phase21Output:
    memory_total: int
    memory_semantic: int
    memory_episodic: int
    memory_procedural: int
    memory_causal: int
    memory_self: int


@dataclass
class Phase22Output:
    errors_total: int
    errors_unresolved: int
    errors_high_impact: int
    most_frequent_error: str


@dataclass
class Phase23Output:
    fitness_overall: float
    fitness_knowledge: float
    fitness_prediction: float
    fitness_adaptation: float


@dataclass
class Phase24Output:
    learning_rate: float
    improvement_trend: float
    model_updates: int
    strategy_updates: int


@dataclass
class Phase25Output:
    virtual_actions: int
    virtual_objects: int


@dataclass
class Phase26Output:
    motivation_goals: int
    motivation_top_score: float
    motivation_top_goal: str


@dataclass
class Phase27Output:
    identity_events: int
    identity_high_impact: int


@dataclass
class Phase28Output:
    benchmark_evaluations: int
    benchmark_overall: float


@dataclass
class Phase29Output:
    adaptation_count: int
    adaptation_type: str


@dataclass
class Phase30Output:
    cognitive_loop_complete: bool
    cycle_time: float


@dataclass
class PhaseResults:
    phase1: Optional[Phase1Output] = None
    phase2: Optional[Phase2Output] = None
    phase3: Optional[Phase3Output] = None
    phase4: Optional[Phase4Output] = None
    phase5: Optional[Phase5Output] = None
    phase6: Optional[Phase6Output] = None
    phase7: Optional[Phase7Output] = None
    phase8: Optional[Phase8Output] = None
    phase9: Optional[Phase9Output] = None
    phase10: Optional[Phase10Output] = None
    phase11: Optional[Phase11Output] = None
    phase12: Optional[Phase12Output] = None
    phase13: Optional[Phase13Output] = None
    phase14: Optional[Phase14Output] = None
    phase15: Optional[Phase15Output] = None
    phase16: Optional[Phase16Output] = None
    phase17: Optional[Phase17Output] = None
    phase18: Optional[Phase18Output] = None
    phase19: Optional[Phase19Output] = None
    phase20: Optional[Phase20Output] = None
    phase21: Optional[Phase21Output] = None
    phase22: Optional[Phase22Output] = None
    phase23: Optional[Phase23Output] = None
    phase24: Optional[Phase24Output] = None
    phase25: Optional[Phase25Output] = None
    phase26: Optional[Phase26Output] = None
    phase27: Optional[Phase27Output] = None
    phase28: Optional[Phase28Output] = None
    phase29: Optional[Phase29Output] = None
    phase30: Optional[Phase30Output] = None

    def to_dict(self) -> dict:
        return {f"phase{i+1}": vars(getattr(self, f"phase{i+1}")) for i in range(30) if getattr(self, f"phase{i+1}")}
