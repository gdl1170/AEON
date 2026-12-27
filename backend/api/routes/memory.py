from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Query

from api.routes._shared import (
    _sm,
    cmc,
    engine,
)
from core.auth import require_poweruser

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
                     source_location: str = Query(""),
                     _user: dict = Depends(require_poweruser)):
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
async def cmc_reactivate(entry_id: str = Query(...), reason: str = Query("new_information"),
                         _user: dict = Depends(require_poweruser)):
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
                               epistemic_status: str = Query("unverified"),
                               _user: dict = Depends(require_poweruser)):
    from models.cmc_models import EpistemicStatus, MemoryType
    result = cmc.store_epistemic(
        content, MemoryType(memory_type), confidence, importance,
        origin_question=origin_question, context=context,
        epistemic_status=EpistemicStatus(epistemic_status),
    )
    return result


@router.post("/memory/epistemic/classify")
async def cmc_epistemic_classify(content: str = Query(...),
                                 _user: dict = Depends(require_poweruser)):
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
async def cmc_add_context(entry_id: str = Query(...), context: str = Query(...),
                          _user: dict = Depends(require_poweruser)):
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
                           ttl: float = Query(300.0),
                           _user: dict = Depends(require_poweruser)):
    sid = cmc.working_set(content, context, confidence, ttl)
    return {"slot_id": sid}


@router.get("/memory/working/get")
async def cmc_working_get(slot_id: str = Query(...)):
    slot = cmc.working_get(slot_id)
    if slot is None:
        raise HTTPException(404, "Working memory slot not found or expired")
    return {"slot": slot}


@router.post("/memory/working/clear")
async def cmc_working_clear(_user: dict = Depends(require_poweruser)):
    count = cmc.working_clear()
    return {"cleared": count}


@router.post("/memory/validate")
async def cmc_validate(content: str = Query(...),
                        source_type: str = Query(""),
                        confidence: float = Query(0.5),
                        _user: dict = Depends(require_poweruser)):
    result = cmc.validate(content, source_type, confidence)
    return {"validation": result.to_dict()}


@router.get("/memory/gaps")
async def cmc_gaps(q: str = Query(...)):
    emb = engine.embed_text(q)
    gap = cmc.detect_gaps(q, emb)
    return {"gap": gap.to_dict() if gap else None}


@router.post("/memory/consolidate")
async def cmc_consolidate(min_importance: float = Query(0.3),
                          _user: dict = Depends(require_poweruser)):
    result = cmc.consolidate(min_importance)
    return {"result": result}


@router.post("/memory/forget")
async def cmc_forget(threshold: float = Query(0.15),
                     _user: dict = Depends(require_poweruser)):
    result = cmc.forget(threshold)
    return {"forgotten": result}


@router.post("/memory/decay")
async def cmc_decay(_user: dict = Depends(require_poweruser)):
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
                                preferred_entry: str = Query(""),
                                _user: dict = Depends(require_poweruser)):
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
    # ``episodic_entries`` is the controller's own (unused) store; the events
    # AEON records live in EpisodicMemory.
    return {**cmc.get_state(), "episodic_events": _sm.episodic_memory.stats()["total"]}


@router.get("/memory/summary")
async def cmc_summary():
    return cmc.get_memory_summary()


@router.get("/memory/metrics")
async def cmc_metrics():
    return cmc.metrics.to_dict()


# ── F5: observable memory maturation + cognitive reactivation ────────────────


@router.get("/memory/maturation/{entry_id}")
async def cmc_maturation(entry_id: str):
    """READ-ONLY: observable maturation state + history of a memory item."""
    return cmc.maturation_state(entry_id)


@router.get("/memory/maturation")
async def cmc_maturation_summary():
    """READ-ONLY: riepilogo dello stato di maturazione (per stato, ledger, continuity)."""
    return cmc.maturation_summary()


@router.post("/memory/maturation/archive")
async def cmc_maturation_archive(entry_id: str = Query(...), reason: str = Query("manual"),
                                 _user: dict = Depends(require_poweruser)):
    """MEMORY-MUTATING: non-destructive archival. Memory only; never touches
    KG / KnowledgeState / evolution (INV-F5-01)."""
    ok = cmc.archive_entry(entry_id, reason=reason)
    if not ok:
        raise HTTPException(404, "Entry not found")
    return {"success": True, "entry_id": entry_id, "archived": True}


@router.post("/memory/reactivation/candidate")
async def cmc_reactivation_candidate(
    entry_id: str = Query(...),
    predicate: str = Query(...),
    object: str = Query(...),
    source: str = Query("cognitive_reactivation"),
    context: str = Query(""),
    _user: dict = Depends(require_poweruser),
):
    """MEMORY-MUTATING + CANONICAL: turns a retrieved memory item into a
    *pending* candidate via KAE.submit_candidate. The candidate then must pass
    validation → KAE → F3 → F4. Memory never writes the KG directly."""
    entry = None
    for store in (getattr(cmc, "_semantic_store", {}),
                  getattr(cmc, "_episodic_store", {}),
                  getattr(cmc, "_concept_store", {})):
        e = store.get(entry_id)
        if e is None and len(entry_id) <= 12:
            for eid, ee in store.items():
                if eid.startswith(entry_id):
                    e = ee
                    break
        if e is not None:
            entry = e
            break
    if entry is None:
        raise HTTPException(404, "Entry not found")
    from core.state_manager import get_state
    bridge = get_state().cognitive_reactivation
    outcome = bridge.reactivate_to_candidate(
        entry,
        predicate=predicate,
        object=object,
        source=source,
        context=context,
    )
    if outcome.status == "error":
        raise HTTPException(500, f"reactivation error: {outcome.reason}")
    return outcome.to_dict()
