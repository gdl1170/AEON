"""Knowledge Reuse endpoints.

Live read-only projection of the LONGITUDINAL KNOWLEDGE REUSE observability:
canonical ``knowledge.used`` events, uses counters derived from real events,
effectiveness / KnowledgeUtility, concept timeline (T0..T8), maturation,
contradictions, decay-vs-source-retention and the "WHY DID AEON CHANGE?"
view. No mock data: everything is read from the real KnowledgeReuseStore,
Knowledge Graph and Source Continuum.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from api.routes._shared import _sm
from core.auth import require_poweruser

log = logging.getLogger("aeon")
router = APIRouter()


def _store():
    store = getattr(_sm, "knowledge_reuse", None)
    if store is None:
        raise HTTPException(status_code=503, detail="knowledge reuse not wired")
    return store


def _continuum():
    sc = getattr(_sm, "source_continuum", None)
    if sc is None:
        raise HTTPException(status_code=503, detail="source_continuum not wired")
    return sc


@router.get("/knowledge-reuse/overview")
def knowledge_reuse_overview() -> Dict[str, Any]:
    return _store().overview()


@router.get("/knowledge-reuse/events")
def knowledge_reuse_events(concept: Optional[str] = None,
                           limit: int = Query(100, le=500)) -> Dict[str, Any]:
    store = _store()
    events = store.use_events(concept)
    return {"events": events[-limit:], "total": len(events)}


@router.get("/knowledge-reuse/concepts")
def knowledge_reuse_concepts(limit: int = Query(100, le=500)) -> List[Dict[str, Any]]:
    store = _store()
    seen: Dict[str, int] = {}
    for e in store.use_events():
        seen[e.get("concept_label", "")] = \
            seen.get(e.get("concept_label", ""), 0) + 1
    labels = sorted(seen, key=lambda k: -seen[k])[:limit]
    return [store.concept_profile(l) for l in labels if l]


@router.get("/knowledge-reuse/concepts/{concept}")
def knowledge_reuse_concept(concept: str) -> Dict[str, Any]:
    profile = _store().concept_profile(concept)
    return {
        "profile": profile,
        "effectiveness": _store().effectiveness(concept),
        "utility": _store().utility(concept),
        "timeline": _store().concept_timeline(concept),
    }


@router.get("/knowledge-reuse/timeline/{concept}")
def knowledge_reuse_timeline(concept: str) -> Dict[str, Any]:
    return _store().concept_timeline(concept)


@router.get("/knowledge-reuse/maturation")
def knowledge_reuse_maturation(limit: int = Query(100, le=500)) -> List[Dict[str, Any]]:
    store = _store()
    out = []
    for e in store.use_events():
        label = e.get("concept_label", "")
        if label and all(x.get("concept") != label for x in out):
            out.append(store.concept_profile(label))
    return out[:limit]


@router.get("/knowledge-reuse/why-changed/{event_id}")
def knowledge_reuse_why_changed(event_id: str) -> Dict[str, Any]:
    result = _store().why_changed(event_id)
    if result is None:
        raise HTTPException(status_code=404, detail="event not found")
    return result


@router.get("/knowledge-reuse/contradictions")
def knowledge_reuse_contradictions() -> Dict[str, Any]:
    store = _store()
    return {"contradictions": store.contradictions(),
            "total": len(store.contradictions())}


@router.get("/knowledge-reuse/adaptation")
def knowledge_reuse_adaptation() -> Dict[str, Any]:
    """What changed cognitively and why: per-concept reuse, effectiveness,
    utility and maturation plus the aggregate overview."""
    store = _store()
    overview = store.overview()
    concepts = []
    for e in store.use_events():
        label = e.get("concept_label", "")
        if label and all(c.get("concept") != label for c in concepts):
            profile = store.concept_profile(label)
            concepts.append({
                "concept": label,
                "uses": profile.get("uses", 0),
                "maturation": profile.get("maturation", {}).get("state"),
                "effectiveness": store.effectiveness(label),
                "utility": store.utility(label),
            })
    return {"overview": overview, "concepts": concepts}


class DecayRequest(BaseModel):
    concept: str = Field(..., min_length=2)
    reason: str = "low_reuse"


class RelearnRequest(BaseModel):
    source_id: str = Field(..., min_length=3)
    concept: str = Field(..., min_length=2)
    max_units: int = Field(3, ge=1, le=12)


@router.post("/knowledge-reuse/decay")
def knowledge_reuse_decay(req: DecayRequest, _user: dict = Depends(require_poweruser)) -> Dict[str, Any]:
    """Knowledge decay WITHOUT source deletion. The derived representation is
    marked decayed; the original Source Continuum record stays recoverable."""
    store = _store()
    sc = _continuum()
    rec = store.record_decay(req.concept, reason=req.reason)
    retained = [
        {"source_id": r.source_id, "origin": r.origin,
         "lifecycle": r.lifecycle,
         "reprocess_count": r.reprocess_count,
         "unresolved_units": r.unresolved_units}
        for r in (getattr(sc, "_sources", {}) or {}).values()
    ]
    return {
        "decay": rec,
        "source_retention": {
            "sources_retained": len(retained),
            "sources": retained,
            "statement": "knowledge decay ≠ source deletion",
        },
    }


@router.post("/knowledge-reuse/relearn")
def knowledge_reuse_relearn(req: RelearnRequest, _user: dict = Depends(require_poweruser)) -> Dict[str, Any]:
    """Re-learn a decayed concept by reprocessing its original persistent
    source (SOURCE → reprocessing → reconstruction)."""
    store = _store()
    sc = _continuum()
    if sc.get_source(req.source_id) is None:
        raise HTTPException(status_code=404, detail="source not found")
    was_decayed = store.is_decayed(req.concept)
    out = sc.reprocess(
        req.source_id,
        max_units=req.max_units,
        reason="relearn_after_decay",
        trigger="reconstruction",
    )
    if was_decayed:
        store.clear_decay(req.concept, source_id=req.source_id)
    try:
        _sm.persist()
    except Exception:
        log.debug("knowledge_reuse: persist skipped", exc_info=True)
    return {
        "reprocessed": out,
        "decay_cleared": was_decayed,
        "source": {
            "source_id": req.source_id,
            "origin": sc.get_source(req.source_id).origin,
            "lifecycle": sc.get_source(req.source_id).lifecycle,
            "reprocess_count": sc.get_source(req.source_id).reprocess_count,
        },
        "profile": store.concept_profile(req.concept),
    }
