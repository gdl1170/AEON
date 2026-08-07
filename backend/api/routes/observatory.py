from __future__ import annotations

import logging
import time
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel

from api.routes._shared import (
    _sm, engine, memory, learning, ontology, knowledge_graph,
    reasoning_engine, attention, simulation_engine,
    meta_cognition, value_system, goal_generator, decision_engine,
    creative_synthesis, social_cognition, narrative_identity,
    cognitive_economy, global_workspace, observatory,
    cre, orchestrator_v2,
    meta, evaluator, budget, identity, state,
    reasoning, simulation, autonomy, exploration, progression,
    self_model, goal_manager, world_model, curiosity_engine, motivation,
    reflection, knowledge_validation, time_engine, experience_engine,
    stability_engine, maturity_engine, truth_engine, coherence_engine,
    runtime, scheduler, message_bus, thought_engine,
    semantic_graph, language_cognition, language_generator, language_learning,
    internal_language, concept_formation, concept_space,
    internal_representation, multilingual_mapper, semantic_language_engine,
    language_acquisition, grammar_engine, language_state,
    language_evolution_state, reality_alignment, concept_emergence,
    dynamic_concept_space, meta_learning, evolution_controller,
    knowledge_generation, user_model, user_interface, explanation_engine,
    neural_specialization, neural_plasticity, neural_population,
    concept_space_engine, language_evolution, self_organization,
    collective_intelligence, cognitive_state, validation,
    kacf_engine, kacf_orchestrator, acef_engine, cmc, fabric,
    fabric_runtime, services, cognitive_cycle,
)

log = logging.getLogger("aeon")
router = APIRouter()


class ProvenanceQuery(BaseModel):
    query: str


@router.get("/observatory/state")
async def observatory_state():
    module_states = {}
    for mod_name, mod in _sm.modules.items():
        if hasattr(mod, "get_state"):
            try:
                module_states[mod_name] = mod.get_state()
            except Exception:
                module_states[mod_name] = {}
    return observatory.get_comprehensive_state({"components": module_states})


@router.get("/observatory/cei")
async def observatory_cei():
    module_states = {}
    for mod_name, mod in _sm.modules.items():
        if hasattr(mod, "get_state"):
            try:
                module_states[mod_name] = mod.get_state()
            except Exception:
                module_states[mod_name] = {}
    return observatory.compute_cei({"components": module_states})


@router.get("/observatory/timeline")
async def observatory_timeline(limit: int = Query(default=100, le=500),
                                component: Optional[str] = None,
                                event_type: Optional[str] = None):
    events = observatory.events.query(
        component=component, event_type=event_type, limit=limit,
    )
    return {"events": [e.to_dict() for e in events], "total": len(events)}


@router.get("/observatory/events/{component}")
async def observatory_component_events(component: str, limit: int = Query(default=50, le=200)):
    events = observatory.events.get_events_by_component(component, limit)
    return {"component": component, "events": [e.to_dict() for e in events]}


@router.get("/observatory/health")
async def observatory_health():
    module_states = {}
    for mod_name, mod in _sm.modules.items():
        if hasattr(mod, "get_state"):
            try:
                module_states[mod_name] = mod.get_state()
            except Exception:
                module_states[mod_name] = {}
    health = observatory.compute_health({"components": module_states})
    suggestions = observatory.get_optimization_suggestions(health)
    return {
        "health": [h.to_dict() for h in health],
        "suggestions": suggestions,
    }


@router.get("/observatory/metrics")
async def observatory_metrics():
    return observatory.events.get_statistics()


@router.get("/observatory/cognitive-metrics")
async def observatory_cognitive_metrics():
    """The 5 minimum scientific metrics (prediction error, calibration,
    revision accuracy, provenance completeness, forgetting) readable from
    the Observatory, as required by the cognitive-cycle spec."""
    metrics = observatory.get_cognitive_metrics()
    if not metrics and cognitive_cycle is not None:
        metrics = cognitive_cycle.get_metrics()
    return {"metrics": metrics, "source": "cognitive_cycle"}


@router.get("/events/statistics")
async def event_bus_statistics():
    return services.event_bus.get_statistics()


@router.get("/observatory/trajectories")
async def observatory_trajectories():
    return {"trajectories": observatory.get_all_trajectories()}


@router.get("/observatory/trajectory/{component}")
async def observatory_component_trajectory(component: str, limit: int = Query(default=100, le=500)):
    return observatory.get_trajectory(component, limit)


@router.get("/observatory/heatmap")
async def observatory_heatmap():
    return {"heatmap": observatory.get_heat_map()}


@router.post("/observatory/provenance")
async def observatory_provenance(req: ProvenanceQuery):
    return observatory.get_knowledge_provenance(
        req.query,
        reasoning_engine=_sm.reasoning_engine,
        ontology=_sm.ontology,
        knowledge_graph=_sm.knowledge_graph,
    )


@router.post("/observatory/event")
async def observatory_publish_event(component: str = Query(...),
                                     event_type: str = Query(...),
                                     impact_score: float = Query(default=0.0)):
    eid = observatory.record_event(component, event_type, impact_score=impact_score)
    return {"event_id": eid}


@router.get("/observatory/snapshots")
async def observatory_snapshots():
    return {"snapshots": [s.to_dict() for s in observatory.snapshots]}


