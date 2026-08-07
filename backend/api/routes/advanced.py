from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from api.routes._shared import (
    _sm, engine, ontology, knowledge_graph,
    procedural_memory, adaptation_tracker,
    reasoning_engine, attention, simulation_engine,
    meta_cognition, value_system, goal_generator, decision_engine,
    creative_synthesis, social_cognition, narrative_identity,
    cognitive_economy, global_workspace, observatory,
    cre, orchestrator_v2,
    evaluator, state,
    simulation, autonomy, exploration, progression,
    communication, plugins,
    goal_manager, world_model, motivation,
    reflection, knowledge_validation, time_engine, experience_engine,
    maturity_engine, truth_engine, coherence_engine,
    runtime, scheduler, message_bus, thought_engine,
    semantic_graph, language_cognition, language_generator, language_learning,
    internal_language, concept_formation, concept_space,
    internal_representation, multilingual_mapper, semantic_language_engine,
    grammar_engine, language_state,
    language_evolution_state, reality_alignment, concept_emergence,
    dynamic_concept_space, meta_learning, evolution_controller,
    knowledge_generation, user_model, user_interface, explanation_engine,
    neural_plasticity, neural_population,
    concept_space_engine, language_evolution, self_organization,
    collective_intelligence, cognitive_state, validation,
    kacf_engine, kacf_orchestrator, acef_engine, cmc, fabric,
)

from core.cognitive_response_engine import CognitiveResponse
from models.state import SleepMode, ReflectionOutput

log = logging.getLogger("aeon")
router = APIRouter()


def _persist():
    _sm.persist()


# ── Reasoning Engine (legacy) ──

class ReasoningRequest(BaseModel):
    type: str
    premises: List[str]
    query: Optional[str] = None


class SimulationRequest(BaseModel):
    hypothesis: str
    context: Optional[List[str]] = None
    module: Optional[str] = None
    proposed_change: Optional[str] = None


async def run_reflection():
    error_trend = evaluator.error_history
    doubt_trend = evaluator.doubt_history
    goals_data = [
        {"id": g.id, "type": g.goal_type, "progress": g.progress, "priority": g.priority}
        for g in goal_manager.goals if g.active
    ]
    result = reflection.reflect(
        error_history=error_trend,
        doubt_history=doubt_trend,
        avg_confidence=state.average_confidence,
        neuron_count=len(engine.neurons),
        connection_count=sum(len(n.connections) for n in engine.neurons.values()),
        vocab_size=len(engine.vocab),
        progression_composite=progression.current.composite(),
        autonomy_level=autonomy.autonomy_level,
        goals=goals_data,
    )
    state.reflection_output = ReflectionOutput(
        cycle=result["cycle"],
        error_trend=result["error_analysis"].get("trend", "stable"),
        knowledge_state=result["knowledge_analysis"].get("knowledge_state", "initial"),
        improvements_count=len(result["improvements"]),
        insights_count=len(reflection.insights),
        summary=f"Cycle {result['cycle']}: {result['error_analysis'].get('trend', 'stable')} errors, {len(result['improvements'])} improvements",
    )
    _persist()
    return result


async def validate_knowledge(item_id: str = Query(...),
                              evidence: str = Query(...),
                              supports: bool = Query(True),
                              confidence: float = Query(0.5)):
    status = knowledge_validation.validate(item_id, evidence, supports, confidence)
    _persist()
    return {"item_id": item_id, "new_status": status.value}


async def add_truth_evidence(statement_id: str = Query(...),
                              evidence: str = Query(...),
                              supports: bool = Query(True)):
    result = truth_engine.add_evidence(statement_id, evidence, supports)
    _persist()
    return result


async def neurons_activity():
    neurons = engine.neurons
    activity_data = []
    for nid, neuron in neurons.items():
        activity_data.append({
            "id": nid,
            "sleep_mode": neuron.sleep_mode,
            "activity_level": round(float(neuron.activity_level), 3),
            "energy_state": round(float(neuron.energy_state), 3),
            "local_attention": round(float(neuron.local_attention), 3),
            "confidence": round(float(neuron.confidence), 3),
            "internal_goal": neuron.internal_goal,
            "connections": len(neuron.connections),
            "last_update": getattr(neuron, 'last_activation', 0.0),
        })
    return {
        "neurons": activity_data,
        "total": len(activity_data),
        "active": sum(1 for n in neurons.values() if n.sleep_mode == "ACTIVE"),
        "sleeping": sum(1 for n in neurons.values() if n.sleep_mode == "SLEEP"),
    }


