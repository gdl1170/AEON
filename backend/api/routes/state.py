from __future__ import annotations

import heapq
import logging
import time
from typing import Any, Dict, List, Optional

import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel

from api.routes._shared import (
    _sm,
    abstract_reasoning_layer,
    autonomy,
    budget,
    cognitive_problem_solver,
    cognitive_state,
    coherence_engine,
    collective_intelligence,
    communication,
    concept_emergence,
    concept_formation,
    concept_space_engine,
    curiosity_engine,
    dynamic_concept_space,
    engine,
    evaluator,
    evolution_controller,
    experience_engine,
    explanation_engine,
    exploration,
    goal_manager,
    identity,
    interaction_orchestrator,
    internal_language,
    knowledge_generation,
    knowledge_graph,
    knowledge_validation,
    language_cognition,
    language_evolution,
    language_evolution_state,
    language_generator,
    language_learning,
    learning,
    maturity_engine,
    memory,
    message_bus,
    meta,
    meta_learning,
    motivation,
    neural_plasticity,
    neural_population,
    neural_specialization,
    observatory,
    plugins,
    progression,
    reality_alignment,
    reasoning,
    reasoning_engine,
    reflection,
    runtime,
    scheduler,
    self_model,
    self_organization,
    semantic_graph,
    simulation,
    stability_engine,
    state,
    thought_engine,
    time_engine,
    truth_engine,
    user_interface,
    user_model,
    world_model,
)
from core.auth import require_poweruser
from core.evolutionary_memory import KnowledgeItem
from core.live_metrics import live_metrics
from core.security import reset_rate_allowed
from core.user_model import InteractionRecord
from models.state import ReflectionOutput, SleepMode

log = logging.getLogger("aeon")

router = APIRouter()


def _is_binary(text: str) -> bool:
    if not text:
        return True
    control_chars = 0
    for c in text:
        o = ord(c)
        if o < 9 or (13 < o < 32):
            control_chars += 1
    return control_chars / max(len(text), 1) > 0.10


def _store_web_knowledge(content: str, embedding: np.ndarray, confidence: float, source: str):
    if _is_binary(content):
        return
    from core.web_ingestion import store_web_knowledge
    store_web_knowledge(content, embedding, confidence, source)


def _persist():
    _sm.persist()


@router.get("/memory")
async def get_memory():
    data = memory.get_all_memory()
    # ``knowledge_graph`` here used to be an unused graph inside
    # EvolutionaryMemory: always 0 concepts / 0 edges while the real Knowledge
    # Graph held hundreds of nodes (measured 2026-11-14: 0/0 against 743/479).
    # The Memory and Knowledge Acquisition views show the real one.
    nodes = list((getattr(knowledge_graph, "nodes", None) or {}).values())
    recent = sorted(nodes, key=lambda n: float(getattr(n, "created_at", 0.0) or 0.0),
                    reverse=True)[:20]
    data["knowledge_graph"] = {
        "concept_count": len(nodes),
        "edge_count": len(getattr(knowledge_graph, "edges", None) or ()),
        "recent_concepts": [
            {"id": str(getattr(n, "id", "")), "label": str(getattr(n, "label", "")),
             "confidence": round(float(getattr(n, "confidence", 0.0) or 0.0), 4)}
            for n in recent
        ],
        "source": "knowledge_graph",
    }
    return data


def _knowledge_validation_view() -> Dict[str, Any]:
    """The legacy validation engine receives nothing: its zeros contradicted the
    graph shown by every other panel. The counts come from the live stores."""
    m = live_metrics(_sm)
    by_state = {k: v for k, v in m["candidates"].items() if k != "total"}
    return {
        **knowledge_validation.get_state(),
        "total_nodes": m["kg_nodes"],
        "status_distribution": by_state,
        "contradictions_total": by_state["conflicting"],
        "contradictions_unresolved": by_state["conflicting"],
    }