@router.post("/observatory/snapshot")
async def observatory_record_snapshot(label: str = Query(...)):
    module_states = {}
    for mod_name, mod in _sm.modules.items():
        if hasattr(mod, "get_state"):
            try:
                module_states[mod_name] = mod.get_state()
            except Exception:
                module_states[mod_name] = {}
    sid = observatory.record_snapshot(label, module_states)
    return {"snapshot_id": sid}


@router.get("/observatory")
async def observatory_index():
    return {
        "name": "AEON Evolution Observatory",
        "version": "1.1",
        "description": "Cognitive evolution measurement and analysis system",
        "endpoints": [
            "/observatory/state", "/observatory/cei", "/observatory/timeline",
            "/observatory/health", "/observatory/metrics",
            "/observatory/cognitive-metrics", "/observatory/trajectories",
            "/observatory/heatmap", "/observatory/provenance", "/observatory/snapshots",
            "/observatory/compare", "/observatory/replay/{response_id}",
            "/observatory/explain", "/observatory/export",
            "/observatory/cei/history",
        ],
    }


@router.get("/observatory/replay/{response_id}")
async def observatory_replay(response_id: str):
    return observatory.build_replay(response_id)


@router.get("/observatory/compare")
async def observatory_compare(snapshot_a: str = Query(...), snapshot_b: str = Query(...)):
    result = observatory.compare_snapshots(snapshot_a, snapshot_b)
    if not result.get("valid"):
        raise HTTPException(404, result.get("error", "Snapshots not found"))
    return result


@router.get("/observatory/cei/history")
async def observatory_cei_history(limit: int = Query(default=100, le=1000)):
    history = observatory.get_cei_history(limit)
    return {"history": history, "count": len(history)}


@router.get("/observatory/explain")
async def observatory_explain(component: Optional[str] = None,
                               snapshot_a: Optional[str] = None):
    if component:
        return observatory.explain_change(component, since_snapshot_id=snapshot_a)
    return observatory.explain_cei_change()


@router.get("/observatory/semantic-retrieval")
async def observatory_semantic_retrieval():
    srv = getattr(_sm, "semantic_relevance_validator", None)
    metrics = observatory.get_srv_metrics()
    traces = []
    if srv and hasattr(srv, "traces"):
        traces = [t.to_dict() for t in srv.traces[-20:]]

    dashboard = {
        "metrics": metrics,
        "recent_validations": traces,
        "summary": {
            "semantic_retrieval_accuracy": metrics.get("semantic_retrieval_accuracy", 0),
            "wrong_domain_retrieval_rate": metrics.get("wrong_domain_retrieval_rate", 0),
            "average_score": metrics.get("avg_domain_score", 0),
            "rejected_retrieval_count": metrics.get("total_rejected", 0),
            "automatic_retry_count": metrics.get("total_retries", 0),
            "domain_alignment_accuracy": metrics.get("semantic_retrieval_accuracy", 0),
            "concept_overlap_average": metrics.get("avg_concept_overlap", 0),
            "reasoning_blocked_count": metrics.get("reasoning_blocked", 0),
        },
    }
    return dashboard


@router.get("/observatory/export")
async def observatory_export(format: str = Query(default="json"),
                              type: str = Query(default="full", alias="export_type"),
                              filename: Optional[str] = None):
    if format == "csv":
        content = observatory.export_csv(type)
        media = "text/csv"
        ext = "csv"
    else:
        content = observatory.export_json(type)
        media = "application/json"
        ext = "json"
    fname = filename or f"aeon_observatory_{type}_{int(time.time())}.{ext}"
    return Response(content=content, media_type=media,
                    headers={"Content-Disposition": f"attachment; filename={fname}"})


# ── Neural plasticity views (additive) ──────────────────────────────────────


def _plasticity_service():
    return getattr(_sm, "network_evolution", None)


@router.get("/observatory/neural-evolution")
async def neural_evolution_state():
    """Evolution state of every neural network (experience, updates,
    metrics, version, last learning)."""
    svc = _plasticity_service()
    if svc is None:
        return {"enabled": False, "networks": {}}
    return svc.get_state()


@router.get("/observatory/neural-evolution/{network_id}")
async def neural_network_state(network_id: str):
    """Evolution state of a single neural network."""
    svc = _plasticity_service()
    if svc is None:
        raise HTTPException(status_code=404, detail="Plasticity service not available")
    st = svc.get_network_state(network_id)
    if st is None:
        raise HTTPException(status_code=404, detail=f"Unknown network: {network_id}")
    return st


@router.get("/observatory/neural-updates")
async def neural_update_history(limit: int = Query(default=100, ge=1, le=500)):
    """Chronology of network updates (knowledge-driven)."""
    svc = _plasticity_service()
    if svc is None:
        return {"records": []}
    return {"records": svc.get_update_history(limit=limit)}


@router.get("/observatory/competence-progression")
async def competence_progression():
    """Progression of competences across networks."""
    svc = _plasticity_service()
    if svc is None:
        return {}
    return svc.get_competence_progression()


@router.get("/observatory/learning-progression")
async def learning_progression():
    """Learning trend: cumulative knowledge-driven updates over time."""
    svc = _plasticity_service()
    if svc is None:
        return {"windows": {}, "total": 0}
    return svc.get_learning_progression()


@router.get("/observatory/knowledge-network-relations")
async def knowledge_network_relations(limit: int = Query(default=100, ge=1, le=500)):
    """Traceability: which knowledge adapted which network, when, and
    which metrics changed."""
    svc = _plasticity_service()
    if svc is None:
        return {"records": []}
    return {"records": svc.get_knowledge_network_relations(limit=limit)}
