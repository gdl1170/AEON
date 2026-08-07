from __future__ import annotations
import time
import uuid
from enum import Enum
from dataclasses import dataclass, field
from typing import Optional


class EventType(Enum):
    PROCESS_SCHEDULED = "process_scheduled"
    PROCESS_INTERRUPTED = "process_interrupted"
    PROCESS_COMPLETED = "process_completed"
    ATTENTION_CHANGED = "attention_changed"
    FOCUS_CHANGED = "focus_changed"
    BUDGET_EXCEEDED = "budget_exceeded"
    PRIORITY_CHANGED = "priority_changed"
    EXECUTIVE_DECISION_GENERATED = "executive_decision_generated"
    EXECUTIVE_POLICY_CHANGED = "executive_policy_changed"
    TASK_QUEUED = "task_queued"
    TASK_CANCELLED = "task_cancelled"
    EXPERIENCE_PROCESSED = "experience_processed"
    SLEEP_PHASE_CHANGED = "sleep_phase_changed"
    GOAL_ACHIEVED = "goal_achieved"
    GOAL_ADDED = "goal_added"

    SOURCE_REGISTERED = "source_registered"
    DOCUMENT_PARSED = "document_parsed"
    FRAGMENT_CREATED = "fragment_created"
    CONCEPT_CANDIDATE_GENERATED = "concept_candidate_generated"
    KNOWLEDGE_VALIDATED = "knowledge_validated"
    KNOWLEDGE_REJECTED = "knowledge_rejected"
    ONTOLOGY_EXTENDED = "ontology_extended"
    KNOWLEDGE_CONSOLIDATED = "knowledge_consolidated"
    SOURCE_CONFIDENCE_UPDATED = "source_confidence_updated"

    KNOWLEDGE_STATE_UPDATED = "knowledge_state_updated"
    KNOWLEDGE_QUERIED = "knowledge_queried"
    KNOWLEDGE_GAP_DETECTED = "knowledge_gap_detected"
    KNOWLEDGE_CONFIDENCE_CHANGED = "knowledge_confidence_changed"
    SELF_KNOWLEDGE_UPDATED = "self_knowledge_updated"
    DOMAIN_DISCOVERED = "domain_discovered"

    BELIEF_CREATED = "belief_created"
    BELIEF_UPDATED = "belief_updated"
    BELIEF_REJECTED = "belief_rejected"
    BELIEF_PROMOTED = "belief_promoted"
    HYPOTHESIS_GENERATED = "hypothesis_generated"
    UNDERSTANDING_EVALUATED = "understanding_evaluated"
    UNDERSTANDING_IMPROVED = "understanding_improved"
    UNDERSTANDING_GAP_DETECTED = "understanding_gap_detected"

    WORLD_MODEL_UPDATED = "world_model_updated"
    SIMULATION_CREATED = "simulation_created"
    SIMULATION_COMPLETED = "simulation_completed"
    PREDICTION_GENERATED = "prediction_generated"
    PREDICTION_VALIDATED = "prediction_validated"
    PREDICTION_FAILED = "prediction_failed"
    CAUSAL_RELATION_CREATED = "causal_relation_created"
    CAUSAL_RELATION_REVISED = "causal_relation_revised"

    EVOLUTION_TRANSITION_RECORDED = "evolution_transition_recorded"
    EVOLUTION_GROWTH_DETECTED = "evolution_growth_detected"
    EVOLUTION_REGRESSION_DETECTED = "evolution_regression_detected"
    COUNTERFACTUAL_GENERATED = "counterfactual_generated"
    COUNTERFACTUAL_EVALUATED = "counterfactual_evaluated"
    ACTION_PLANNED = "action_planned"
    ACTION_EXECUTED = "action_executed"
    ACTION_COMPLETED = "action_completed"
    ACTION_FAILED = "action_failed"
    OBSERVATION_RECORDED = "observation_recorded"
    PREDICTION_ERROR_COMPUTED = "prediction_error_computed"
    CALIBRATION_UPDATED = "calibration_updated"
    OVERCONFIDENCE_DETECTED = "overconfidence_detected"
    UNDERCONFIDENCE_DETECTED = "underconfidence_detected"

    REALITY_OBSERVED = "reality_observed"
    REALITY_MEASURED = "reality_measured"
    PREDICTION_COMPARED = "prediction_compared"
    WORLD_MODEL_VALIDATED = "world_model_validated"

    DRIVE_EVALUATED = "drive_evaluated"
    GOAL_RANKED = "goal_ranked"
    EXPLORE_EXPLOIT_DECIDED = "explore_exploit_decided"

    GW_FOCUS_SELECTED = "gw_focus_selected"
    GW_CONFLICT_RESOLVED = "gw_conflict_resolved"
    GW_BROADCAST = "gw_broadcast"

    SM_UPDATED = "sm_updated"
    SM_LIMITATION_IDENTIFIED = "sm_limitation_identified"
    SM_FAILURE_PATTERN_RECORDED = "sm_failure_pattern_recorded"

    AR_EVALUATED = "ar_evaluated"
    AR_MODE_CHANGED = "ar_mode_changed"
    AR_VERIFICATION_TRIGGERED = "ar_verification_triggered"

    SC_AGENT_REGISTERED = "sc_agent_registered"
    SC_INTENTION_INFERRED = "sc_intention_inferred"
    SC_INTERACTION_RECORDED = "sc_interaction_recorded"

    CL_REPRESENTATION_CREATED = "cl_representation_created"
    CL_PATTERN_REGISTERED = "cl_pattern_registered"
    CL_CAUSAL_LINK_CREATED = "cl_causal_link_created"

    AM_EVENT_RECORDED = "am_event_recorded"
    AM_IDENTITY_CHANGE_RECORDED = "am_identity_change_recorded"
    AM_ERROR_RECORDED = "am_error_recorded"

    INFO_CURIOSITY_COMPUTED = "info_curiosity_computed"
    INFO_QUERY_SELECTED = "info_query_selected"

    EVO_PROPOSAL_CREATED = "evo_proposal_created"
    EVO_PROPOSAL_APPROVED = "evo_proposal_approved"
    EVO_PROPOSAL_REJECTED = "evo_proposal_rejected"
    EVO_PROPOSAL_IMPLEMENTED = "evo_proposal_implemented"
    EVO_IMPROVEMENT_MEASURED = "evo_improvement_measured"

    MULTI_MEMORY_STORED = "multi_memory_stored"
    MULTI_MEMORY_RETRIEVED = "multi_memory_retrieved"
    MULTI_MEMORY_FORGOTTEN = "multi_memory_forgotten"
    MULTI_MEMORY_CONSOLIDATED = "multi_memory_consolidated"

    ERROR_RECORDED = "error_recorded"
    ERROR_CLASSIFIED = "error_classified"
    ERROR_RESOLVED = "error_resolved"

    FITNESS_EVALUATED = "fitness_evaluated"
    FITNESS_IMPROVED = "fitness_improved"
    FITNESS_DEGRADED = "fitness_degraded"

    LEARNING_EVENT_RECORDED = "learning_event_recorded"
    MODEL_UPDATED = "model_updated"
    STRATEGY_UPDATED = "strategy_updated"
    BEHAVIOR_CHANGED = "behavior_changed"

    VIRTUAL_ACTION_EXECUTED = "virtual_action_executed"
    VIRTUAL_FEEDBACK_RECEIVED = "virtual_feedback_received"

    MOTIVATION_GOAL_ADDED = "motivation_goal_added"
    MOTIVATION_GOAL_RANKED = "motivation_goal_ranked"
    MOTIVATION_DECISION_MADE = "motivation_decision_made"

    IDENTITY_CHANGE_RECORDED = "identity_change_recorded"
    IDENTITY_TRANSFORMATION_DETECTED = "identity_transformation_detected"

    BENCHMARK_EVALUATED = "benchmark_evaluated"
    BENCHMARK_TREND_ANALYZED = "benchmark_trend_analyzed"