@router.get("/evolution")
async def get_evolution():
    return {
        "meta_network": meta.get_state(),
        "budget": budget.get_state(),
        "identity": identity.get_identity(),
        "learning": learning.get_learning_state(),
        "system_state": {
            "alive": state.alive,
            "total_questions": state.total_questions,
            "total_answers": state.total_answers,
            "average_confidence": state.average_confidence,
            "average_doubt": state.average_doubt,
            "change_rate": state.change_rate,
            # Live engine, not the snapshot on ``state``: that snapshot is
            # refreshed only by an answer, the engine changes on its own tick.
            "neuron_count": len(engine.neurons),
            "connection_count": sum(len(n.connections) for n in engine.neurons.values()),
            "identity_stability": state.identity_stability,
            "last_evolution": state.last_evolution,
            "uptime_seconds": time.time() - state.creation_time,
            "autonomy_phase": state.autonomy_phase.value,
            "autonomy_level": state.autonomy_level,
            "exploration_level": state.exploration_level,
        },
        "error_evaluator": evaluator.get_state(),
        "cognitive": engine.get_state(),
        "evolution_history": engine.get_evolution_history(),
        "reasoning": reasoning.get_state(),
        "simulation": simulation.get_state(),
        "autonomy": autonomy.get_state(),
        "exploration": exploration.get_state(),
        "progression": progression.get_state(),
        "communication": communication.get_state(),
        "plugins": plugins.get_state(),
        "self_model": self_model.get_self_representation(),
        "goal_manager": goal_manager.get_state(),
        "world_model": world_model.get_state(),
        "curiosity_engine": curiosity_engine.get_state(),
        "motivation": motivation.get_state(),
        "reflection": reflection.get_state(),
        "knowledge_validation": _knowledge_validation_view(),
        "time_engine": time_engine.get_state(),
        "experience_engine": experience_engine.get_state(),
        "stability_engine": stability_engine.get_state(),
        "maturity_engine": maturity_engine.get_state(),
        "truth_engine": truth_engine.get_state(),
        "coherence_engine": coherence_engine.get_state(),
        "semantic_graph": semantic_graph.get_state() if hasattr(semantic_graph, 'get_state') else {"concepts": list(semantic_graph.concepts.keys())},
        "language_cognition": language_cognition.get_state(),
        "language_generator": language_generator.get_state() if hasattr(language_generator, 'get_state') else {},
        "language_learning": language_learning.get_state(),
        "internal_language": internal_language.get_state(),
        "concept_formation": concept_formation.get_state(),
        "reality_alignment": reality_alignment.get_state(),
        "neural_substrate": {
            "specialization": neural_specialization.get_state(),
            "plasticity": neural_plasticity.get_state(),
            "engine_substrate": engine.get_substrate_state(),
        },
        "concept_emergence": concept_emergence.get_state(),
        "dynamic_concept_space": dynamic_concept_space.get_state(),
        "meta_learning": meta_learning.get_state(),
        "evolution_controller": evolution_controller.get_state(),
        "knowledge_generation": knowledge_generation.get_state(),
        "user_model": user_model.get_state(),
        "user_interface": user_interface.get_state(),
        "explanation_engine": explanation_engine.get_state(),
        "neural_population": neural_population.get_state(),
        "concept_space_engine": concept_space_engine.get_state(),
        "language_evolution": language_evolution.get_state(),
        "self_organization": self_organization.get_state(),
        "collective_intelligence": collective_intelligence.get_state(),
        "cognitive_state": cognitive_state.to_dict(),
    }


@router.get("/reasoning/state")
async def get_reasoning_state():
    return reasoning.get_state()


class ReasoningRequest(BaseModel):
    type: str
    premises: List[str]
    query: Optional[str] = None


@router.post("/reasoning/execute")
async def execute_reasoning(request: ReasoningRequest):
    if request.type == "deduction":
        result = reasoning.deduce(request.premises, request.query or "")
    elif request.type == "induction":
        result = reasoning.induce(request.premises)
    elif request.type == "comparison":
        result = reasoning.compare(request.premises)
    elif request.type == "analogy":
        if len(request.premises) >= 2:
            result = reasoning.analogize(request.premises[0], request.premises[1])
        else:
            raise HTTPException(status_code=400, detail="Analogy requires at least 2 premises")
    elif request.type == "solution_search":
        solutions = reasoning.search_solutions(request.query or request.premises[0] if request.premises else "")
        return {"results": [{"conclusion": s.conclusion, "confidence": s.confidence} for s in solutions]}
    else:
        raise HTTPException(status_code=400, detail=f"Unknown reasoning type: {request.type}")

    state.total_reasoning_ops = reasoning.total_operations
    _persist()
    return {
        "reasoning_type": result.reasoning_type,
        "premises": result.premises,
        "conclusion": result.conclusion,
        "confidence": round(float(result.confidence), 4),
        "supporting_evidence": result.supporting_evidence,
        "knowledge_gaps": result.knowledge_gaps,
    }


class SimulationRequest(BaseModel):
    hypothesis: str
    context: Optional[List[str]] = None
    module: Optional[str] = None
    proposed_change: Optional[str] = None


@router.post("/simulation/execute")
async def execute_simulation(request: SimulationRequest,
                             _user: dict = Depends(require_poweruser)):
    if request.module and request.proposed_change:
        current = {
            "stability": identity.stability,
            "neuron_count": len(engine.neurons),
            "autonomy_phase": autonomy.phase.value,
        }
        result = simulation.simulate_change(request.module, request.proposed_change, current)
    else:
        result = simulation.simulate(request.hypothesis, context=request.context)

    state.total_simulations = simulation.total_simulations
    _persist()
    return {
        "hypothesis": result.hypothesis,
        "predicted_outcome": result.predicted_outcome,
        "confidence": round(float(result.confidence), 4),
        "estimated_impact": round(float(result.estimated_impact), 4),
        "risk_score": round(float(result.risk_score), 4),
        "alternative_outcomes": result.alternative_outcomes,
    }


@router.get("/autonomy/state")
async def get_autonomy_state():
    return autonomy.get_state()


@router.get("/exploration/state")
async def get_exploration_state():
    return exploration.get_state()


@router.get("/progression/state")
async def get_progression_state():
    return progression.get_state()


@router.get("/communication/state")
async def get_communication_state():
    return communication.get_state()


@router.get("/self/state")
async def get_self_state():
    return self_model.get_self_representation()


class SelfQuestionRequest(BaseModel):
    question: str


@router.post("/self/question")
async def ask_self(request: SelfQuestionRequest):
    return {"answer": self_model.answer_self_question(request.question)}


@router.get("/goals/state")
async def get_goals_state():
    return goal_manager.get_state()


@router.post("/goals/add")
async def add_goal(goal_type: str = Query(...), description: str = Query(...),
                   priority: float = Query(0.5), source: str = Query("external")):
    gid = goal_manager.add_goal(goal_type, description, priority, source)
    _persist()
    return {"goal_id": gid, "status": "created"}


@router.get("/world/state")
async def get_world_state():
    return world_model.get_state()


@router.get("/curiosity/state")
async def get_curiosity_state():
    return curiosity_engine.get_state()


