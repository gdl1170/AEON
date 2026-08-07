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




@router.get("/memory/query")
async def cmc_query(q: str = Query(...), top_k: int = Query(5)):
    emb = engine.embed_text(q)
    result = cmc.query(q, emb, top_k=top_k)
    return result


@router.post("/memory/store")
async def cmc_store(content: str = Query(...),
                     memory_type: str = Query("semantic"),
                     confidence: float = Query(0.5),
                     importance: float = Query(0.5),
                     source_type: str = Query(""),
                     source_location: str = Query("")):
    from models.cmc_models import MemoryType
    entry = cmc.store(content, MemoryType(memory_type), confidence, importance,
                       source_type, source_location)
    return {"entry": entry.to_dict()}


@router.get("/memory/retrieve")
async def cmc_retrieve(q: str = Query(...), top_k: int = Query(10),
                        min_confidence: float = Query(0.0),
                        include_latent: bool = Query(True)):
    results = cmc.retrieve(q, top_k=top_k, min_confidence=min_confidence,
                           include_latent=include_latent)
    return {"results": results, "count": len(results)}


@router.get("/memory/latent")
async def cmc_latent(activation: str = Query("")):
    from models.cmc_models import MemoryActivationState
    state = None
    if activation:
        state = MemoryActivationState(activation)
    return {"forgotten_memories": cmc.get_forgotten(state),
            "distribution": cmc.get_memory_states()}


@router.get("/memory/states")
async def cmc_memory_states():
    return {"states": cmc.get_memory_states()}


@router.post("/memory/reactivate")
async def cmc_reactivate(entry_id: str = Query(...), reason: str = Query("new_information")):
    ok = cmc.reactivate(entry_id, reason)
    if not ok:
        raise HTTPException(404, "Entry not found")
    return {"reactivated": ok, "reason": reason}


@router.post("/memory/epistemic/store")
async def cmc_epistemic_store(content: str = Query(...),
                               memory_type: str = Query("semantic"),
                               confidence: float = Query(0.5),
                               importance: float = Query(0.5),
                               origin_question: str = Query(""),
                               context: str = Query(""),
                               epistemic_status: str = Query("unverified")):
    from models.cmc_models import EpistemicStatus, MemoryType
    result = cmc.store_epistemic(
        content, MemoryType(memory_type), confidence, importance,
        origin_question=origin_question, context=context,
        epistemic_status=EpistemicStatus(epistemic_status),
    )
    return result


@router.post("/memory/epistemic/classify")
async def cmc_epistemic_classify(content: str = Query(...)):
    from models.cmc_models import EpistemicStatus
    tokens = [w.lower() for w in content.split() if w.isalpha()]
    text = f" {content.lower()} "
    status = EpistemicStatus.UNVERIFIED
    if any(w in tokens for w in ("verified", "confirmed", "proven", "known", "certain")):
        status = EpistemicStatus.VERIFIED
    elif any(w in tokens for w in ("observed", "saw", "witnessed", "measured", "tested")):
        status = EpistemicStatus.OBSERVATION
    elif any(w in tokens for w in ("hypothesis", "assume", "suggest", "possible", "could")):
        status = EpistemicStatus.HYPOTHESIS
    elif any(w in tokens for w in ("think", "believe", "feel", "guess", "maybe", "perhaps")):
        status = EpistemicStatus.OPINION
    elif any(mark in text for mark in (" i prefer ", " i like ", " i love ", " i hate ",
                                       " i want ", " i enjoy ", " my favourite ", " my favorite ")):
        status = EpistemicStatus.PREFERENCE
    return {
        "content": content[:200],
        "epistemic_status": status.value,
        "requires_confirmation": EpistemicStatus.requires_confirmation(status),
    }


@router.post("/memory/context")
async def cmc_add_context(entry_id: str = Query(...), context: str = Query(...)):
    ok = cmc.add_context(entry_id, context)
    if not ok:
        raise HTTPException(404, "Entry not found")
    return {"success": ok}


