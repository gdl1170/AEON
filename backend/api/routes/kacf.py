from __future__ import annotations

import logging
from typing import Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query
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
)

log = logging.getLogger("aeon")
router = APIRouter()


def _persist():
    _sm.persist()


class KACFAcquireRequest(BaseModel):
    content: str
    source_type: str = "document"
    source_location: str = ""


class KACFAcquireFileRequest(BaseModel):
    file_id: str


class KACFValidateRequest(BaseModel):
    item_id: str


class KACFImplementRequest(BaseModel):
    proposal_id: str


@router.post("/kacf/acquire")
async def kacf_acquire(request: KACFAcquireRequest):
    result = kacf_orchestrator.acquire_document(
        content=request.content,
        source_location=request.source_location,
        source_type=request.source_type,
    )
    _persist()
    return result


@router.post("/kacf/acquire-file")
async def kacf_acquire_file(request: KACFAcquireFileRequest):
    results = kacf_orchestrator.acquire_from_file(request.file_id)
    _persist()
    return {"items": results, "total": len(results)}


@router.post("/kacf/acquire-structured")
async def kacf_acquire_structured(data: Dict, source_location: str = ""):
    result = kacf_orchestrator.add_structured_knowledge(data, source_location)
    _persist()
    return result


@router.post("/kacf/acquire-web")
async def kacf_acquire_web(content: str = Query(...), url: str = Query(...),
                           confidence: float = Query(0.5)):
    result = kacf_orchestrator.add_web_knowledge(content, url, confidence)
    _persist()
    return result


@router.post("/kacf/acquire-simulation")
async def kacf_acquire_simulation(hypothesis: str = Query(...),
                                  outcome: str = Query(...),
                                  confidence: float = Query(0.5)):
    result = kacf_orchestrator.add_simulation_knowledge(hypothesis, outcome, confidence)
    _persist()
    return result


@router.post("/kacf/validate")
async def kacf_validate_item(request: KACFValidateRequest):
    item = kacf_engine.get_item(request.item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    status = kacf_engine.validate(request.item_id)
    _persist()
    return {"item_id": request.item_id, "validation_status": status.value if status else "unknown"}


@router.post("/kacf/consolidate")
async def kacf_consolidate(item_id: str = Query(...)):
    importance = kacf_engine.consolidate(item_id)
    _persist()
    return {"item_id": item_id, "importance": round(importance, 3)}


@router.post("/kacf/pipeline")
async def kacf_run_pipeline(request: KACFAcquireRequest):
    result = kacf_orchestrator.acquire_document(
        content=request.content,
        source_location=request.source_location,
        source_type=request.source_type,
    )
    if "error" in result:
        raise HTTPException(status_code=500, detail=result["error"])
    _persist()
    return result


@router.get("/kacf/items")
async def kacf_list_items(
    phase: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    limit: int = Query(50),
):
    data = kacf_orchestrator.get_knowledge_items(phase, status, limit)
    return data


@router.get("/kacf/concepts")
async def kacf_list_concepts(limit: int = Query(50)):
    return kacf_orchestrator.get_concepts(limit)


@router.get("/kacf/metrics")
async def kacf_metrics():
    return kacf_engine.get_metrics()


@router.get("/kacf/quality")
async def kacf_quality():
    return kacf_engine.get_quality_metrics()


@router.post("/kacf/reflect")
async def kacf_reflect():
    report = kacf_engine.reflect()
    _persist()
    return report.to_dict()


@router.post("/kacf/forget")
async def kacf_forget(threshold: float = Query(0.15), aggressive: bool = Query(False)):
    results = kacf_engine.active_forgetting(threshold, aggressive)
    _persist()
    return results


@router.post("/kacf/learn")
async def kacf_learn():
    learning = kacf_engine.learn_from_experience()
    _persist()
    return learning


@router.post("/kacf/propose-capabilities")
async def kacf_propose_capabilities():
    proposals = kacf_engine.propose_capabilities()
    return {"proposals": proposals, "total": len(proposals)}


@router.post("/kacf/implement-capability")
async def kacf_implement_capability(request: KACFImplementRequest):
    result = kacf_orchestrator.implement_capability(request.proposal_id)
    _persist()
    return result


@router.get("/kacf/capabilities")
async def kacf_capabilities(implemented_only: bool = Query(False)):
    proposals = kacf_engine.get_capability_proposals(implemented_only)
    return {"proposals": proposals, "total": len(proposals)}


@router.post("/kacf/cycle")
async def kacf_run_cycle(aggressive_forgetting: bool = Query(False)):
    results = kacf_engine.run_periodic_cycle(aggressive_forgetting)
    _persist()
    return results


@router.post("/kacf/record-interaction")
async def kacf_record_interaction(
    question: str = Query(...),
    answer: str = Query(...),
    outcome: float = Query(0.5),
    context: str = Query(""),
    feedback: Optional[float] = Query(None),
):
    result = kacf_orchestrator.record_interaction(
        question, answer, outcome, context, feedback,
    )
    _persist()
    return result


@router.get("/kacf/experiences")
async def kacf_experiences(limit: int = Query(20)):
    return kacf_orchestrator.get_experiences(limit)


@router.get("/kacf/reflections")
async def kacf_reflections(limit: int = Query(10)):
    return kacf_orchestrator.get_reflection_history(limit)


@router.get("/kacf/cycles")
async def kacf_cycles(limit: int = Query(10)):
    return kacf_orchestrator.get_cycle_history(limit)


@router.get("/kacf/status")
async def kacf_status():
    return kacf_orchestrator.get_pipeline_status()


@router.get("/kacf/item/{item_id}")
async def kacf_get_item(item_id: str):
    item = kacf_engine.get_item(item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    return item.to_dict()