async def internal_thoughts():
    return thought_engine.get_state()


async def set_sleep_mode(mode: str = Query(...)):
    valid = {e.value for e in SleepMode}
    if mode.upper() not in valid:
        raise HTTPException(status_code=400, detail=f"Invalid mode. Valid: {valid}")
    runtime.state.sleep_mode = SleepMode(mode.upper())
    return {"sleep_mode": mode.upper(), "status": "updated"}


# ── Reasoning Engine API (new) ──

class ReasoningRequest2(BaseModel):
    query: str
    context: Dict = {}
    include_explanations: bool = False


@router.get("/reasoning/summary")
async def reasoning_summary():
    return reasoning_engine.get_statistics()


@router.post("/reasoning/reason")
async def reason(req: ReasoningRequest2):
    trace = reasoning_engine.reason(
        req.query, req.context,
        ontology=ontology,
        knowledge_graph=knowledge_graph,
        procedural_memory=procedural_memory,
    )
    result = trace.to_dict()
    if req.include_explanations:
        result["inferences"] = [i.to_dict() for i in trace.inferences]
    return result


@router.get("/reasoning/trace/{trace_id}")
async def get_reasoning_trace(trace_id: str):
    for t in reasoning_engine.traces:
        if t.id == trace_id:
            result = t.to_dict()
            result["inferences"] = [i.to_dict() for i in t.inferences]
            return result
    raise HTTPException(404, "Trace not found")


@router.get("/reasoning/explain/{inference_id}")
async def explain_inference(inference_id: str):
    explanation = reasoning_engine.explain(inference_id)
    if not explanation:
        raise HTTPException(404, "Inference not found")
    return {"explanation": explanation}


@router.get("/reasoning/traces")
async def list_traces(limit: int = Query(default=20, le=100)):
    sorted_traces = sorted(
        reasoning_engine.traces, key=lambda t: t.timestamp, reverse=True,
    )[:limit]
    return {"traces": [t.to_dict() for t in sorted_traces]}


# ── Attention Mechanism API ──

class AttendRequest(BaseModel):
    target_type: str
    target_id: str
    target_label: str
    salience: float = 0.5
    mode: Optional[str] = None
    source: str = "api"


class SignalRequest(BaseModel):
    source: str
    target_type: str
    target_id: str
    target_label: str
    strength: float
    context: Dict = {}


@router.get("/attention/summary")
async def attention_summary():
    return attention.get_statistics()


@router.post("/attention/attend")
async def attend(req: AttendRequest):
    fid = attention.attend(
        req.target_type, req.target_id, req.target_label,
        req.salience, req.mode, req.source,
    )
    return {"focus_id": fid}


@router.post("/attention/signal")
async def send_signal(req: SignalRequest):
    attention.signal(
        req.source, req.target_type, req.target_id,
        req.target_label, req.strength, req.context,
    )
    return {"status": "signal_received"}


@router.get("/attention/focus")
async def get_focus(top_k: int = Query(default=10, le=50)):
    return {"focus": [f.to_dict() for f in attention.get_current_focus(top_k)]}


@router.get("/attention/focus/{target_type}")
async def get_focus_by_type(target_type: str):
    return {"focus": [f.to_dict() for f in attention.get_focus_by_type(target_type)]}


@router.post("/attention/mode")
async def set_attention_mode(mode: str = Query(...)):
    attention.set_mode(mode)
    return {"mode": mode}


@router.get("/attention/signals")
async def get_signals(source: Optional[str] = None, limit: int = Query(default=20, le=100)):
    return {"signals": [s.to_dict() for s in attention.get_signals(source, limit)]}


# ── Simulation Engine API ──

class WhatIfRequest(BaseModel):
    scenario: str
    changes: Dict[str, Any] = {}


class CounterfactualRequest(BaseModel):
    antecedent: str
    antecedent_fact: str
    consequent: str


class AccuracyRequest(BaseModel):
    simulation_id: str
    actual_outcome: str
    success: bool


@router.get("/simulation/summary")
async def simulation_summary():
    return simulation_engine.get_statistics()


@router.post("/simulation/procedure/{proc_id}")
async def simulate_procedure(proc_id: str):
    result = simulation_engine.simulate_procedure(
        proc_id,
        procedural_memory=procedural_memory,
        ontology=ontology,
        knowledge_graph=knowledge_graph,
    )
    if not result:
        raise HTTPException(404, "Procedure not found")
    return result.to_dict()


