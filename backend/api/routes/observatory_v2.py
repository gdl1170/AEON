from __future__ import annotations

from fastapi import APIRouter

from api.routes._shared import _sm, observatory
from api.routes.observatory import _collect_component_states
from core.live_metrics import fitness, live_metrics

router = APIRouter(prefix="/observatory/v2", tags=["observatory-v2"])


def _cei(comp_state):
    cei = comp_state.get("cei", {}) if isinstance(comp_state, dict) else {}
    return cei if isinstance(cei, dict) else {}


@router.get("/state")
async def get_observatory_state():
    """Observable state, formatted from ONE measurement (core.live_metrics).

    Every number is read from the store that owns it. Before 2026-11-14 this
    route showed total_answers as "knowledge objects", three state fields that
    nobody writes as beliefs and contradictions, and ``1 - total_errors`` (a
    running sum) as accuracy.
    """
    state = _sm.state
    comp_state = observatory.get_comprehensive_state(
        {"components": _collect_component_states(_sm)})
    cei = _cei(comp_state)
    m = live_metrics(_sm)
    fit = fitness(m)
    cand = m["candidates"]
    kg = getattr(_sm, "knowledge_graph", None)
    domains = sorted({str(getattr(n, "node_type", "") or "")
                      for n in (getattr(kg, "nodes", None) or {}).values()} - {""})
    learning = getattr(_sm, "learning", None)
    return {
        "observable": {
            "knowledge": {
                "objects": m["kg_nodes"],
                "validated": m["verified_nodes"],
                "relations": m["kg_edges"],
                "domains": domains,
            },
            "belief": {
                "total": cand["total"],
                "supported": cand["validated"],
                "uncertain": cand["pending"] + cand["conflicting"],
                "rejected": cand["rejected"],
            },
            "understanding": {
                "average_level": (1.0 - m["average_doubt"]) if m["answers"] else None,
                "gaps": m["open_gaps"],
            },
            "answers": {
                "total": m["answers"],
                "questions": m["questions"],
                "accuracy": m["accuracy"],
            },
            "simulation": {
                "total": m["simulations"],
                # No store measures how accurate a simulation was.
                "accuracy": None,
            },
            "metacognition": {
                "known_unknowns": m["open_gaps"],
                "confidence_calibration": m["average_confidence"] if m["answers"] else None,
            },
            "evolution": {
                "learning_events": len(getattr(learning, "events", ()) or ()),
                "growth_index": cei.get("value", 0),
            },
        },
        "full": {
            "neuron_count": m["neurons"],
            "connection_count": m["connections"],
            "total_questions": m["questions"],
            "total_answers": m["answers"],
            "identity_stability": m["identity_stability"],
            "autonomy_phase": getattr(state, "autonomy_phase", "formation").value if hasattr(getattr(state, "autonomy_phase", ""), "value") else str(getattr(state, "autonomy_phase", "formation")),
            "autonomy_level": getattr(state, "autonomy_level", 0),
            "exploration_level": getattr(state, "exploration_level", 0),
        },
        "fitness": {**fit, "knowledge_growth": m["knowledge_growth"]},
        "growth": {
            "cgi": cei.get("value", 0),
            "dimensions": cei.get("dimensions", {}),
        },
        "metrics": m,
    }


@router.get("/knowledge")
async def get_knowledge(object_id: str = ""):
    kg = getattr(_sm, "knowledge_graph", None)
    consolidation = getattr(getattr(_sm, "cognitive_router", None),
                            "_semantic_memory", None)
    if kg is None:
        return {"objects": [], "detail": {}}
    _tier_map = {}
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
    """Beliefs are the candidates under evaluation, by lifecycle state."""
    cand = live_metrics(_sm)["candidates"]
    return {
        "total": cand["total"],
        "supported": cand["validated"],
        "hypotheses": cand["pending"],
        "conflicting": cand["conflicting"],
        "rejected": cand["rejected"],
        "detail": dict(cand),
        "definition": "CandidateStore population by lifecycle state",
    }


@router.get("/beliefs/{belief_id}")
async def get_belief_by_id(belief_id: str):
    return {"id": belief_id, "detail": {}}


@router.get("/understanding/{object_id}")
async def get_understanding(object_id: str = ""):
    m = live_metrics(_sm)
    return {
        "level": (1.0 - m["average_doubt"]) if m["answers"] else None,
        "gaps": m["open_gaps"],
    }


@router.get("/simulations")
async def get_simulations(scenario_id: str = ""):
    simulation = getattr(_sm, "simulation", None)
    recent = []
    if simulation is not None and hasattr(simulation, "get_state"):
        recent = list((simulation.get_state() or {}).get("recent_simulations") or [])
    return {
        "total": live_metrics(_sm)["simulations"],
        # No store measures how accurate a simulation was: not a number.
        "accuracy": None,
        "scenarios": recent,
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
    m = live_metrics(_sm)
    fit = fitness(m)
    state = _sm.state
    return {
        "cgi": fit["overall"],
        "dimensions": {
            "knowledge": m["knowledge_growth"],
            "stability": m["identity_stability"],
            "autonomy": getattr(state, "autonomy_level", 0),
        },
        "definitions": fit["definitions"],
        "history_length": 0,
    }


@router.get("/metrics/dimensions")
async def get_dimension_metrics():
    m = live_metrics(_sm)
    fit = fitness(m)
    cand = m["candidates"]
    return {
        "knowledge_objects": m["kg_nodes"],
        "knowledge_validated": m["verified_nodes"],
        "beliefs_total": cand["total"],
        "beliefs_supported": cand["validated"],
        "understanding_level": fit["understanding_depth"],
        "understanding_gaps": m["open_gaps"],
        "prediction_accuracy": fit["prediction_accuracy"],
        "calibration_error": m["average_doubt"] if m["answers"] else None,
        "fitness_overall": fit["overall"],
        "identity_stability": m["identity_stability"],
        "evo_events": m["questions"],
        # No store measures a learning rate: not a number.
        "learning_rate": None,
        "definitions": {**m["definitions"], **fit["definitions"]},
    }


@router.get("/growth-index")
async def get_growth_index():
    m = live_metrics(_sm)
    fit = fitness(m)
    state = _sm.state
    return {
        "cgi": fit["overall"],
        "dimension_growth": {
            "knowledge": m["knowledge_growth"],
            "stability": m["identity_stability"],
            "autonomy": getattr(state, "autonomy_level", 0),
        },
        "history": 0,
    }
