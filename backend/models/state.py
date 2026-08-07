from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional

import numpy as np


@dataclass
class EvidenceItem:
    source_type: str
    content: str
    confidence: float
    reason: str
    source_name: str


@dataclass
class StructuredResponse:
    answer: str
    evidence: List[EvidenceItem]
    confidence_score: float
    doubt_reasons: List[str]
    knowledge_gaps: List[str]
    processing_path: str


@dataclass
class EvaluatorOutput:
    confidence: float
    doubt: float
    consistency: float
    verdict: str
    confidence_label: str
    doubt_explanation: str
    improvement_suggestion: str


@dataclass
class OutputQualityMetric:
    timestamp: float
    question_hash: str
    response_length: int
    confidence_score: float
    doubt_score: float
    num_neurons_activated: int
    num_sources_used: int
    user_satisfaction: Optional[float] = None
    hallucination_flag: bool = False
    response_time_ms: float = 0.0


@dataclass
class QuestionAnalysis:
    content: str
    novelty: float
    complexity: float
    intention: str
    tokens: List[str]
    embedding: np.ndarray
    timestamp: float

    @classmethod
    def from_text(cls, text: str, embedding: np.ndarray, novelty: float | None = None) -> QuestionAnalysis:
        words = text.lower().split()
        tokens = [w.strip(".,!?;:") for w in words if w.strip()]
        complexity = min(1.0, len(set(tokens)) / 50.0)
        if novelty is None:
            novelty = np.random.uniform(0.3, 0.7)
        intention = cls._detect_intention(text)
        return cls(
            content=text,
            novelty=novelty,
            complexity=complexity,
            intention=intention,
            tokens=tokens,
            embedding=embedding,
            timestamp=time.time(),
        )

    @staticmethod
    def _detect_intention(text: str) -> str:
        text_lower = text.lower()
        if any(w in text_lower for w in ["what", "who", "where", "when", "why", "how", "define", "explain"]):
            return "information"
        if any(w in text_lower for w in ["can you", "could you", "please", "would you"]):
            return "request"
        if any(w in text_lower for w in ["yes", "no", "maybe", "true", "false", "correct"]):
            return "confirmation"
        if any(w in text_lower for w in ["compare", "difference", "vs", "versus"]):
            return "comparison"
        return "general"


class AutonomyPhase(Enum):
    FORMATION = "formation"
    ASSISTED = "assisted"
    EVOLUTIONARY = "evolutionary"
    REFLECTIVE = "reflective"


class SleepMode(Enum):
    ACTIVE = "ACTIVE"
    LEARNING = "LEARNING"
    REFLECTION = "REFLECTION"
    CONSOLIDATION = "CONSOLIDATION"
    SLEEP = "SLEEP"


@dataclass
class ReasoningOutput:
    reasoning_type: str
    premises: List[str]
    conclusion: str
    confidence: float
    supporting_evidence: List[str]
    knowledge_gaps: List[str]


@dataclass
class SimulationResult:
    hypothesis: str
    predicted_outcome: str
    confidence: float
    estimated_impact: float
    risk_score: float
    alternative_outcomes: List[str]


@dataclass
class ProgressionVector:
    knowledge_growth: float
    problem_solving: float
    adaptation_rate: float
    efficiency: float
    strategy_creation: float
    timestamp: float = field(default_factory=time.time)

    def composite(self) -> float:
        return float(np.mean([
            self.knowledge_growth, self.problem_solving,
            self.adaptation_rate, self.efficiency, self.strategy_creation,
        ]))


@dataclass
class ProgressionVectorAdvanced:
    knowledge_growth: float
    problem_solving: float
    adaptation_rate: float
    efficiency: float
    strategy_creation: float
    identity_development: float = 0.1
    creativity: float = 0.1
    timestamp: float = field(default_factory=time.time)

    def composite(self) -> float:
        return float(np.mean([
            self.knowledge_growth, self.problem_solving,
            self.adaptation_rate, self.efficiency, self.strategy_creation,
            self.identity_development, self.creativity,
        ]))

    @classmethod
    def from_base(cls, base: ProgressionVector, identity_dev: float = 0.1,
                  creativity: float = 0.1) -> ProgressionVectorAdvanced:
        return cls(
            knowledge_growth=base.knowledge_growth,
            problem_solving=base.problem_solving,
            adaptation_rate=base.adaptation_rate,
            efficiency=base.efficiency,
            strategy_creation=base.strategy_creation,
            identity_development=identity_dev,
            creativity=creativity,
        )


@dataclass
class HistoricalRecord:
    timestamp: float
    event_type: str
    description: str
    module: str
    impact: float
    state_snapshot: Dict[str, Any]