@router.get("/motivation/state")
async def get_motivation_state():
    return motivation.get_state()


@router.get("/reflection/state")
async def get_reflection_state():
    return reflection.get_state()


@router.post("/reflection/run")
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


@router.get("/knowledge-validation/state")
async def get_knowledge_validation_state():
    return knowledge_validation.get_state()


@router.post("/knowledge-validation/validate")
async def validate_knowledge(item_id: str = Query(...),
                              evidence: str = Query(...),
                              supports: bool = Query(True),
                              confidence: float = Query(0.5)):
    status = knowledge_validation.validate(item_id, evidence, supports, confidence)
    _persist()
    return {"item_id": item_id, "new_status": status.value}


@router.get("/time/state")
async def get_time_state():
    return time_engine.get_state()


@router.get("/experience/state")
async def get_experience_state():
    return experience_engine.get_state()


@router.get("/stability/state")
async def get_stability_state():
    return stability_engine.get_state()


@router.get("/maturity/state")
async def get_maturity_state():
    return maturity_engine.get_state()


@router.get("/truth/state")
async def get_truth_state():
    return truth_engine.get_state()


@router.post("/truth/register")
async def register_truth(statement_id: str = Query(...),
                          probability: float = Query(0.5)):
    truth_engine.register_statement(statement_id, probability)
    return {"statement_id": statement_id, "probability": probability}


@router.post("/truth/evidence")
async def add_truth_evidence(statement_id: str = Query(...),
                              evidence: str = Query(...),
                              supports: bool = Query(True)):
    result = truth_engine.add_evidence(statement_id, evidence, supports)
    _persist()
    return result


@router.get("/coherence/state")
async def get_coherence_state():
    return coherence_engine.get_state()


@router.get("/plugins/state")
async def get_plugins_state():
    return plugins.get_state()


@router.get("/quality-metrics")
async def get_quality_metrics(range_hours: int = Query(24, alias="range")):
    cutoff = time.time() - range_hours * 3600
    recent = [m for m in state.output_quality_history if m.timestamp >= cutoff]
    if not recent:
        return {"metrics": [], "summary": {}}
    avg_confidence = float(np.mean([m.confidence_score for m in recent]))
    avg_doubt = float(np.mean([m.doubt_score for m in recent]))
    avg_sources = float(np.mean([m.num_sources_used for m in recent]))
    avg_response_ms = float(np.mean([m.response_time_ms for m in recent]))
    feedback_count = sum(1 for m in recent if m.user_satisfaction is not None)
    ratings = [m.user_satisfaction for m in recent if m.user_satisfaction is not None]
    avg_satisfaction = float(np.mean(ratings)) if ratings else None
    return {
        "metrics": [
            {
                "timestamp": m.timestamp,
                "question_hash": m.question_hash,
                "confidence_score": m.confidence_score,
                "doubt_score": m.doubt_score,
                "num_sources_used": m.num_sources_used,
                "response_time_ms": m.response_time_ms,
                "user_satisfaction": m.user_satisfaction,
            }
            for m in recent[-100:]
        ],
        "summary": {
            "total_queries": len(recent),
            "avg_confidence": round(avg_confidence, 4),
            "avg_doubt": round(avg_doubt, 4),
            "avg_sources_used": round(avg_sources, 2),
            "avg_response_time_ms": round(avg_response_ms, 1),
            "avg_user_satisfaction": round(avg_satisfaction, 4) if avg_satisfaction is not None else None,
            "feedback_count": feedback_count,
        },
    }


@router.get("/network")
async def get_network():
    return engine.get_network_graph()


@router.get("/network/activation")
async def get_network_activation():
    return engine.get_activation_data()


@router.get("/network/trace")
async def get_network_trace(q: str = Query("", description="Question to trace")):
    """Read-only trace of the neural substrate.

    For one question it reports which neurons activate, which functional
    networks have emerged, the populations and the messages travelling on the
    neural bus.  No learning step runs and nothing is written back.
    """
    from core.neural_trace import build_neural_trace

    trace = build_neural_trace(
        engine=engine,
        specialization=neural_specialization,
        plasticity=neural_plasticity,
        population=neural_population,
        message_bus=message_bus,
        question=q,
    )
    trace["internal_thoughts"] = {
        "total": _sm.runtime.state.total_internal_thoughts,
        "ticks": _sm.runtime.cognitive_ticks,
        "recent": [t.to_dict() for t in list(_sm.runtime.awake_thoughts)[-5:]],
    }
    return trace


@router.get("/state/formal")
async def get_formal_state():
    """S(t) with the mapping to live objects. Read-only."""
    from core.formal_state import build_formal_state

    return build_formal_state(_sm)


@router.get("/state/biases")
async def get_bias_assessment():
    """The seven bias detectors, how each is computed and the last result. Read-only."""
    from core.meta_cognitive_monitor import BIAS_DETECTORS

    monitor = _sm.meta_cognition
    return {
        "detectors": BIAS_DETECTORS,
        "assessments": monitor.assessments,
        "last": monitor.last_assessment,
        "detected": [b.to_dict() for b in monitor.biases[-20:]],
        "observations": len(monitor.observations),
    }


@router.get("/state/reasoning")
async def get_reasoning_capabilities():
    """What each reasoning type does on the current data. Read-only."""
    return reasoning_engine.capabilities(
        knowledge_graph=_sm.knowledge_graph,
        procedural_memory=_sm.procedural_memory,
    )


