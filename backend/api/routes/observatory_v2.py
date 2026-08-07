from __future__ import annotations
import time
from typing import Optional
from fastapi import APIRouter, Query
from api.routes._shared import _sm, observatory

router = APIRouter(prefix="/observatory/v2", tags=["observatory-v2"])


@router.get("/state")
async def get_observatory_state():
    state = _sm.state
    components = {}
    for mod_name, mod in _sm.modules.items():
        if hasattr(mod, "get_state"):
            try:
                components[mod_name] = mod.get_state()
            except Exception:
                components[mod_name] = {}
    comp_state = observatory.get_comprehensive_state({"components": components})
    return {
        "observable": {
            "knowledge": {
                "objects": getattr(state, "total_answers", 0),
                "validated": getattr(state, "validated_knowledge_count", 0),
                "domains": [],
            },
            "belief": {
                "total": getattr(state, "total_concepts_formed", 0),
                "supported": getattr(state, "validated_knowledge_count", 0),
                "uncertain": getattr(state, "active_contradictions", 0),
            },
            "understanding": {
                "average_level": 1.0 - getattr(state, "average_doubt", 0.5),
                "gaps": 0,
            },
            "simulation": {
                "total": getattr(state, "total_simulations", 0),
                "accuracy": 1.0 - getattr(state, "total_errors", 0),
            },
            "metacognition": {
                "known_unknowns": getattr(state, "active_contradictions", 0),
                "confidence_calibration": getattr(state, "average_confidence", 0.5),
            },
            "evolution": {
                "learning_events": getattr(state, "total_questions", 0),
                "growth_index": comp_state.get("cei", {}).get("composite", 0),
            },
        },
        "full": {
            "neuron_count": getattr(state, "neuron_count", 0),
            "connection_count": getattr(state, "connection_count", 0),
            "total_questions": getattr(state, "total_questions", 0),
            "identity_stability": getattr(state, "identity_stability", 1.0),
            "autonomy_phase": getattr(state, "autonomy_phase", "formation").value if hasattr(getattr(state, "autonomy_phase", ""), "value") else str(getattr(state, "autonomy_phase", "formation")),
            "autonomy_level": getattr(state, "autonomy_level", 0),
            "exploration_level": getattr(state, "exploration_level", 0),
        },
        "fitness": {
            "overall": 1.0 - getattr(state, "total_errors", 0),
            "knowledge_growth": getattr(comp_state, "knowledge_growth", 0) if isinstance(comp_state, dict) else 0,
        },
        "growth": {
            "cgi": comp_state.get("cei", {}).get("composite", 0) if isinstance(comp_state, dict) else 0,
            "dimensions": comp_state.get("cei", {}).get("dimensions", {}) if isinstance(comp_state, dict) else {},
        },
    }


@router.get("/knowledge")
async def get_knowledge(object_id: str = ""):
    kg = getattr(_sm, "knowledge_graph", None)
    consolidation = getattr(getattr(_sm, "cognitive_router", None),
                            "_semantic_memory", None)
    if kg is None:
        return {"objects": [], "detail": {}}
    tier_map = {}
    if consolidation is not None and hasattr(consolidation, "_consolidation"):
        tier_for = consolidation._consolidation.tier_for
    else:
        tier_for = None
    objects = []
    for node in kg.nodes.values():
        score = getattr(node, "consolidation_score", 0.0)
        if tier_for is not None:
            tier = tier_for(score).value
        else:
            tier = "short_term" if score >= 0.5 else "candidate"
        edges = kg.get_edges(node.id)
        objects.append({
            "name": node.label,
            "knowledge_level": "validated" if tier == "long_term"
                              else "confirmed" if tier == "short_term" else "candidate",
            "confidence": round(getattr(node, "confidence", 0.5), 3),
            "understanding_level": round(min(1.0, score + 0.1), 3),
            "tier": tier,
            "consolidation": round(score * 100.0, 1),
            "relations": [
                {"target": kg.nodes.get(
                    e.target_id if e.source_id == node.id else e.source_id).label,
                 "type": e.relation_type}
                for e in edges
                if kg.nodes.get(e.target_id if e.source_id == node.id else e.source_id)
            ][:20],
        })
    objects.sort(key=lambda o: o["consolidation"], reverse=True)
    return {"objects": objects[:50], "detail": {"total": len(objects)}}


@router.get("/knowledge/{object_id}")
async def get_knowledge_by_id(object_id: str):
    return {"id": object_id, "detail": {}}


@router.get("/beliefs")
async def get_beliefs(belief_id: str = ""):
    return {"total": getattr(_sm.state, "total_concepts_formed", 0), "detail": {}}


@router.get("/beliefs/{belief_id}")
async def get_belief_by_id(belief_id: str):
    return {"id": belief_id, "detail": {}}


@router.get("/understanding/{object_id}")
async def get_understanding(object_id: str = ""):
    return {
        "level": 1.0 - getattr(_sm.state, "average_doubt", 0.5),
        "gaps": 0,
    }


@router.get("/simulations")
async def get_simulations(scenario_id: str = ""):
    return {
        "total": getattr(_sm.state, "total_simulations", 0),
        "scenarios": [],
    }


@router.get("/simulations/{scenario_id}")
async def get_simulation_by_id(scenario_id: str):
    return {"id": scenario_id}


@router.get("/timeline")
async def get_timeline(limit: int = 50):
    events = observatory.events.query(limit=limit)
    return {"events": [e.to_dict() for e in events]}


@router.get("/events")
async def get_events(limit: int = 100, event_type: str = ""):
    events = observatory.events.query(limit=limit, event_type=event_type or None)
    return {"events": [e.to_dict() for e in events], "total": len(events)}


@router.get("/events/stats")
async def get_event_stats():
    return observatory.events.get_statistics()


@router.get("/growth")
async def get_growth():
    state = _sm.state
    return {
        "cgi": 1.0 - getattr(state, "total_errors", 0),
        "dimensions": {
            "knowledge": getattr(state, "total_concepts_formed", 0) / max(getattr(state, "total_questions", 1), 1),
            "stability": getattr(state, "identity_stability", 1.0),
            "autonomy": getattr(state, "autonomy_level", 0),
        },
        "history_length": 0,
    }


@router.get("/metrics/dimensions")
async def get_dimension_metrics():
    state = _sm.state
    return {
        "knowledge_objects": getattr(state, "total_answers", 0),
        "knowledge_validated": getattr(state, "validated_knowledge_count", 0),
        "beliefs_total": getattr(state, "total_concepts_formed", 0),
        "beliefs_supported": getattr(state, "validated_knowledge_count", 0),
        "understanding_level": 1.0 - getattr(state, "average_doubt", 0.5),
        "understanding_gaps": getattr(state, "active_contradictions", 0),
        "prediction_accuracy": 1.0 - getattr(state, "total_errors", 0),
        "calibration_error": getattr(state, "average_doubt", 0.5),
        "fitness_overall": 1.0 - getattr(state, "total_errors", 0),
        "identity_stability": getattr(state, "identity_stability", 1.0),
        "evo_events": getattr(state, "total_questions", 0),
        "learning_rate": 0.0,
    }


@router.get("/growth-index")
async def get_growth_index():
    state = _sm.state
    return {
        "cgi": 1.0 - getattr(state, "total_errors", 0),
        "dimension_growth": {
            "knowledge": getattr(state, "total_concepts_formed", 0),
            "stability": getattr(state, "identity_stability", 1.0),
            "autonomy": getattr(state, "autonomy_level", 0),
        },
        "history": 0,
    }