@dataclass
class SelfState:
    capabilities: Dict[str, float] = field(default_factory=lambda: {
        "perception": 0.1, "reasoning": 0.1, "memory": 0.1,
        "learning": 0.1, "simulation": 0.0, "exploration": 0.0,
        "autonomy": 0.0,
    })
    identity_coherence: float = 0.5
    transformation_count: int = 0
    last_self_update: float = field(default_factory=time.time)


@dataclass
class GoalRecord:
    goal_id: str = ""
    goal_type: str = ""
    description: str = ""
    priority: float = 0.5
    progress: float = 0.0
    source: str = "external"
    created_at: float = field(default_factory=time.time)
    completed_at: Optional[float] = None


@dataclass
class WorldEntityState:
    entity_count: int = 0
    hypotheses_count: int = 0
    confirmed_hypotheses: int = 0
    event_count: int = 0
    last_update: float = field(default_factory=time.time)


@dataclass
class CuriosityState:
    curiosity_score: float = 0.3
    total_questions_generated: int = 0
    active_gaps: int = 0
    experiments_count: int = 0
    last_computation: float = field(default_factory=time.time)


@dataclass
class MotivationState:
    drives: Dict[str, float] = field(default_factory=lambda: {
        "knowledge_acquisition": 0.3, "error_reduction": 0.3,
        "efficiency_improvement": 0.2, "exploration": 0.2,
    })
    dominant_drive: str = "knowledge_acquisition"
    recent_decisions_count: int = 0
    last_update: float = field(default_factory=time.time)


@dataclass
class ReflectionOutput:
    timestamp: float = field(default_factory=time.time)
    cycle: int = 0
    error_trend: str = "stable"
    knowledge_state: str = "initial"
    improvements_count: int = 0
    insights_count: int = 0
    summary: str = ""


class KnowledgeStatus(Enum):
    OBSERVATION = "observation"
    HYPOTHESIS = "hypothesis"
    CONSOLIDATED = "consolidated"
    OBSOLETE = "obsolete"
    CONTRADICTION = "contradiction"


@dataclass
class TruthValue:
    probability: float = 0.5
    evidence: List[str] = field(default_factory=list)
    confirmations: int = 0
    refutations: int = 0
    last_updated: float = field(default_factory=time.time)

    @property
    def alpha(self) -> float:
        return float(self.confirmations) + 1.0

    @property
    def beta(self) -> float:
        return float(self.refutations) + 1.0

    @property
    def total_evidence_weighted(self) -> float:
        return self.alpha + self.beta - 2.0

    @property
    def uncertainty(self) -> float:
        t = self.alpha + self.beta
        if t <= 2.0:
            return 1.0
        return (self.alpha * self.beta) / (t * t * (t + 1.0))

    @property
    def mode(self) -> float:
        a, b = self.alpha, self.beta
        if a + b <= 2.0:
            return 0.5
        return (a - 1.0) / (a + b - 2.0)

    @property
    def mean(self) -> float:
        return self.alpha / (self.alpha + self.beta)

    def update(self, new_evidence: str, supports: bool, weight: float = 1.0) -> None:
        self.evidence.append(new_evidence)
        if supports:
            self.confirmations += weight
        else:
            self.refutations += weight
        self.probability = self.mode
        self.last_updated = time.time()


@dataclass
class TimeData:
    birth: float = field(default_factory=time.time)
    last_access: float = field(default_factory=time.time)
    decay_lambda: float = 0.01
    access_frequency: float = 0.0
    access_count: int = 0

    def record_access(self) -> None:
        now = time.time()
        delta = now - self.last_access
        self.access_frequency = (self.access_frequency * 0.9 + (1.0 / max(delta, 1)) * 0.1)
        self.access_count += 1
        self.last_access = now

    def value_at(self, t: float) -> float:
        elapsed = t - self.last_access
        decay = np.exp(-self.decay_lambda * elapsed)
        frequency_bonus = min(1.0, self.access_frequency * 10.0)
        return decay * (0.7 + 0.3 * frequency_bonus)


@dataclass
class Experience:
    event: str = ""
    context: str = ""
    decision: str = ""
    result: str = ""
    evaluation: float = 0.5
    timestamp: float = field(default_factory=time.time)
    experience_id: str = ""


