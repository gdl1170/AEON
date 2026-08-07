from __future__ import annotations
import time
from dataclasses import dataclass, field


@dataclass
class CognitiveState:
    timestamp: float = field(default_factory=time.time)
    cycle: int = 0

    object_count: int = 0
    relation_count: int = 0
    total_experiences: int = 0

    working_memory_usage: float = 0.0
    semantic_memory_usage: float = 0.0
    episodic_memory_usage: float = 0.0

    average_confidence: float = 0.5
    average_importance: float = 0.5

    autonomy_level: float = 0.1
    curiosity_score: float = 0.5
    identity_stability: float = 1.0
    knowledge_growth: float = 0.0

    stress: float = 0.0
    coherence: float = 1.0
    complexity: float = 0.0

    sleep_phase: str = "ACTIVE"
    error_rate: float = 0.0
    change_rate: float = 0.0

    active_objects: int = 0
    attention_focus: list[str] = field(default_factory=list)

    executive_current_focus: str = ""
    executive_running_process: str = ""
    executive_resource_budget: float = 1.0
    executive_policy_active: str = "balanced"
    executive_decisions_count: int = 0
    executive_queued_processes: list[str] = field(default_factory=list)

    documents_processed: int = 0
    concepts_created: int = 0
    concepts_pending: int = 0
    validation_queue: int = 0
    knowledge_gaps_count: int = 0
    source_reliability_avg: float = 0.0
    sources_total: int = 0
    sources_consolidated: int = 0

    awareness_total_objects: int = 0
    awareness_consolidated: int = 0
    awareness_validated: int = 0
    awareness_domains: int = 0
    awareness_avg_confidence: float = 0.5
    awareness_self_stability: float = 1.0
    awareness_last_query: str = ""

    beliefs_total: int = 0
    beliefs_hypotheses: int = 0
    beliefs_supported: int = 0
    beliefs_rejected: int = 0
    understanding_avg_level: float = 0.0
    understanding_explained_count: int = 0
    understanding_gaps_count: int = 0
    understanding_evaluated_count: int = 0

    simulation_scenarios_total: int = 0
    simulation_confidence: float = 0.5
    simulation_prediction_accuracy: float = 0.0
    simulation_causal_relations: int = 0
    simulation_last_result: str = ""

    evo_total_events: int = 0
    evo_growth_rate: float = 0.0
    evo_regression_rate: float = 0.0
    evo_stability: float = 1.0
    evo_learning_efficiency: float = 0.0
    action_total: int = 0
    action_completed: int = 0
    action_failed: int = 0
    action_blocked: int = 0
    action_avg_prediction_error: float = 0.0
    calibration_error: float = 0.0
    calibration_bias: float = 0.0
    counterfactual_total: int = 0

    reality_observations: int = 0
    reality_model_accuracy: float = 0.5
    reality_avg_error: float = 0.0

    drive_curiosity: float = 0.5
    drive_uncertainty: float = 0.0
    drive_novelty: float = 0.0
    drive_utility: float = 0.5
    drive_risk: float = 0.0
    drive_stability: float = 1.0
    drive_goal_relevance: float = 0.0

    gw_current_focus: str = ""
    gw_active_concepts: int = 0
    gw_attention_state: str = "idle"

    sm_capabilities: int = 0
    sm_limitations: int = 0
    sm_failure_patterns: int = 0
    sm_learning_rate: float = 0.5

    ar_uncertainty_level: float = 0.0
    ar_cognitive_load: float = 0.0
    ar_risk_state: float = 0.0
    ar_caution_mode: bool = False
    ar_exploration_mode: bool = False

    sc_agents_known: int = 0
    sc_total_interactions: int = 0

    cl_representations: int = 0
    cl_patterns: int = 0
    cl_causal_links: int = 0

    am_events: int = 0
    am_high_impact_events: int = 0

    multi_memory_total: int = 0
    multi_semantic: int = 0
    multi_episodic: int = 0
    multi_procedural: int = 0
    multi_causal_count: int = 0
    multi_self_count: int = 0

    errors_total: int = 0
    errors_unresolved: int = 0
    errors_high_impact: int = 0

    fitness_knowledge: float = 0.5
    fitness_belief: float = 0.5
    fitness_understanding: float = 0.5
    fitness_prediction: float = 0.5
    fitness_adaptation: float = 0.5
    fitness_identity: float = 1.0
    fitness_learning: float = 0.5
    fitness_overall: float = 0.5

    learning_events: int = 0
    learning_rate: float = 0.0
    learning_model_updates: int = 0
    learning_strategy_updates: int = 0
    learning_improvement_trend: float = 0.0

    virtual_actions: int = 0
    virtual_objects: int = 0

    motivation_goals: int = 0
    motivation_top_score: float = 0.0

    identity_evolution_events: int = 0
    identity_high_impact_changes: int = 0

    benchmark_evaluations: int = 0
    benchmark_overall: float = 0.0

    def update(self, **kwargs):
        for key, value in kwargs.items():
            if hasattr(self, key):
                setattr(self, key, value)
        self.timestamp = time.time()
        self.cycle += 1

    def clone(self) -> CognitiveState:
        return CognitiveState(
            timestamp=self.timestamp,
            cycle=self.cycle,
            object_count=self.object_count,
            relation_count=self.relation_count,
            total_experiences=self.total_experiences,
            working_memory_usage=self.working_memory_usage,
            semantic_memory_usage=self.semantic_memory_usage,
            episodic_memory_usage=self.episodic_memory_usage,
            average_confidence=self.average_confidence,
            average_importance=self.average_importance,
            autonomy_level=self.autonomy_level,
            curiosity_score=self.curiosity_score,
            identity_stability=self.identity_stability,
            knowledge_growth=self.knowledge_growth,
            stress=self.stress,
            coherence=self.coherence,
            complexity=self.complexity,
            sleep_phase=self.sleep_phase,
            error_rate=self.error_rate,
            change_rate=self.change_rate,
            active_objects=self.active_objects,
            attention_focus=list(self.attention_focus),
            executive_current_focus=self.executive_current_focus,
            executive_running_process=self.executive_running_process,
            executive_resource_budget=self.executive_resource_budget,
            executive_policy_active=self.executive_policy_active,
            executive_decisions_count=self.executive_decisions_count,
            executive_queued_processes=list(self.executive_queued_processes),
            documents_processed=self.documents_processed,
            concepts_created=self.concepts_created,
            concepts_pending=self.concepts_pending,
            validation_queue=self.validation_queue,
            knowledge_gaps_count=self.knowledge_gaps_count,
            source_reliability_avg=self.source_reliability_avg,
            sources_total=self.sources_total,
            sources_consolidated=self.sources_consolidated,
            awareness_total_objects=self.awareness_total_objects,
            awareness_consolidated=self.awareness_consolidated,
            awareness_validated=self.awareness_validated,
            awareness_domains=self.awareness_domains,
            awareness_avg_confidence=self.awareness_avg_confidence,
            awareness_self_stability=self.awareness_self_stability,
            awareness_last_query=self.awareness_last_query,
            beliefs_total=self.beliefs_total,
            beliefs_hypotheses=self.beliefs_hypotheses,
            beliefs_supported=self.beliefs_supported,
            beliefs_rejected=self.beliefs_rejected,
            understanding_avg_level=self.understanding_avg_level,
            understanding_explained_count=self.understanding_explained_count,
            understanding_gaps_count=self.understanding_gaps_count,
            understanding_evaluated_count=self.understanding_evaluated_count,
            simulation_scenarios_total=self.simulation_scenarios_total,
            simulation_confidence=self.simulation_confidence,
            simulation_prediction_accuracy=self.simulation_prediction_accuracy,
            simulation_causal_relations=self.simulation_causal_relations,
            simulation_last_result=self.simulation_last_result,
            evo_total_events=self.evo_total_events,
            evo_growth_rate=self.evo_growth_rate,
            evo_regression_rate=self.evo_regression_rate,
            evo_stability=self.evo_stability,
            evo_learning_efficiency=self.evo_learning_efficiency,
            action_total=self.action_total,
            action_completed=self.action_completed,
            action_failed=self.action_failed,
            action_blocked=self.action_blocked,
            action_avg_prediction_error=self.action_avg_prediction_error,
            calibration_error=self.calibration_error,
            calibration_bias=self.calibration_bias,
            counterfactual_total=self.counterfactual_total,
            reality_observations=self.reality_observations,
            reality_model_accuracy=self.reality_model_accuracy,
            reality_avg_error=self.reality_avg_error,
            drive_curiosity=self.drive_curiosity,
            drive_uncertainty=self.drive_uncertainty,
            drive_novelty=self.drive_novelty,
            drive_utility=self.drive_utility,
            drive_risk=self.drive_risk,
            drive_stability=self.drive_stability,
            drive_goal_relevance=self.drive_goal_relevance,
            gw_current_focus=self.gw_current_focus,
            gw_active_concepts=self.gw_active_concepts,
            gw_attention_state=self.gw_attention_state,
            sm_capabilities=self.sm_capabilities,
            sm_limitations=self.sm_limitations,
            sm_failure_patterns=self.sm_failure_patterns,
            sm_learning_rate=self.sm_learning_rate,
            ar_uncertainty_level=self.ar_uncertainty_level,
            ar_cognitive_load=self.ar_cognitive_load,
            ar_risk_state=self.ar_risk_state,
            ar_caution_mode=self.ar_caution_mode,
            ar_exploration_mode=self.ar_exploration_mode,
            sc_agents_known=self.sc_agents_known,
            sc_total_interactions=self.sc_total_interactions,
            cl_representations=self.cl_representations,
            cl_patterns=self.cl_patterns,
            cl_causal_links=self.cl_causal_links,
            am_events=self.am_events,
            am_high_impact_events=self.am_high_impact_events,
            multi_memory_total=self.multi_memory_total,
            multi_semantic=self.multi_semantic,
            multi_episodic=self.multi_episodic,
            multi_procedural=self.multi_procedural,
            multi_causal_count=self.multi_causal_count,
            multi_self_count=self.multi_self_count,
            errors_total=self.errors_total,
            errors_unresolved=self.errors_unresolved,
            errors_high_impact=self.errors_high_impact,
            fitness_knowledge=self.fitness_knowledge,
            fitness_belief=self.fitness_belief,
            fitness_understanding=self.fitness_understanding,
            fitness_prediction=self.fitness_prediction,
            fitness_adaptation=self.fitness_adaptation,
            fitness_identity=self.fitness_identity,
            fitness_learning=self.fitness_learning,
            fitness_overall=self.fitness_overall,
            learning_events=self.learning_events,
            learning_rate=self.learning_rate,
            learning_model_updates=self.learning_model_updates,
            learning_strategy_updates=self.learning_strategy_updates,
            learning_improvement_trend=self.learning_improvement_trend,
            virtual_actions=self.virtual_actions,
            virtual_objects=self.virtual_objects,
            motivation_goals=self.motivation_goals,
            motivation_top_score=self.motivation_top_score,
            identity_evolution_events=self.identity_evolution_events,
            identity_high_impact_changes=self.identity_high_impact_changes,
            benchmark_evaluations=self.benchmark_evaluations,
            benchmark_overall=self.benchmark_overall,
        )

    def to_dict(self) -> dict:
        return {
            "timestamp": self.timestamp,
            "cycle": self.cycle,
            "object_count": self.object_count,
            "relation_count": self.relation_count,
            "total_experiences": self.total_experiences,
            "working_memory_usage": self.working_memory_usage,
            "semantic_memory_usage": self.semantic_memory_usage,
            "episodic_memory_usage": self.episodic_memory_usage,
            "average_confidence": self.average_confidence,
            "average_importance": self.average_importance,
            "autonomy_level": self.autonomy_level,
            "curiosity_score": self.curiosity_score,
            "identity_stability": self.identity_stability,
            "knowledge_growth": self.knowledge_growth,
            "stress": self.stress,
            "coherence": self.coherence,
            "complexity": self.complexity,
            "sleep_phase": self.sleep_phase,
            "error_rate": self.error_rate,
            "change_rate": self.change_rate,
            "active_objects": self.active_objects,
            "attention_focus": list(self.attention_focus),
            "executive_current_focus": self.executive_current_focus,
            "executive_running_process": self.executive_running_process,
            "executive_resource_budget": self.executive_resource_budget,
            "executive_policy_active": self.executive_policy_active,
            "executive_decisions_count": self.executive_decisions_count,
            "executive_queued_processes": list(self.executive_queued_processes),
            "documents_processed": self.documents_processed,
            "concepts_created": self.concepts_created,
            "concepts_pending": self.concepts_pending,
            "validation_queue": self.validation_queue,
            "knowledge_gaps_count": self.knowledge_gaps_count,
            "source_reliability_avg": self.source_reliability_avg,
            "sources_total": self.sources_total,
            "sources_consolidated": self.sources_consolidated,
            "awareness_total_objects": self.awareness_total_objects,
            "awareness_consolidated": self.awareness_consolidated,
            "awareness_validated": self.awareness_validated,
            "awareness_domains": self.awareness_domains,
            "awareness_avg_confidence": self.awareness_avg_confidence,
            "awareness_self_stability": self.awareness_self_stability,
            "awareness_last_query": self.awareness_last_query,
            "beliefs_total": self.beliefs_total,
            "beliefs_hypotheses": self.beliefs_hypotheses,
            "beliefs_supported": self.beliefs_supported,
            "beliefs_rejected": self.beliefs_rejected,
            "understanding_avg_level": self.understanding_avg_level,
            "understanding_explained_count": self.understanding_explained_count,
            "understanding_gaps_count": self.understanding_gaps_count,
            "understanding_evaluated_count": self.understanding_evaluated_count,
            "simulation_scenarios_total": self.simulation_scenarios_total,
            "simulation_confidence": self.simulation_confidence,
            "simulation_prediction_accuracy": self.simulation_prediction_accuracy,
            "simulation_causal_relations": self.simulation_causal_relations,
            "simulation_last_result": self.simulation_last_result,
            "evo_total_events": self.evo_total_events,
            "evo_growth_rate": self.evo_growth_rate,
            "evo_regression_rate": self.evo_regression_rate,
            "evo_stability": self.evo_stability,
            "evo_learning_efficiency": self.evo_learning_efficiency,
            "action_total": self.action_total,
            "action_completed": self.action_completed,
            "action_failed": self.action_failed,
            "action_blocked": self.action_blocked,
            "action_avg_prediction_error": self.action_avg_prediction_error,
            "calibration_error": self.calibration_error,
            "calibration_bias": self.calibration_bias,
            "counterfactual_total": self.counterfactual_total,
            "reality_observations": self.reality_observations,
            "reality_model_accuracy": self.reality_model_accuracy,
            "reality_avg_error": self.reality_avg_error,
            "drive_curiosity": self.drive_curiosity,
            "drive_uncertainty": self.drive_uncertainty,
            "drive_novelty": self.drive_novelty,
            "drive_utility": self.drive_utility,
            "drive_risk": self.drive_risk,
            "drive_stability": self.drive_stability,
            "drive_goal_relevance": self.drive_goal_relevance,
            "gw_current_focus": self.gw_current_focus,
            "gw_active_concepts": self.gw_active_concepts,
            "gw_attention_state": self.gw_attention_state,
            "sm_capabilities": self.sm_capabilities,
            "sm_limitations": self.sm_limitations,
            "sm_failure_patterns": self.sm_failure_patterns,
            "sm_learning_rate": self.sm_learning_rate,
            "ar_uncertainty_level": self.ar_uncertainty_level,
            "ar_cognitive_load": self.ar_cognitive_load,
            "ar_risk_state": self.ar_risk_state,
            "ar_caution_mode": self.ar_caution_mode,
            "ar_exploration_mode": self.ar_exploration_mode,
            "sc_agents_known": self.sc_agents_known,
            "sc_total_interactions": self.sc_total_interactions,
            "cl_representations": self.cl_representations,
            "cl_patterns": self.cl_patterns,
            "cl_causal_links": self.cl_causal_links,
            "am_events": self.am_events,
            "am_high_impact_events": self.am_high_impact_events,
            "multi_memory_total": self.multi_memory_total,
            "multi_semantic": self.multi_semantic,
            "multi_episodic": self.multi_episodic,
            "multi_procedural": self.multi_procedural,
            "multi_causal_count": self.multi_causal_count,
            "multi_self_count": self.multi_self_count,
            "errors_total": self.errors_total,
            "errors_unresolved": self.errors_unresolved,
            "errors_high_impact": self.errors_high_impact,
            "fitness_knowledge": self.fitness_knowledge,
            "fitness_belief": self.fitness_belief,
            "fitness_understanding": self.fitness_understanding,
            "fitness_prediction": self.fitness_prediction,
            "fitness_adaptation": self.fitness_adaptation,
            "fitness_identity": self.fitness_identity,
            "fitness_learning": self.fitness_learning,
            "fitness_overall": self.fitness_overall,
            "learning_events": self.learning_events,
            "learning_rate": self.learning_rate,
            "learning_model_updates": self.learning_model_updates,
            "learning_strategy_updates": self.learning_strategy_updates,
            "learning_improvement_trend": self.learning_improvement_trend,
            "virtual_actions": self.virtual_actions,
            "virtual_objects": self.virtual_objects,
            "motivation_goals": self.motivation_goals,
            "motivation_top_score": self.motivation_top_score,
            "identity_evolution_events": self.identity_evolution_events,
            "identity_high_impact_changes": self.identity_high_impact_changes,
            "benchmark_evaluations": self.benchmark_evaluations,
            "benchmark_overall": self.benchmark_overall,
        }

    @classmethod
    def from_dict(cls, data: dict) -> CognitiveState:
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})