@router.post("/simulation/predictive")
async def simulate_predictive(query: str = Query(...)):
    result = simulation_engine.simulate_predictive(
        query,
        ontology=ontology,
        knowledge_graph=knowledge_graph,
        procedural_memory=procedural_memory,
    )
    return result.to_dict()


@router.post("/simulation/what-if")
async def simulate_what_if(req: WhatIfRequest):
    result = simulation_engine.simulate_what_if(
        req.scenario, req.changes,
        ontology=ontology,
        knowledge_graph=knowledge_graph,
    )
    return result.to_dict()


@router.post("/simulation/counterfactual")
async def simulate_counterfactual(req: CounterfactualRequest):
    cf = simulation_engine.simulate_counterfactual(
        req.antecedent, req.antecedent_fact, req.consequent,
        ontology=ontology, knowledge_graph=knowledge_graph,
    )
    return cf.to_dict()


@router.post("/simulation/accuracy")
async def record_accuracy(req: AccuracyRequest):
    acc = simulation_engine.record_accuracy(
        req.simulation_id, req.actual_outcome, req.success,
    )
    if acc is None:
        raise HTTPException(404, "Simulation not found")
    return {"accuracy": acc}


@router.get("/simulation/{sim_id}")
async def get_simulation(sim_id: str):
    result = simulation_engine.get_simulation(sim_id)
    if not result:
        raise HTTPException(404, "Simulation not found")

    def step_to_dict(s):
        return s.to_dict()
    return {
        **result.to_dict(),
        "steps": [s.to_dict() for s in result.steps],
    }


@router.get("/simulation/counterfactuals")
async def list_counterfactuals(limit: int = Query(default=20, le=100)):
    return {"counterfactuals": [c.to_dict() for c in simulation_engine.get_counterfactuals(limit)]}


# ── Meta-Cognitive Monitor API ──

@router.get("/meta-cognition/health")
async def meta_cognitive_health():
    return meta_cognition.get_cognitive_health()


@router.get("/meta-cognition/observations")
async def meta_observations(limit: int = Query(default=20, le=100)):
    return {"observations": [o.to_dict() for o in meta_cognition.get_recent_observations(limit)]}


@router.get("/meta-cognition/biases")
async def meta_biases(min_severity: float = Query(default=0.3, ge=0, le=1)):
    return {"biases": [b.to_dict() for b in meta_cognition.get_active_biases(min_severity)]}


@router.post("/meta-cognition/observe")
async def meta_observe(process: str = Query(...), metric: str = Query(...), value: float = Query(...)):
    obs = meta_cognition.observe(process, metric, value)
    return obs.to_dict()


# ── Value System API ──

@router.get("/value-system/state")
async def value_system_state():
    return value_system.get_state()


@router.post("/value-system/evaluate")
async def value_evaluate(outcome: Dict[str, float]):
    return value_system.evaluate(outcome)


@router.post("/value-system/weight")
async def value_set_weight(dimension: str = Query(...), weight: float = Query(ge=0, le=1)):
    value_system.set_weight(dimension, weight)
    return {"dimension": dimension, "weight": weight}


@router.post("/value-system/signal")
async def value_signal(dimension: str = Query(...), value: float = Query(ge=-1, le=1),
                        confidence: float = Query(default=0.5, ge=0, le=1),
                        source: str = Query(default="api")):
    value_system.signal(dimension, value, confidence, source)
    return {"status": "signal_recorded"}


@router.post("/value-system/constraint")
async def value_add_constraint(principle: str = Query(...),
                                severity: str = Query(default="medium"),
                                conditions: List[str] = Query(default=[])):
    cid = value_system.add_constraint(principle, severity, conditions)
    return {"id": cid}


# ── Goal Generator API ──

class AddGoalRequest(BaseModel):
    description: str
    priority: str = "medium"
    source: str = "user"
    dependencies: List[str] = []


@router.get("/goals/summary")
async def goals_summary():
    return goal_generator.get_statistics()


@router.post("/goals")
async def add_goal(req: AddGoalRequest):
    gid = goal_generator.add_goal(req.description, req.priority, req.source, req.dependencies)
    return {"id": gid}


@router.get("/goals/active")
async def get_active_goals(priority: Optional[str] = None):
    return {"goals": [g.to_dict() for g in goal_generator.get_active_goals(priority)]}


@router.post("/goals/{goal_id}/progress")
async def update_goal_progress(goal_id: str, progress: float = Query(ge=0, le=1),
                                status: Optional[str] = None):
    if not goal_generator.update_progress(goal_id, progress, status):
        raise HTTPException(404, "Goal not found")
    return {"status": "updated"}