@dataclass
class StrategyObject:
    description: str = ""
    scope: str = "general"
    success_history: List[float] = field(default_factory=list)
    cost: float = 0.1
    reliability: float = 0.5
    creation_time: float = field(default_factory=time.time)
    last_used: float = field(default_factory=time.time)
    use_count: int = 0

    def record_outcome(self, success: float) -> None:
        self.success_history.append(success)
        if len(self.success_history) > 50:
            self.success_history = self.success_history[-25:]
        self.reliability = float(np.mean(self.success_history)) if self.success_history else 0.5
        self.use_count += 1
        self.last_used = time.time()

    def expected_benefit(self) -> float:
        return self.reliability * (1.0 - self.cost)


@dataclass
class KnowledgeNode:
    id: str = ""
    content: str = ""
    status: KnowledgeStatus = KnowledgeStatus.OBSERVATION
    truth: TruthValue = field(default_factory=TruthValue)
    time_data: TimeData = field(default_factory=TimeData)
    sources: List[str] = field(default_factory=list)
    category: str = "uncategorized"
    parent_id: Optional[str] = None
    children_ids: List[str] = field(default_factory=list)


@dataclass
class CognitiveMaturity:
    maturity_score: float = 0.1
    knowledge_factor: float = 0.0
    experience_factor: float = 0.0
    autonomy_factor: float = 0.0
    stability_factor: float = 0.0
    reflection_factor: float = 0.0
    progression_factor: float = 0.0
    last_updated: float = field(default_factory=time.time)


@dataclass
class StabilityState:
    stability: float = 1.0
    recent_changes: int = 0
    coherence: float = 1.0
    last_modification: float = field(default_factory=time.time)


@dataclass
class CoherenceState:
    coherence: float = 1.0
    knowledge_consistency: float = 1.0
    identity_stability_factor: float = 1.0
    contradictions_unresolved: int = 0
    decision_coherence: float = 1.0
    last_updated: float = field(default_factory=time.time)


@dataclass
class CognitiveCycleState:
    alive: bool = True
    cycle_count: int = 0
    sleep_mode: SleepMode = SleepMode.ACTIVE
    uptime_seconds: float = 0.0
    total_internal_thoughts: int = 0
    total_broadcasts: int = 0
    total_connections_created: int = 0
    total_connections_pruned: int = 0
    last_cycle_duration_ms: float = 0.0
    workers_active: int = 0
    pending_messages: int = 0
    last_internal_thought: Optional[str] = None
    total_concepts_evolved: int = 0
    total_predictive_errors: int = 0


@dataclass
class Observation:
    id: str
    source: str
    timestamp: float
    data: str
    embedding: Any = None
    confidence: float = 0.5
    reliability: float = 0.5


@dataclass
class Hypothesis:
    id: str
    statement: str
    supporting_evidence: List[str] = field(default_factory=list)
    contradicting_evidence: List[str] = field(default_factory=list)
    confidence: float = 0.3
    status: str = "active"
    created_at: float = field(default_factory=time.time)
    last_tested: float = 0.0
    prediction_error: float = 0.0
    alternative_group: Optional[str] = None


@dataclass
class RealityState:
    total_observations: int = 0
    active_hypotheses: int = 0
    alignment_score: float = 0.7
    world_model_confidence: float = 0.5
    epistemic_index: float = 0.5
    concept_revisions: int = 0
    predictive_errors: float = 0.0
    stability_plasticity: float = 0.0
    last_alignment_time: float = 0.0
    confirmed_knowledge: int = 0
    uncertain_knowledge: int = 0
    rejected_models: int = 0


@dataclass
class AEONNeuralState:
    neurons: int = 0
    connections: int = 0
    activation_patterns: int = 0
    functional_networks: int = 0
    specializations: int = 0
    plasticity_level: float = 0.5
    global_coherence: float = 0.7
    mean_activation: float = 0.0
    last_substrate_update: float = 0.0


@dataclass
class ConceptFormationState:
    total_concepts: int = 0
    emergent_concepts: int = 0
    active_categories: int = 0
    abstractions_count: int = 0
    contradictions_resolved: int = 0
    last_formation_time: float = 0.0
    current_depth: float = 0.0
    language_labels_assigned: int = 0