@router.get("/state")
async def get_state_route():
    return {
        "system_state": {
            "alive": state.alive,
            "total_questions": state.total_questions,
            "total_answers": state.total_answers,
            "average_confidence": state.average_confidence,
            "average_doubt": state.average_doubt,
            "change_rate": state.change_rate,
            "neuron_count": state.neuron_count,
            "connection_count": state.connection_count,
            "identity_stability": state.identity_stability,
            "uptime_seconds": time.time() - state.creation_time,
            "autonomy_phase": state.autonomy_phase.value,
            "autonomy_level": state.autonomy_level,
            "exploration_level": state.exploration_level,
        },
        "cognitive": engine.get_state(),
        "meta": meta.get_state(),
        "identity": identity.get_identity(),
        "autonomy": autonomy.get_state(),
        "progression": progression.get_state(),
        "reasoning": reasoning.get_state(),
        "self_model": self_model.get_self_representation(),
        "goal_manager": goal_manager.get_state(),
        "world_model": world_model.get_state(),
        "curiosity_engine": curiosity_engine.get_state(),
        "motivation": motivation.get_state(),
        "reflection": reflection.get_state(),
        "knowledge_validation": _knowledge_validation_view(),
        "time_engine": time_engine.get_state(),
        "experience_engine": experience_engine.get_state(),
        "stability_engine": stability_engine.get_state(),
        "maturity_engine": maturity_engine.get_state(),
        "truth_engine": truth_engine.get_state(),
        "coherence_engine": coherence_engine.get_state(),
        "semantic_graph": semantic_graph.get_state() if hasattr(semantic_graph, 'get_state') else {"concepts": list(semantic_graph.concepts.keys())},
        "language_cognition": language_cognition.get_state(),
        "language_generator": language_generator.get_state() if hasattr(language_generator, 'get_state') else {},
        "language_learning": language_learning.get_state(),
        "internal_language": internal_language.get_state(),
        "concept_formation": concept_formation.get_state(),
        "reality_alignment": reality_alignment.get_state(),
        "neural_substrate": {
            "specialization": neural_specialization.get_state(),
            "plasticity": neural_plasticity.get_state(),
            "engine_substrate": engine.get_substrate_state(),
        },
        "concept_emergence": concept_emergence.get_state(),
        "dynamic_concept_space": dynamic_concept_space.get_state(),
        "meta_learning": meta_learning.get_state(),
        "evolution_controller": evolution_controller.get_state(),
        "knowledge_generation": knowledge_generation.get_state(),
        "user_model": user_model.get_state(),
        "user_interface": user_interface.get_state(),
        "explanation_engine": explanation_engine.get_state(),
        "neural_population": neural_population.get_state(),
        "concept_space_engine": concept_space_engine.get_state(),
        "language_evolution": language_evolution.get_state(),
        "self_organization": self_organization.get_state(),
        "collective_intelligence": collective_intelligence.get_state(),
        "cognitive_state": cognitive_state.to_dict(),
    }


class FeedbackRequest(BaseModel):
    question_id: str
    rating: float


@router.post("/feedback")
async def feedback(request: FeedbackRequest):
    if request.rating < 0 or request.rating > 5:
        raise HTTPException(status_code=400, detail="Rating must be between 0 and 5")
    evaluator.receive_feedback(request.question_id, request.rating)

    for m in state.output_quality_history:
        if m.question_hash == request.question_id or m.question_hash == request.question_id[:12]:
            m.user_satisfaction = request.rating / 5.0
            break

    _persist()
    return {"status": "ok", "rating": request.rating}


@router.post("/reset")
async def reset(confirm: bool = Query(False), request: Request = None,
                _user: dict = Depends(require_poweruser)):
    if not confirm:
        raise HTTPException(status_code=400, detail="Reset requires confirm=true query parameter")
    client_ip = request.client.host if request and request.client else "unknown"
    if not reset_rate_allowed(client_ip):
        raise HTTPException(status_code=429, detail="Too many state resets, retry later")
    import core.state_manager as sm
    # Do NOT overwrite this module's lazy component proxies with the concrete
    # objects of the reset state: any later reset/restore would leave this
    # module serving the stale objects (evolution vs observatory divergence).
    # Every name imported from _shared already resolves get_state() per call.
    _sm.reset()
    if getattr(sm, "STATE", None) is None:
        sm.STATE = _sm
    _sm.scanner.set_store_callback(_store_web_knowledge)
    log.info("System reset complete")
    return {"status": "reset_complete"}


@router.get("/runtime/state")
async def runtime_state():
    return runtime.get_dashboard_data()


@router.get("/neurons/activity")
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


@router.get("/network/dynamics")
async def network_dynamics(
    top: int = Query(0, ge=0, description="only the N strongest connections; 0 = all"),
):
    neurons = engine.neurons
    connections = []
    total_strength = 0.0
    total_weight = 0.0
    for nid, neuron in neurons.items():
        for conn in neuron.connections:
            connections.append({
                "source": nid,
                "target": conn.target_id,
                "weight": round(float(conn.weight), 3),
                "strength": round(float(conn.strength), 3),
                "reliability": round(float(conn.reliability), 3),
                "utilization": round(float(conn.utilization), 3),
                "age": round(float(conn.age), 1),
            })
            total_strength += conn.strength
            total_weight += conn.weight
    total = len(connections)
    if top:
        connections = heapq.nlargest(top, connections, key=lambda c: c["weight"])
    return {
        "connections": connections,
        "total": total,
        "avg_weight": round(total_weight / max(total, 1), 3),
        "avg_strength": round(total_strength / max(total, 1), 3),
        "scheduler": scheduler.get_neuron_dynamics(neurons),
    }


