"""LONGITUDINAL COGNITIVE ADAPTATION endpoints.

Live read-only projection of the EXPERIENCE → REUSE → OUTCOME → LEARNING DELTA
→ COGNITIVE ADAPTATION → FUTURE BEHAVIOR loop. Everything is derived from real
evidence in the CognitiveAdaptationStore / KnowledgeReuseStore / Source
Continuum / Knowledge Graph: no mock, no LLM, no fabricated metrics.
"""
from __future__ import annotations

import logging
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from api.routes._shared import _sm
from core.auth import require_poweruser

log = logging.getLogger("aeon")
router = APIRouter()


def _store():
    store = getattr(_sm, "cognitive_adaptation", None)
    if store is None:
        raise HTTPException(status_code=503, detail="cognitive adaptation not wired")
    return store


def _reuse():
    store = getattr(_sm, "knowledge_reuse", None)
    if store is None:
        raise HTTPException(status_code=503, detail="knowledge reuse not wired")
    return store


@router.get("/cognitive-adaptation/overview")
def cognitive_adaptation_overview() -> Dict[str, Any]:
    return _store().overview()


@router.get("/cognitive-adaptation/adaptations")
def cognitive_adaptation_adaptations(limit: int = Query(50, le=200)) -> Dict[str, Any]:
    store = _store()
    return {
        "adaptations": store.adaptations(limit),
        "overview": store.overview(),
    }


@router.get("/cognitive-adaptation/learning-delta/{concept}")
def cognitive_adaptation_learning_delta(concept: str) -> Dict[str, Any]:
    store = _store()
    computed = store.compute_learning_delta(concept)
    ledger = store.learning_deltas(concept)
    return {
        "concept": concept,
        "computed": computed,
        "ledger": ledger[-20:],
        "ledger_count": len(ledger),
    }


@router.get("/cognitive-adaptation/timeline/{concept}")
def cognitive_adaptation_timeline(concept: str) -> Dict[str, Any]:
    return _store().timeline(concept)


@router.get("/cognitive-adaptation/why-changed/{concept}")
def cognitive_adaptation_why_changed(concept: str) -> Dict[str, Any]:
    return _store().why_changed(concept)


@router.get("/cognitive-adaptation/state")
def cognitive_adaptation_state() -> Dict[str, Any]:
    """Current cognitive adaptation overlay plus the real cognitive-state and
    neural snapshots (before/after evidence is stored per adaptation event)."""
    store = _store()
    cs = getattr(_sm, "cognitive_state", None)
    cognitive_state = cs.to_dict() if cs is not None and hasattr(cs, "to_dict") else {}
    neural = {}
    nsvc = getattr(_sm, "network_evolution", None)
    if nsvc is not None and hasattr(nsvc, "get_state"):
        try:
            neural = nsvc.get_state()
        except Exception:
            neural = {}
    return {
        "store": store.state(),
        "cognitive_state": cognitive_state,
        "neural_evolution": neural,
        "reuse_overview": _reuse().overview() if _reuse() is not None else {},
    }


class ReconstructRequest(BaseModel):
    source_id: str = Field(..., min_length=3)
    concept: str = Field(..., min_length=2)
    max_units: int = Field(3, ge=1, le=12)


@router.post("/cognitive-adaptation/reconstruct")
def cognitive_adaptation_reconstruct(
    req: ReconstructRequest, _user: dict = Depends(require_poweruser)
) -> Dict[str, Any]:
    """Reconstruction after negative learning: reprocess the persistent
    Source Continuum record (provenance preserved), then mark the concept
    revalidated. History is never deleted (I-LKA-5/6/13)."""
    store = _store()
    sc = getattr(_sm, "source_continuum", None)
    if sc is None:
        raise HTTPException(status_code=503, detail="source_continuum not wired")
    if sc.get_source(req.source_id) is None:
        raise HTTPException(status_code=404, detail="source not found")
    out = sc.reprocess(
        req.source_id,
        max_units=req.max_units,
        reason="reconstruction_after_negative_learning",
        trigger="reconstruction",
    )
    store.record_reconstruction(req.concept, source_id=req.source_id)
    try:
        _sm.persist()
    except Exception:
        log.debug("cognitive_adaptation: persist skipped", exc_info=True)
    return {
        "reprocessed": out,
        "reconstruction": store.record_reconstruction(req.concept, source_id=req.source_id),
        "why": store.why_changed(req.concept),
        "timeline": store.timeline(req.concept),
    }


@router.get("/cognitive-adaptation/sources/{source_id}/lineage")
def cognitive_adaptation_source_lineage(source_id: str) -> Dict[str, Any]:
    """Longitudinal SOURCE CONTINUUM lineage: acquisition → candidate →
    validation → knowledge → reuse #1 → outcome → learning → adaptation →
    reuse #2 → contradiction → reprocessing → reconstruction."""
    sc = getattr(_sm, "source_continuum", None)
    store = _store()
    if sc is None:
        raise HTTPException(status_code=503, detail="source_continuum not wired")
    rec = sc.get_source(source_id)
    if rec is None:
        raise HTTPException(status_code=404, detail="source not found")
    return {
        "source_id": source_id,
        "origin": rec.origin,
        "lifecycle": rec.lifecycle,
        "reprocess_count": rec.reprocess_count,
        "content_hash": rec.content_hash,
        "timeline": sc.timeline(source_id),
        "concepts": [
            {
                "concept": c,
                "timeline": store.timeline(c),
                "why_changed": store.why_changed(c),
            }
            for c in store.overview().get("concepts", [])
        ],
        "traces_count": len(rec.processing_history),
    }