@dataclass
class SystemState:
    alive: bool = True
    total_questions: int = 0
    total_answers: int = 0
    total_errors: float = 0.0
    average_confidence: float = 0.5
    average_doubt: float = 0.5
    change_rate: float = 0.0
    computational_budget: float = 1.0
    identity_stability: float = 1.0
    neuron_count: int = 0
    connection_count: int = 0
    last_evolution: float = field(default_factory=time.time)
    creation_time: float = field(default_factory=time.time)
    output_quality_history: List[OutputQualityMetric] = field(default_factory=list)
    autonomy_phase: AutonomyPhase = AutonomyPhase.FORMATION
    autonomy_level: float = 0.0
    exploration_level: float = 0.3
    progression: Optional[ProgressionVector] = None
    total_reasoning_ops: int = 0
    total_simulations: int = 0
    self_state: SelfState = field(default_factory=SelfState)
    goal_state: GoalRecord = field(default_factory=GoalRecord)
    world_state: WorldEntityState = field(default_factory=WorldEntityState)
    curiosity_state: CuriosityState = field(default_factory=CuriosityState)
    motivation_state: MotivationState = field(default_factory=MotivationState)
    reflection_output: ReflectionOutput = field(default_factory=ReflectionOutput)
    progression_advanced: Optional[ProgressionVectorAdvanced] = None
    autonomy_phase_reflective: bool = False
    cognitive_maturity: CognitiveMaturity = field(default_factory=CognitiveMaturity)
    stability: StabilityState = field(default_factory=StabilityState)
    coherence: CoherenceState = field(default_factory=CoherenceState)
    total_experiences: int = 0
    validated_knowledge_count: int = 0
    active_contradictions: int = 0
    knowledge_nodes: int = 0
    total_concepts_formed: int = 0
    concept_formation_state: Optional[ConceptFormationState] = None
    reality_state: RealityState = field(default_factory=RealityState)
    neural_substrate: AEONNeuralState = field(default_factory=AEONNeuralState)


@dataclass
class ConceptFormationState:
    total_concepts: int = 0
    emergent_concepts: int = 0
    active_categories: int = 0
    abstractions_count: int = 0
    contradictions_resolved: int = 0
    last_formation_time: float = 0.0
    current_depth: float = 0.0
    language_labels_assigned: int = 0


@dataclass
class Observation:
    id: str
    source: str
    timestamp: float
    data: str
    embedding: Any = None
    confidence: float = 0.5
    reliability: float = 0.5


@dataclass
class Hypothesis:
    id: str
    statement: str
    supporting_evidence: List[str] = field(default_factory=list)
    contradicting_evidence: List[str] = field(default_factory=list)
    confidence: float = 0.3
    status: str = "active"
    created_at: float = field(default_factory=time.time)
    last_tested: float = 0.0
    prediction_error: float = 0.0
    alternative_group: Optional[str] = None


@dataclass
class LanguageState:
    dictionary_size: int = 260
    grammar_rules: int = 38
    semantic_links: int = 58
    active_languages: List[str] = field(default_factory=lambda: ["it", "en"])
    language_confidence: Dict[str, float] = field(default_factory=lambda: {"it": 0.8, "en": 0.75})
    learned_terms: int = 0
    total_utterances_processed: int = 0
    total_words_learned: int = 0
    grammar_evolution_count: int = 0
    semantic_evolution_count: int = 0
    multilingual_mappings: int = 127
    composite_language_score: float = 0.7
    vocabulary_growth_rate: float = 0.0
    grammar_accuracy: float = 0.75
    semantic_coherence: float = 0.65
    current_language: str = "it"
    new_words_pending: int = 0
    last_learning_time: float = field(default_factory=time.time)

    def to_dict(self) -> Dict:
        return {
            "dictionary_size": self.dictionary_size,
            "grammar_rules": self.grammar_rules,
            "semantic_links": self.semantic_links,
            "active_languages": self.active_languages,
            "language_confidence": self.language_confidence,
            "learned_terms": self.learned_terms,
            "total_utterances_processed": self.total_utterances_processed,
            "total_words_learned": self.total_words_learned,
            "grammar_evolution_count": self.grammar_evolution_count,
            "semantic_evolution_count": self.semantic_evolution_count,
            "multilingual_mappings": self.multilingual_mappings,
            "composite_language_score": round(self.composite_language_score, 3),
            "vocabulary_growth_rate": round(self.vocabulary_growth_rate, 4),
            "grammar_accuracy": round(self.grammar_accuracy, 3),
            "semantic_coherence": round(self.semantic_coherence, 3),
            "current_language": self.current_language,
            "new_words_pending": self.new_words_pending,
        }


@dataclass
class RealityState:
    total_observations: int = 0
    active_hypotheses: int = 0
    alignment_score: float = 0.7
    world_model_confidence: float = 0.5
    epistemic_index: float = 0.5
    concept_revisions: int = 0
    predictive_errors: float = 0.0
    stability_plasticity: float = 0.0
    last_alignment_time: float = 0.0
    confirmed_knowledge: int = 0
    uncertain_knowledge: int = 0
    rejected_models: int = 0