# ── Decision Engine API ──

class DecisionRequest(BaseModel):
    context: str
    options: List[Dict] = []
    rationale: str = ""


@router.get("/decisions/summary")
async def decisions_summary():
    return decision_engine.get_statistics()


@router.post("/decisions/evaluate")
async def evaluate_options(req: DecisionRequest):
    options = decision_engine.evaluate_options(
        req.context, req.options, value_system=value_system,
        ontology=ontology, knowledge_graph=knowledge_graph,
    )
    return {"options": [o.to_dict() for o in options]}


@router.post("/decisions/decide")
async def make_decision(req: DecisionRequest):
    options = decision_engine.evaluate_options(
        req.context, req.options, value_system=value_system,
        ontology=ontology, knowledge_graph=knowledge_graph,
    )
    decision = decision_engine.decide(req.context, options, req.rationale)
    return decision.to_dict()


@router.post("/decisions/{decision_id}/outcome")
async def record_decision_outcome(decision_id: str, outcome: float = Query(ge=-1, le=1)):
    if not decision_engine.record_outcome(decision_id, outcome):
        raise HTTPException(404, "Decision not found")
    return {"status": "recorded"}


# ── Creative Synthesis API ──

@router.get("/creativity/summary")
async def creativity_summary():
    return creative_synthesis.get_statistics()


@router.post("/creativity/combinatorial")
async def creative_combinatorial(concepts: List[str] = Query(...)):
    from core.creative_synthesis import CreativeIdea
    concept_embs = [(c, creative_synthesis.embed_fn(c)) for c in concepts]
    idea = creative_synthesis.combinatorial(
        concept_embs,
        ontology=ontology, knowledge_graph=knowledge_graph,
    )
    return idea.to_dict()


@router.post("/creativity/analogical")
async def creative_analogical(source: str = Query(...), target: str = Query(...)):
    source_emb = creative_synthesis.embed_fn(source)
    target_emb = creative_synthesis.embed_fn(target)
    idea = creative_synthesis.analogical(
        source, target, source_emb, target_emb,
        knowledge_graph=knowledge_graph,
    )
    return idea.to_dict()


@router.get("/creativity/best")
async def best_ideas(top_k: int = Query(default=10, le=50)):
    return {"ideas": [i.to_dict() for i in creative_synthesis.get_best_ideas(top_k)]}


# ── Social Cognition API ──

@router.get("/social/state")
async def social_state():
    return social_cognition.get_statistics()


@router.post("/social/infer")
async def social_infer(entity_id: str = Query(...), entity_name: str = Query(...),
                        observed_behavior: str = Query(""), confidence: float = 0.5):
    model = social_cognition.infer_belief(entity_id, entity_name, observed_behavior, confidence)
    return model.to_dict()


@router.post("/social/belief")
async def social_update_belief(entity_id: str = Query(...), belief: str = Query(...),
                                value: float = Query(ge=0, le=1)):
    if not social_cognition.update_belief(entity_id, belief, value):
        raise HTTPException(404, "Entity not found")
    return {"status": "updated"}


@router.post("/social/signal")
async def social_send_signal(target_id: str = Query(...), signal_type: str = Query("message"),
                              strength: float = Query(0.5, ge=0, le=1), context: str = ""):
    signal = social_cognition.send_signal(target_id, signal_type, strength, context)
    return signal.to_dict()


# ── Narrative Identity API ──

@router.post("/identity/chapter")
async def identity_add_chapter(title: str = Query(...), content: str = Query(...),
                                emotional_valence: float = Query(0, ge=-1, le=1),
                                significance: float = Query(0.5, ge=0, le=1),
                                tags: List[str] = Query(default=[])):
    nid = narrative_identity.add_chapter(title, content, emotional_valence, significance, tags)
    return {"id": nid}


# ── Cognitive Economy API ──

@router.get("/economy/state")
async def economy_state():
    return cognitive_economy.get_statistics()


@router.post("/economy/request")
async def economy_request(module: str = Query(...), amount: float = Query(ge=0),
                           priority: float = Query(0.5, ge=0, le=1)):
    granted = cognitive_economy.request(module, amount, priority)
    return {"granted": granted}


@router.post("/economy/release")
async def economy_release(module: str = Query(...), amount: float = Query(ge=0)):
    cognitive_economy.release(module, amount)
    return {"status": "released"}


@router.post("/economy/priority")
async def economy_set_priority(module: str = Query(...), priority: float = Query(ge=0, le=1)):
    cognitive_economy.set_priority(module, priority)
    return {"module": module, "priority": priority}