@router.get("/internal/thoughts")
async def internal_thoughts():
    """Thoughts from the cognitive tick plus the explicit thought engine.

    The tick records one thought per cycle in ``_sm.runtime`` (every ~2 s);
    the route used to read only ``thought_engine``, which nothing feeds, so
    the panel stayed at 0 while thousands of thoughts were being produced.
    """
    engine_state = thought_engine.get_state()
    runtime = getattr(_sm, "runtime", None)
    awake = list(getattr(runtime, "awake_thoughts", []) or [])[-10:]
    runtime_recent = [t.to_dict() for t in awake if hasattr(t, "to_dict")]
    recent = sorted(
        list(engine_state.get("recent_thoughts") or []) + runtime_recent,
        key=lambda t: float(t.get("timestamp") or 0.0),
        reverse=True,
    )[:10]
    runtime_total = int(getattr(getattr(runtime, "state", None), "total_internal_thoughts", 0) or 0)
    return {
        **engine_state,
        "total_generated": int(engine_state.get("total_generated") or 0) + runtime_total,
        "active_thoughts": int(engine_state.get("active_thoughts") or 0)
        + sum(1 for t in runtime_recent if not t.get("resolved")),
        "recent_thoughts": recent,
        "sources": {
            "cognitive_tick": runtime_total,
            "thought_engine": int(engine_state.get("total_generated") or 0),
        },
    }


@router.get("/evolution/cycle")
async def evolution_cycle():
    return {
        "runtime": runtime.get_dashboard_data(),
        "scheduler": scheduler.get_state(),
        "message_bus": message_bus.get_stats(),
        "meta_network": {
            "total_changes": len(meta.change_history),
            "pending_proposals": len([p for p in meta.proposals if p["status"] == "proposed"]),
            "total_applied": len(meta.applied_changes),
        },
        "sleep_mode": state.sleep_mode.value if hasattr(state, 'sleep_mode') else SleepMode.ACTIVE.value,
    }


@router.post("/runtime/sleep-mode")
async def set_sleep_mode(mode: str = Query(...)):
    valid = {e.value for e in SleepMode}
    if mode.upper() not in valid:
        raise HTTPException(status_code=400, detail=f"Invalid mode. Valid: {valid}")
    runtime.state.sleep_mode = SleepMode(mode.upper())
    return {"sleep_mode": mode.upper(), "status": "updated"}


@router.get("/internal/think")
async def internal_think():
    result = internal_language.think()
    return {"thought": result}


@router.get("/patterns/state")
async def patterns_state():
    return concept_formation.pattern_detector.get_state()


@router.get("/abstractions/state")
async def abstractions_state():
    return concept_formation.abstraction_engine.get_state()


class HypothesisTestRequest(BaseModel):
    hypothesis_id: str
    prediction: float
    observation: float


@router.get("/reality/state")
async def reality_state():
    return reality_alignment.get_state()


@router.get("/reality/alignment")
async def reality_alignment_route():
    return {
        "alignment_score": round(reality_alignment.state.alignment_score, 3),
        "epistemic_index": round(reality_alignment.state.epistemic_index, 3),
        "stability_plasticity": round(reality_alignment.state.stability_plasticity, 3),
        "world_model_confidence": round(reality_alignment.state.world_model_confidence, 3),
        "total_observations": reality_alignment.state.total_observations,
        "concept_revisions": reality_alignment.state.concept_revisions,
        "last_alignment_time": reality_alignment.state.last_alignment_time,
    }


@router.get("/hypothesis/list")
async def hypothesis_list():
    return reality_alignment.get_hypothesis_list()


@router.post("/hypothesis/create")
async def hypothesis_create(statement: str = Query(...),
                             alternative_group: Optional[str] = Query(None)):
    hid = reality_alignment.create_hypothesis(
        statement=statement,
        alternative_group=alternative_group,
    )
    return {"hypothesis_id": hid, "status": "created"}


@router.post("/hypothesis/test")
async def hypothesis_test(request: HypothesisTestRequest):
    error = reality_alignment.test_hypothesis(
        request.hypothesis_id, request.prediction, request.observation,
    )
    return {
        "hypothesis_id": request.hypothesis_id,
        "prediction_error": round(error, 3),
        "status": "tested",
    }


@router.post("/hypothesis/evidence")
async def hypothesis_evidence(hypothesis_id: str = Query(...),
                               evidence: str = Query(...),
                               supports: bool = Query(True)):
    reality_alignment.add_evidence(hypothesis_id, evidence, supports)
    hyp = reality_alignment.hypotheses.get(hypothesis_id)
    conf = round(hyp.confidence, 3) if hyp else 0.0
    return {"hypothesis_id": hypothesis_id, "confidence": conf}


@router.get("/hypothesis/alternatives")
async def hypothesis_alternatives():
    return reality_alignment.get_alternatives_summary()


@router.get("/knowledge/confidence")
async def knowledge_confidence():
    confirmed = sum(
        1 for c in reality_alignment.observations
        if c.confidence > 0.7 and c.reliability > 0.5
    )
    uncertain = sum(
        1 for c in reality_alignment.observations
        if 0.2 < c.confidence <= 0.7
    )
    returned = {
        "confirmed_knowledge": confirmed,
        "uncertain_knowledge": uncertain,
        "total_observations": len(reality_alignment.observations),
        "alignment_score": round(reality_alignment.state.alignment_score, 3),
    }
    if hasattr(reality_alignment.state, 'rejected_models'):
        returned["rejected_models"] = reality_alignment.state.rejected_models
    return returned