@dataclass
@dataclass
class LanguageEvolutionState:
    languages: List[str] = field(default_factory=lambda: ["it", "en"])
    vocabulary_size: int = 0
    concept_count: int = 0
    semantic_graph: int = 0
    internal_symbols: int = 0
    language_growth: float = 0.0
    semantic_confidence: float = 0.5
    comprehension_score: float = 0.3
    meanings_evolved: int = 0
    multilingual_mappings: int = 0
    avg_compression: float = 0.0

    def to_dict(self) -> Dict:
        return {
            "languages": self.languages,
            "vocabulary_size": self.vocabulary_size,
            "concept_count": self.concept_count,
            "semantic_links": self.semantic_graph,
            "internal_symbols": self.internal_symbols,
            "language_growth": round(self.language_growth, 4),
            "semantic_confidence": round(self.semantic_confidence, 3),
            "comprehension": round(self.comprehension_score, 3),
            "meanings_evolved": self.meanings_evolved,
            "multilingual_mappings": self.multilingual_mappings,
            "compression_ratio": round(self.avg_compression, 3),
        }


@dataclass
class SourceInfo:
    name: str = ""
    source_type: str = ""
    reliability: float = 0.0
    relevance: float = 0.0
    excerpt: str = ""
    selection_reason: str = ""


@dataclass
class EvidenceDetail:
    origin: str = ""
    concepts: List[str] = field(default_factory=list)
    weight: float = 0.0
    reliability: float = 0.0
    source: str = ""


@dataclass
class ReasoningStep:
    step: int = 0
    rule: str = ""
    input: str = ""
    inference: str = ""
    confidence: float = 0.0


@dataclass
class KnowledgeUsed:
    num_concepts: int = 0
    num_relations: int = 0
    num_sources: int = 0
    num_documents: int = 0
    num_inferences: int = 0


@dataclass
class KnowledgeProduced:
    memory_updated: bool = False
    new_concepts: int = 0
    new_entities: int = 0


@dataclass
class KnowledgeEvolution:
    memory_changed: bool = False
    ontology_changed: bool = False
    world_model_changed: bool = False
    capabilities_changed: bool = False
    identity_changed: bool = False
    before: str = ""
    after: str = ""


@dataclass
class ContradictionEntry:
    statement_a: str = ""
    statement_b: str = ""
    embedding_similarity: float = 0.0
    confidence_delta: float = 0.0
    severity: str = "low"
    detected_at: float = field(default_factory=time.time)
    resolved: bool = False
    resolved_at: Optional[float] = None
    resolution_strategy: str = ""
    resolution_notes: str = ""


@dataclass
class KnowledgeState:
    status: str = ""
    label: str = ""
    description: str = ""


@dataclass
class CognitiveVersion:
    state_id: str = ""
    knowledge_version: str = ""
    ontology_version: str = ""
    memory_version: str = ""
    timestamp: float = 0.0


@dataclass
class CognitiveEvidenceReport:
    reliability: str = ""
    num_sources: int = 0
    num_evidence: int = 0
    num_concepts: int = 0
    num_relations: int = 0
    num_inferences: int = 0
    quality: float = 0.0
    coverage: float = 0.0
    uncertainty_areas: List[str] = field(default_factory=list)


@dataclass
class CognitiveKnowledgeState(str, Enum):
    OBSERVATION = "observation"
    HYPOTHESIS = "hypothesis"
    VALIDATED = "validated"
    REVISED = "revised"


@dataclass
class CognitiveResponse:
    response_id: str = ""
    question: str = ""
    answer: str = ""
    executive_summary: str = ""
    confidence_score: float = 0.0
    confidence_level: str = ""
    confidence_motivation: str = ""
    knowledge_state: Optional[KnowledgeState] = None
    sources: List[SourceInfo] = field(default_factory=list)
    evidence_details: List[EvidenceDetail] = field(default_factory=list)
    reasoning_steps: List[ReasoningStep] = field(default_factory=list)
    knowledge_used: Optional[KnowledgeUsed] = None
    knowledge_produced: Optional[KnowledgeProduced] = None
    knowledge_evolution: Optional[KnowledgeEvolution] = None
    missing_information: List[str] = field(default_factory=list)
    contradictions: List[ContradictionEntry] = field(default_factory=list)
    cognitive_version: Optional[CognitiveVersion] = None
    cer: Optional[CognitiveEvidenceReport] = None
    timestamp: float = 0.0
    knowledge_status: str = ""
    source_trace: List[str] = field(default_factory=list)
    reasoning_path: List[str] = field(default_factory=list)
    uncertainties: List[str] = field(default_factory=list)
    related_concepts: List[str] = field(default_factory=list)
    memory_impact: str = ""