# ── Global Workspace API ──

@router.get("/workspace/state")
async def workspace_state():
    return global_workspace.get_statistics()


@router.post("/workspace/access")
async def workspace_access(content: str = Query(...), content_type: str = Query("thought"),
                            salience: float = Query(0.3, ge=0, le=1), source: str = Query("api")):
    cid = global_workspace.access(content, content_type, salience, source)
    return {"content_id": cid}


@router.post("/workspace/broadcast/{content_id}")
async def workspace_broadcast(content_id: str, recipients: List[str] = Query(default=[])):
    broadcast = global_workspace.broadcast(content_id, recipients)
    if not broadcast:
        raise HTTPException(404, "Content not found in workspace")
    return broadcast.to_dict()


@router.get("/workspace/current")
async def workspace_current(min_salience: float = Query(default=0.0, ge=0, le=1)):
    return {"contents": [c.to_dict() for c in global_workspace.get_current(min_salience)]}


@router.get("/workspace/integration")
async def workspace_integration():
    return {"integration_level": global_workspace.get_integration_level()}


# ── Cognitive Response Engine endpoints ──


@router.get("/response/{response_id}")
async def get_response(response_id: str):
    resp = cre.get_response(response_id)
    if not resp:
        raise HTTPException(404, "Response not found")
    return _cre_to_dict(resp)


@router.get("/response/{response_id}/sources")
async def get_response_sources(response_id: str):
    resp = cre.get_response(response_id)
    if not resp:
        raise HTTPException(404, "Response not found")
    return {"sources": [s.__dict__ for s in resp.sources]}


@router.get("/response/{response_id}/evidence")
async def get_response_evidence(response_id: str):
    resp = cre.get_response(response_id)
    if not resp:
        raise HTTPException(404, "Response not found")
    return {"evidence": [e.__dict__ for e in resp.evidence_details]}


@router.get("/response/{response_id}/reasoning")
async def get_response_reasoning(response_id: str):
    resp = cre.get_response(response_id)
    if not resp:
        raise HTTPException(404, "Response not found")
    return {"reasoning_steps": [s.__dict__ for s in resp.reasoning_steps]}


@router.get("/response/{response_id}/knowledge")
async def get_response_knowledge(response_id: str):
    resp = cre.get_response(response_id)
    if not resp:
        raise HTTPException(404, "Response not found")
    return {
        "knowledge_used": resp.knowledge_used.__dict__ if resp.knowledge_used else {},
        "knowledge_produced": resp.knowledge_produced.__dict__ if resp.knowledge_produced else {},
    }


@router.get("/response/{response_id}/evolution")
async def get_response_evolution(response_id: str):
    resp = cre.get_response(response_id)
    if not resp:
        raise HTTPException(404, "Response not found")
    return resp.knowledge_evolution.__dict__ if resp.knowledge_evolution else {}


@router.get("/response/{response_id}/report")
async def get_response_report(response_id: str):
    resp = cre.get_response(response_id)
    if not resp:
        raise HTTPException(404, "Response not found")
    return resp.cer.__dict__ if resp.cer else {}


@router.get("/responses/recent")
async def get_recent_responses(limit: int = Query(default=10, le=50)):
    recent = cre.get_recent(limit)
    return {"responses": [_cre_to_dict(r) for r in recent]}


def _cre_to_dict(r: CognitiveResponse) -> dict:
    return {
        "response_id": r.response_id,
        "question": r.question,
        "answer": r.answer,
        "executive_summary": r.executive_summary,
        "confidence_score": r.confidence_score,
        "confidence_level": r.confidence_level,
        "confidence_motivation": r.confidence_motivation,
        "knowledge_state": r.knowledge_state.__dict__ if r.knowledge_state else None,
        "sources": [s.__dict__ for s in r.sources],
        "evidence_details": [e.__dict__ for e in r.evidence_details],
        "reasoning_steps": [s.__dict__ for s in r.reasoning_steps],
        "knowledge_used": r.knowledge_used.__dict__ if r.knowledge_used else {},
        "knowledge_produced": r.knowledge_produced.__dict__ if r.knowledge_produced else {},
        "knowledge_evolution": r.knowledge_evolution.__dict__ if r.knowledge_evolution else {},
        "missing_information": r.missing_information,
        "contradictions": [c.__dict__ for c in r.contradictions],
        "cognitive_version": r.cognitive_version.__dict__ if r.cognitive_version else {},
        "cer": r.cer.__dict__ if r.cer else {},
        "timestamp": r.timestamp,
    }