@router.get("/concept/revisions")
async def concept_revisions():
    return reality_alignment.get_revision_history()


@router.post("/reality/observe")
async def reality_observe(source: str = Query(...),
                           data: str = Query(...),
                           confidence: float = Query(0.5)):
    oid = reality_alignment.record_observation(source, data, confidence)
    return {"observation_id": oid, "status": "recorded", "total": reality_alignment.state.total_observations}


@router.get("/substrate/state")
async def substrate_state():
    return {
        "specialization": neural_specialization.get_state(),
        "plasticity": neural_plasticity.get_state(),
        "engine_substrate": engine.get_substrate_state(),
    }


@router.get("/substrate/functional-networks")
async def substrate_functional_networks(network_type: str = Query("all")):
    return engine.get_functional_network(network_type)


@router.get("/substrate/neural-language-map")
async def substrate_neural_language_map():
    return engine.get_neural_language_mapping(semantic_graph)


@router.get("/substrate/specializations")
async def substrate_specializations():
    return neural_specialization.get_state()


@router.get("/substrate/plasticity")
async def substrate_plasticity():
    return neural_plasticity.get_state()


@router.get("/substrate/metrics")
async def substrate_metrics():
    return neural_plasticity.metrics.to_dict() if hasattr(neural_plasticity, 'metrics') else {}


class UserContextUpdateRequest(BaseModel):
    preferences: Optional[Dict[str, Any]] = None
    interests: Optional[List[str]] = None
    project: Optional[Dict[str, Any]] = None


@router.post("/user/context")
async def user_context(request: UserContextUpdateRequest):
    if request.preferences:
        user_model.update_preferences(request.preferences)
    if request.interests:
        for interest in request.interests:
            user_model.add_interest(interest)
    if request.project:
        user_model.add_project(request.project)
    return {"status": "updated", "user_state": user_model.get_state()}


class UserFeedbackRequest(BaseModel):
    text: str
    rating: Optional[float] = None


@router.post("/user/feedback")
async def user_feedback(request: UserFeedbackRequest):
    result = user_interface.receive_feedback(request.text, request.rating)
    user_model.record_interaction(
        InteractionRecord(
            input=request.text,
            intent="feedback",
            result=str(result),
            feedback=request.rating,
        )
    )
    return {"status": "ok", "analysis": result}


class TeachRequest(BaseModel):
    information: str
    domain: str = "general"
    confidence: float = 0.7


@router.post("/user/teach")
async def user_teach(request: TeachRequest):
    acquisition = getattr(_sm, "acquisition", None)
    if acquisition is not None:
        candidate = acquisition.submit_statement(
            request.information,
            source=f"user_teach:{request.domain}",
            extraction_confidence=request.confidence,
            context=request.domain,
        )
        if candidate is not None:
            # The statement entered the canonical pipeline as a pending
            # candidate. It only becomes knowledge after Validation → KAE →
            # KG. Nothing is written directly to memory here.
            user_model.record_interaction(
                InteractionRecord(
                    input=request.information,
                    intent="learning",
                    result="candidate_submitted",
                    confidence=request.confidence,
                )
            )
            _sm.persist()
            return {
                "status": "ok",
                "candidate_id": getattr(candidate, "id", None),
                "state": getattr(candidate, "state", "pending"),
                "message": "statement submitted for cognitive validation",
            }
    # No acquisition engine (edge case): keep the taught text as an explicit
    # user message in memory — INFORMATION, never verified knowledge.
    emb = engine.embed_text(request.information)
    item = KnowledgeItem(
        id=f"taught_{int(time.time() * 1000)}",
        content=request.information,
        embedding=emb,
        confidence=request.confidence,
        creation_time=time.time(),
        last_access=time.time(),
        access_count=1,
        source=f"user_teach:{request.domain}",
        knowledge_state="observation",
    )
    memory.store_experience_raw(item)
    user_model.record_interaction(
        InteractionRecord(
            input=request.information,
            intent="learning",
            result="knowledge_stored",
            confidence=request.confidence,
        )
    )
    user_model.adjust_knowledge(0.05)
    return {"status": "stored", "memory_id": item.id}


class ExplainRequest(BaseModel):
    query: str = ""
    context: Optional[Dict[str, Any]] = None


@router.post("/aeon/explain")
async def aeon_explain(request: ExplainRequest):
    intent = user_interface.understand_intent(request.query) if request.query else None

    recent_memories = memory.retrieve(engine.embed_text(request.query or ""), top_k=5) if request.query else []
    memory_descriptions = [m.content[:80] for m in recent_memories]

    concepts_used = []
    if intent:
        concepts_used = intent.entities.get("key_terms", [])

    # Real data instead of canned constants: confidence and reasoning types
    # come from the actual reasoning engine traces.
    re_stats = {}
    try:
        re_stats = reasoning_engine.get_statistics()
    except Exception:
        re_stats = {}
    has_traces = bool(re_stats.get("total_traces", 0))
    real_conf = float(re_stats.get("avg_confidence", 0.0)) if has_traces else 0.0
    reasoning_types = list(re_stats.get("reasoning_types", []) or [])
    uncertainty_areas = []
    if not has_traces:
        uncertainty_areas.append("Nessuna inferenza disponibile: nessun trace di ragionamento registrato")
    try:
        if evaluator and evaluator.doubt_history:
            avg_doubt = float(np.mean(evaluator.doubt_history[-5:]))
            if avg_doubt > 0.3:
                uncertainty_areas.append(f"Dubbio recente medio: {avg_doubt:.2f}")
    except Exception:
        pass

    explanation = explanation_engine.build_explanation(
        conclusion=f"Analysis for: {request.query or 'current state'}",
        confidence=real_conf,
        concepts_used=concepts_used,
        relevant_memories=memory_descriptions,
        reasoning_types=reasoning_types,
        alternatives=[],
        uncertainty_areas=uncertainty_areas,
    )

    return {
        "explanation": explanation.to_dict(),
        "intent": intent.to_dict() if intent else None,
        "inference_available": has_traces,
        "cei_change": observatory.explain_cei_change(),
    }