@router.get("/memory/concepts/understanding")
async def cmc_concept_understanding(concept: str = Query("")):
    if concept:
        return {"concept": cmc.get_concept_understanding(concept)}
    return {"concepts": cmc.get_all_concepts_understanding()}


@router.get("/memory/concepts/relations")
async def cmc_concept_relations(concept: str = Query(...)):
    return {"relations": cmc.get_concept_relations(concept)}


@router.get("/memory/relations")
async def cmc_relations(entry_id: str = Query(""), top: int = Query(10)):
    return {"relations": cmc.get_temporal_relations(entry_id, top)}


@router.get("/memory/relations/change_points")
async def cmc_change_points(concept: str = Query(""), limit: int = Query(20)):
    return {"change_points": cmc.get_change_points(concept, limit)}


@router.get("/memory/working")
async def cmc_working():
    return {"working_memory": cmc.working_list()}


@router.post("/memory/working/set")
async def cmc_working_set(content: str = Query(...),
                           context: str = Query(""),
                           confidence: float = Query(0.5),
                           ttl: float = Query(300.0)):
    sid = cmc.working_set(content, context, confidence, ttl)
    return {"slot_id": sid}


@router.get("/memory/working/get")
async def cmc_working_get(slot_id: str = Query(...)):
    slot = cmc.working_get(slot_id)
    if slot is None:
        raise HTTPException(404, "Working memory slot not found or expired")
    return {"slot": slot}


@router.post("/memory/working/clear")
async def cmc_working_clear():
    count = cmc.working_clear()
    return {"cleared": count}


@router.post("/memory/validate")
async def cmc_validate(content: str = Query(...),
                        source_type: str = Query(""),
                        confidence: float = Query(0.5)):
    result = cmc.validate(content, source_type, confidence)
    return {"validation": result.to_dict()}


@router.get("/memory/gaps")
async def cmc_gaps(q: str = Query(...)):
    emb = engine.embed_text(q)
    gap = cmc.detect_gaps(q, emb)
    return {"gap": gap.to_dict() if gap else None}


@router.post("/memory/consolidate")
async def cmc_consolidate(min_importance: float = Query(0.3)):
    result = cmc.consolidate(min_importance)
    return {"result": result}


@router.post("/memory/forget")
async def cmc_forget(threshold: float = Query(0.15)):
    result = cmc.forget(threshold)
    return {"forgotten": result}


@router.post("/memory/decay")
async def cmc_decay():
    affected = cmc.decay_step()
    return {"entries_affected": affected}


@router.get("/memory/provenance")
async def cmc_provenance(entry_id: str = Query(...)):
    trace = cmc.trace_source(entry_id)
    if trace is None:
        raise HTTPException(404, "Entry not found")
    return {"provenance": trace}


@router.get("/memory/conflicts")
async def cmc_conflicts(unresolved_only: bool = Query(False)):
    return {"conflicts": cmc.get_conflicts(unresolved_only)}


@router.post("/memory/conflicts/resolve")
async def cmc_resolve_conflict(conflict_id: str = Query(...),
                                resolution: str = Query("keep_existing"),
                                preferred_entry: str = Query("")):
    from models.cmc_models import ConflictResolutionType
    ok = cmc.resolve_conflict(conflict_id, ConflictResolutionType(resolution), preferred_entry or None)
    return {"success": ok}


@router.get("/memory/history")
async def cmc_history(limit: int = Query(50)):
    return {"history": cmc.get_history(limit)}


@router.get("/memory/state")
async def cmc_state():
    if cmc is None:
        return {"metrics": {}, "working_slots": 0, "semantic_entries": 0,
                "episodic_entries": 0, "concept_entries": 0, "conflicts": 0,
                "unresolved_conflicts": 0}
    return cmc.get_state()


@router.get("/memory/summary")
async def cmc_summary():
    return cmc.get_memory_summary()


@router.get("/memory/metrics")
async def cmc_metrics():
    return cmc.metrics.to_dict()
