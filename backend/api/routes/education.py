from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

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

acef = acef_engine


def _persist():
    _sm.persist()


@router.get("/education/profile")
async def education_profile(domain: str = Query("")):
    profile = acef.analyze_profile(domain)
    return profile.to_dict()


@router.get("/education/curriculum")
async def education_curriculum(domain: str = Query("")):
    return {"curriculum": acef.get_curriculum(domain)}


class EducationGoalCreateRequest(BaseModel):
    domain: str
    description: str
    target_level: float = 0.8
    priority: float = 0.5
    source: str = "api"


@router.post("/education/goal")
async def education_create_goal(request: EducationGoalCreateRequest):
    goal = acef.create_goal(
        domain=request.domain,
        description=request.description,
        target_level=request.target_level,
        priority=request.priority,
        source=request.source,
    )
    return {"goal": goal.to_dict()}


@router.get("/education/gaps")
async def education_gaps(min_severity: float = Query(0.0)):
    return {"gaps": acef.get_gaps(min_severity)}


class EducationTaskRequest(BaseModel):
    topic: str
    domain: str
    strategy: str = "document_acquisition"


@router.post("/education/task")
async def education_create_task(request: EducationTaskRequest):
    from models.acef_models import LearningStrategy
    strategy = LearningStrategy(request.strategy)
    goal = acef.create_goal(
        domain=request.domain,
        description=f"Study {request.topic}",
        target_level=0.8,
        priority=0.5,
        source="api",
    )
    return {"goal": goal.to_dict(), "task_topic": request.topic, "strategy": strategy.value}


@router.get("/education/progress")
async def education_progress(goal_id: str = Query("")):
    if goal_id:
        return acef.get_progress(goal_id)
    goals = acef.get_goals(active_only=True)
    return {"active_goals": goals}


@router.get("/education/mastery")
async def education_mastery():
    masteries = acef.evaluate_all_mastery()
    return {"mastery": [m.to_dict() for m in masteries]}


@router.get("/education/history")
async def education_history(concept: str = Query("")):
    return {"learning_history": acef.get_learning_history(concept)}


class EducationEvaluateRequest(BaseModel):
    concept: str


@router.post("/education/evaluate")
async def education_evaluate(request: EducationEvaluateRequest):
    mastery = acef.assess_concept(request.concept)
    return {"mastery": mastery.to_dict()}


@router.get("/education/recommendations")
async def education_recommendations():
    return {"recommendations": acef.recommend_next()}


@router.post("/education/tutor")
async def education_tutor(concept: str = Query(...), question: str = Query("")):
    return acef.tutor(concept, question)


@router.get("/education/metrics")
async def education_metrics():
    return acef.get_metrics()


@router.get("/education/state")
async def education_state():
    return acef.get_state()


@router.post("/education/cycle")
async def education_run_cycle(goal_id: str = Query(...)):
    import asyncio
    result = await acef.run_education_cycle(goal_id)
    return result.to_dict()


@router.post("/education/evolve")
async def education_evolve(domain: str = Query("general")):
    adaptations = acef.evolve_curriculum(domain)
    return {"domain": domain, "adaptations": adaptations}


@router.post("/education/detect-gaps")
async def education_detect_gaps():
    gaps = acef.detect_gaps()
    return {"gaps_detected": len(gaps), "gaps": [g.to_dict() for g in gaps]}


@router.get("/education/materials")
async def education_materials(topic: str = Query("")):
    return {"materials": acef.get_materials(topic)}


@router.post("/education/generate-material")
async def education_generate_material(
    topic: str = Query(...),
    domain: str = Query(...),
    material_type: str = Query("exercise"),
):
    material = acef.generate_material(topic, domain, material_type)
    return {"material": material.to_dict()}


@router.post("/education/record-error")
async def education_record_error(concept: str = Query(...), error: str = Query(...)):
    acef.record_error(concept, error)
    return {"status": "recorded"}