def _live_knowledge_counts() -> Dict[str, int]:
    """Concepts in the knowledge graph and how many are verified, read now.

    The chat panel used ``concept_space`` (never populated by acquisition, so
    always 0) and ``user_model.knowledge_level`` (a default 0.5 nobody updates).
    These counts move as AEON learns.
    """
    nodes = getattr(knowledge_graph, "nodes", None) or {}
    values = list(nodes.values()) if isinstance(nodes, dict) else list(nodes)
    return {
        "concepts": len(values),
        "verified": sum(1 for n in values if getattr(n, "verified", False)),
    }


@router.get("/aeon/cognitive_state")
async def aeon_cognitive_state():
    lang_evo = (
        language_evolution_state.to_dict()
        if hasattr(language_evolution_state, 'to_dict') else {}
    )
    kg = _live_knowledge_counts()
    return {
        "autonomy_level": state.autonomy_level,
        "autonomy_phase": state.autonomy_phase.value if hasattr(state, 'autonomy_phase') else "unknown",
        # Share of known concepts that are verified (documentary evidence).
        "knowledge_growth": round(kg["verified"] / kg["concepts"], 4) if kg["concepts"] else 0.0,
        "knowledge_growth_definition": "concetti verificati / concetti nel grafo",
        "curiosity_score": curiosity_engine.curiosity_score,
        "identity_stability": state.identity_stability,
        "total_concepts": kg["concepts"],
        "verified_concepts": kg["verified"],
        "total_neurons": len(engine.neurons),
        "total_connections": sum(len(n.connections) for n in engine.neurons.values()),
        # Every /ask increments state.total_questions (persisted); the user
        # model was never fed by the ask path.
        "total_interactions": int(state.total_questions or 0),
        "user_mode": user_interface.get_state()["current_mode"],
        "language_evolution": lang_evo,
    }


@router.get("/aeon/evolution")
async def aeon_evolution():
    _kg = _live_knowledge_counts()
    return {
        "total_questions": state.total_questions,
        "total_answers": state.total_answers,
        "average_confidence": state.average_confidence,
        "average_doubt": state.average_doubt,
        "change_rate": state.change_rate,
        "identity_stability": state.identity_stability,
        "autonomy_level": state.autonomy_level,
        "exploration_level": state.exploration_level,
        "curiosity": curiosity_engine.curiosity_score,
        # Same quantity as ``knowledge_growth`` in /aeon/cognitive_state. This
        # field used to be ``user_model.knowledge_level``, a default 0.5 that
        # nothing updates: the dashboard showed "Knowledge 50%" forever while
        # the chat panel showed the measured share.
        "knowledge_level": round(_kg["verified"] / _kg["concepts"], 4) if _kg["concepts"] else 0.0,
        "knowledge_level_definition": "concetti verificati / concetti nel grafo",
        # Formations recorded by the ConceptFormationEngine. The attribute read
        # before (``new_concepts_count``) does not exist, so this was always 0.
        "new_concepts_formed": int(getattr(concept_formation, "_total_formations", 0) or 0),
        "user_interface": user_interface.get_state(),
        "explanation_engine": explanation_engine.get_state(),
        "user_model": user_model.get_state(),
    }


@router.get("/user/context")
async def user_get_context():
    return {
        "context": user_interface.get_state(),
        "user_state": user_model.get_state(),
    }


@router.post("/user/mode")
async def user_set_mode(mode: str = Query(...)):
    ok = user_interface.set_mode(mode)
    if not ok:
        raise HTTPException(status_code=400, detail=f"Invalid mode: {mode}")
    return {"status": "mode_set", "mode": mode}


@router.post("/aeon/reflect")
async def aeon_reflect():
    reflections = {
        "recent_errors": evaluator.get_state() if hasattr(evaluator, 'get_state') else {},
        "acquired_knowledge": {
            "total_memories": len(memory.items) if hasattr(memory, 'items') else 0,
            "verified_knowledge": knowledge_validation.get_state() if hasattr(knowledge_validation, 'get_state') else {},
        },
        "weak_areas": {
            "avg_doubt": state.average_doubt,
            "confidence_gap": max(0, state.average_doubt - state.average_confidence) if hasattr(state, 'average_doubt') else 0,
        },
        "improved_strategies": {
            "total_interactions": int(state.total_questions or 0),
            "learning_rate": learning.get_learning_state() if hasattr(learning, 'get_learning_state') else {},
        },
        "explanation_insights": explanation_engine.get_state(),
    }
    return {"reflection": reflections}


@router.get("/cognitive/vocabulary")
async def get_cognitive_vocabulary(limit: int = 200):
    """Return the actual vocabulary words acquired by the CognitiveEngine."""
    words = list(engine.vocab.keys())
    return {
        "total": len(words),
        "words": words[:limit],
    }


