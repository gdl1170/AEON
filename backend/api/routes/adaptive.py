from __future__ import annotations

import logging
from typing import Dict, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from api.routes._shared import _sm, acos
from core.auth import require_poweruser

log = logging.getLogger("aeon")

router = APIRouter()


class EvolveRequest(BaseModel):
    metrics: Optional[Dict[str, float]] = None


class ProfileRequest(BaseModel):
    profile: str = "standard"


class QueryRequest(BaseModel):
    query: str
    top_k: int = 5


@router.get("/adaptive/state")
def adaptive_state() -> dict:
    if acos is None:
        raise HTTPException(status_code=503, detail="ACOS not initialized")
    return acos.get_state()


@router.get("/adaptive/genome")
def adaptive_genome() -> dict:
    if acos is None:
        raise HTTPException(status_code=503, detail="ACOS not initialized")
    return {"genome": acos.genome.get_state()}


@router.post("/adaptive/evolve")
def adaptive_evolve(request: EvolveRequest, _user: dict = Depends(require_poweruser)) -> dict:
    if acos is None:
        raise HTTPException(status_code=503, detail="ACOS not initialized")
    return acos.evolve(metrics=request.metrics)


@router.post("/adaptive/rollback")
def adaptive_rollback(
    fingerprint: Optional[str] = None, _user: dict = Depends(require_poweruser)
) -> dict:
    if acos is None:
        raise HTTPException(status_code=503, detail="ACOS not initialized")
    return acos.rollback(fingerprint)


@router.get("/adaptive/diagnostics")
def adaptive_diagnostics() -> dict:
    if acos is None:
        raise HTTPException(status_code=503, detail="ACOS not initialized")
    return acos.run_diagnostics()


@router.get("/adaptive/plugins")
def adaptive_plugins() -> dict:
    if acos is None:
        raise HTTPException(status_code=503, detail="ACOS not initialized")
    return acos.registry.get_state()


@router.post("/adaptive/plugins/{name}/suspend")
def adaptive_plugin_suspend(
    name: str, _user: dict = Depends(require_poweruser)
) -> dict:
    if acos is None:
        raise HTTPException(status_code=503, detail="ACOS not initialized")
    result = acos.kernel.suspend_plugin(name, reason="api")
    if not result.get("ok"):
        raise HTTPException(status_code=409, detail=result.get("reason", "cannot suspend"))
    return result


@router.post("/adaptive/plugins/{name}/resume")
def adaptive_plugin_resume(
    name: str, _user: dict = Depends(require_poweruser)
) -> dict:
    if acos is None:
        raise HTTPException(status_code=503, detail="ACOS not initialized")
    result = acos.kernel.resume_plugin(name)
    if not result.get("ok"):
        raise HTTPException(status_code=409, detail="cannot resume")
    return result


@router.post("/adaptive/profile")
def adaptive_profile(
    request: ProfileRequest, _user: dict = Depends(require_poweruser)
) -> dict:
    if acos is None:
        raise HTTPException(status_code=503, detail="ACOS not initialized")
    result = acos.adaptive.apply(request.profile)
    acos.save_state()
    return {"ok": True, **result}


@router.post("/adaptive/attention")
def adaptive_attention(
    request: QueryRequest, _user: dict = Depends(require_poweruser)
) -> dict:
    if acos is None:
        raise HTTPException(status_code=503, detail="ACOS not initialized")
    query_embedding = _sm.engine.embed_text(request.query)
    context = acos.pre_process(request.query, query_embedding)
    thought = acos.generate_thought(request.query, context)
    return {
        "query": request.query,
        "context": context,
        "thought": thought,
    }
