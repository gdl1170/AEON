from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from api.routes._shared import _sm
from core.auth import require_poweruser
from core.launch_policy import durability_report

log = logging.getLogger("aeon")
router = APIRouter()


def _persist():
    _sm.persist()


class RegisterSourceRequest(BaseModel):
    content: str = ""
    origin: str = ""
    source_type: str = "document"
    units: Optional[List[str]] = None
    metadata: Optional[Dict[str, Any]] = None
    provenance: Optional[Dict[str, Any]] = None


class ProcessRequest(BaseModel):
    max_units: Optional[int] = None
    reason: str = "initial_acquisition"


class RevisitRequest(BaseModel):
    source_id: Optional[str] = None
    max_units: Optional[int] = None
    context_concepts: Optional[List[str]] = None
    reason: str = "revisit"


class SelfTrainRequest(BaseModel):
    max_units: Optional[int] = None
    context_concepts: Optional[List[str]] = None


def _continuum():
    sc = getattr(_sm, "source_continuum", None)
    if sc is None:
        raise HTTPException(status_code=503, detail="source_continuum not wired")
    return sc


@router.get("/source-continuum/state")
def get_source_continuum_state() -> Dict[str, Any]:
    return _continuum().get_state()


@router.get("/source-continuum/sources")
def list_sources() -> List[Dict[str, Any]]:
    return _continuum().list_sources()


@router.get("/source-continuum/sources/{source_id}")
def get_source(source_id: str) -> Dict[str, Any]:
    rec = _continuum().get_source(source_id)
    if rec is None:
        raise HTTPException(status_code=404, detail="source not found")
    data = rec.to_dict()
    data["processing_coverage"] = round(rec.processing_coverage, 4)
    data["semantic_coverage"] = round(rec.semantic_coverage, 4)
    data["knowledge_coverage"] = round(rec.knowledge_coverage, 4)
    return data


@router.get("/source-continuum/metrics")
def get_metrics() -> Dict[str, Any]:
    return _continuum().metrics()


@router.get("/source-continuum/traces")
def get_traces(source_id: Optional[str] = None,
               limit: int = Query(100, le=500)) -> List[Dict[str, Any]]:
    return _continuum().get_traces(source_id=source_id, limit=limit)


@router.post("/source-continuum/register")
def register_source(
    req: RegisterSourceRequest, _user: dict = Depends(require_poweruser)
) -> Dict[str, Any]:
    if not req.content and not req.units:
        raise HTTPException(status_code=400, detail="content or units required")
    sc = _continuum()
    rec = sc.register_source(
        content=req.content,
        origin=req.origin,
        source_type=req.source_type,
        units=req.units,
        metadata=req.metadata,
        provenance=req.provenance,
    )
    _persist()
    return {
        "source_id": rec.source_id,
        "origin": rec.origin,
        "total_units": rec.total_units,
        "status": rec.status,
    }


@router.post("/source-continuum/sources/{source_id}/process")
def process_source(
    source_id: str, req: ProcessRequest, _user: dict = Depends(require_poweruser)
) -> Dict[str, Any]:
    sc = _continuum()
    if sc.get_source(source_id) is None:
        raise HTTPException(status_code=404, detail="source not found")
    out = sc.process_source(source_id, max_units=req.max_units, reason=req.reason)
    _persist()
    return {**out, **durability_report()}


@router.post("/source-continuum/revisit")
def revisit_source(
    req: RevisitRequest, _user: dict = Depends(require_poweruser)
) -> Dict[str, Any]:
    sc = _continuum()
    out = sc.revisit_source(
        source_id=req.source_id,
        max_units=req.max_units,
        context_concepts=req.context_concepts,
        reason=req.reason,
    )
    _persist()
    return out


@router.post("/source-continuum/self-train")
def source_revisit_self_train(
    req: SelfTrainRequest, _user: dict = Depends(require_poweruser)
) -> Dict[str, Any]:
    sc = _continuum()
    activity = sc.self_train_activity(context_concepts=req.context_concepts)
    if not activity.get("scheduled"):
        return {"activity": "SOURCE_REVISIT", "scheduled": False,
                "reason": "no_revisit_targets"}
    out = sc.run_self_train(
        max_units=req.max_units,
        context_concepts=req.context_concepts,
    )
    _persist()
    return {"activity": "SOURCE_REVISIT", "scheduled": True, "traces": out}