@router.get("/cognitive/transparency")
async def get_cognitive_transparency(limit: int = 10):
    """Return recent transparency reports showing what the system learned."""
    if interaction_orchestrator:
        reports = interaction_orchestrator.transparency.last_reports(n=limit)
        return {
            "reports": [r.to_dict() for r in reports],
            "total": len(interaction_orchestrator.transparency._reports),
        }
    return {"reports": [], "total": 0}


@router.get("/cognitive/transparency/stats")
async def get_transparency_stats():
    """Return aggregate stats from the InteractionOrchestrator."""
    if interaction_orchestrator:
        stats = interaction_orchestrator.get_stats()
        recent = interaction_orchestrator.recent_experiences(n=5)
        return {"stats": stats, "recent_experiences": recent}
    return {"stats": {}, "recent_experiences": []}


@router.get("/cognitive/experiences")
async def get_recent_experiences(limit: int = 10):
    """Return recent experiences processed by the InteractionOrchestrator."""
    if interaction_orchestrator:
        return {
            "experiences": interaction_orchestrator.recent_experiences(n=limit),
            "total": len(interaction_orchestrator._history),
        }
    return {"experiences": [], "total": 0}


# ── Abstract Reasoning Layer (ARL) ──

class AbstractRunRequest(BaseModel):
    items: List[Dict[str, Any]] = []
    source: str = "api"
    submit: bool = False


@router.get("/abstract/state")
async def abstract_state():
    """Stato e statistiche del livello di astrazione concettuale."""
    if abstract_reasoning_layer is None:
        return {"available": False}
    return {
        "available": True,
        **abstract_reasoning_layer.stats(),
    }


@router.get("/abstract/concepts")
async def abstract_concepts(limit: int = 20):
    """Ultimi concetti astratti generati (candidati, non conoscenza validata)."""
    if abstract_reasoning_layer is None:
        return {"concepts": [], "total": 0}
    recent = abstract_reasoning_layer.recent(limit=limit)
    return {
        "concepts": [c.render() for c in reversed(recent)],
        "total": len(abstract_reasoning_layer.history),
    }


@router.post("/abstract/run")
async def abstract_run(request: AbstractRunRequest):
    """Esegue l'astrazione su elementi informativi e, se richiesto, sottopone
    i concetti come candidati (ARL → CandidateKnowledgeStore → Validazione).

    Non scrive mai direttamente nel Knowledge Graph.
    """
    if abstract_reasoning_layer is None:
        raise HTTPException(status_code=503, detail="Abstract Reasoning Layer unavailable")
    if not request.items:
        return {"concepts": [], "submission": {}, "message": "nessun elemento informativo"}
    concepts = abstract_reasoning_layer.abstract(request.items, source=request.source)
    submission = {}
    if request.submit and concepts:
        acquisition = getattr(_sm, "acquisition", None)
        submission = abstract_reasoning_layer.submit(acquisition, concepts, source=request.source)
        _sm.mark_dirty()
    return {
        "concepts": [c.render() for c in concepts],
        "concept_count": len(concepts),
        "submission": submission,
    }


# ── Cognitive Problem Solver (CPS) ───────────────────────────────────────────

class ProblemSolveRequest(BaseModel):
    problem: str
    source: str = "api"
    submit: bool = False


class ProblemValidateRequest(BaseModel):
    hypothesis_id: str
    outcome: float
    source: str = "api"
    submit_validated: bool = False


@router.get("/problem/state")
async def problem_state():
    """Stato e statistiche del Cognitive Problem Solver."""
    if cognitive_problem_solver is None:
        return {"available": False}
    return {
        "available": True,
        **cognitive_problem_solver.stats(),
    }


@router.get("/problem/hypotheses")
async def problem_hypotheses(limit: int = 20):
    """Ultime ipotesi di soluzione generate (candidate solutions)."""
    if cognitive_problem_solver is None:
        return {"hypotheses": [], "total": 0}
    recent = cognitive_problem_solver.recent_hypotheses(limit=limit)
    return {
        "hypotheses": list(reversed(recent)),
        "total": len(cognitive_problem_solver.hypotheses),
    }


@router.post("/problem/solve")
async def problem_solve(request: ProblemSolveRequest):
    """Esegue l'intera pipeline di problem solving del CPS.

    Pipeline: Understanding → ARL → Hypothesis Generator → World Model
    Simulation → Reasoning Engine → Executive Decision. Le ipotesi generate
    restano candidate solutions: nessuna conoscenza senza verifica.
    """
    if cognitive_problem_solver is None:
        raise HTTPException(status_code=503, detail="Cognitive Problem Solver unavailable")
    if not request.problem.strip():
        raise HTTPException(status_code=422, detail="problem è obbligatorio")
    result = cognitive_problem_solver.solve(
        request.problem, source=request.source, submit=request.submit)
    _sm.mark_dirty()
    return result


@router.post("/problem/validate")
async def problem_validate(request: ProblemValidateRequest):
    """Valida un'ipotesi con l'esito ottenuto.

    Solo esiti verificati (outcome ≥ 0.5) alimentano memoria episodica,
    reasoning memory e plasticità neurale e possono avanzare verso la
    conoscenza consolidata (Candidate Knowledge Store → Validazione).
    """
    if cognitive_problem_solver is None:
        raise HTTPException(status_code=503, detail="Cognitive Problem Solver unavailable")
    result = cognitive_problem_solver.validate(
        request.hypothesis_id, request.outcome,
        source=request.source, submit_validated=request.submit_validated)
    if not result.get("found"):
        raise HTTPException(status_code=404, detail="ipotesi non trovata")
    _sm.mark_dirty()
    return result