@dataclass
class CognitiveEvent:
    event_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    event_type: EventType = EventType.PROCESS_SCHEDULED
    timestamp: float = field(default_factory=time.time)
    source: str = ""
    data: dict = field(default_factory=dict)
    explanation: str = ""

    def to_dict(self) -> dict:
        return {
            "event_id": self.event_id,
            "event_type": self.event_type.value,
            "timestamp": self.timestamp,
            "source": self.source,
            "data": self.data,
            "explanation": self.explanation,
        }


class EventLog:

    def __init__(self):
        self.events: list[CognitiveEvent] = []
        self.max_events: int = 1000

    def record(self, event_type: EventType, source: str = "", data: dict = None, explanation: str = ""):
        event = CognitiveEvent(
            event_type=event_type,
            source=source,
            data=data or {},
            explanation=explanation,
        )
        self.events.append(event)
        if len(self.events) > self.max_events:
            self.events.pop(0)
        return event

    def recent(self, n: int = 10) -> list[CognitiveEvent]:
        return self.events[-n:]

    def by_type(self, event_type: EventType) -> list[CognitiveEvent]:
        return [e for e in self.events if e.event_type == event_type]

    def by_source(self, source: str) -> list[CognitiveEvent]:
        return [e for e in self.events if e.source == source]

    def clear(self):
        self.events.clear()

    def stats(self) -> dict:
        counts = {}
        for e in self.events:
            t = e.event_type.value
            counts[t] = counts.get(t, 0) + 1
        return {
            "total": len(self.events),
            "by_type": counts,
        }

    def to_dict(self) -> list[dict]:
        return [e.to_dict() for e in self.events[-100:]]
