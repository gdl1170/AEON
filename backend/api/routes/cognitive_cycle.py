from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter
from pydantic import BaseModel

from api.routes._shared import cognitive_cycle, memory_of_change, prediction_engine

router = APIRouter(prefix="/cognitive-cycle", tags=["cognitive-cycle"])


class CycleStepRequest(BaseModel):
    text: str
    source: str = "user"
    confidence: float = 0.5
    language: str = "it"
    context: str = ""


@router.get("/status")
def cycle_status() -> Dict[str, Any]:
    return {
        "available": cognitive_cycle is not None,
        "steps": cognitive_cycle.step_count if cognitive_cycle else 0,
        "prediction_engine": prediction_engine.get_state() if prediction_engine else None,
        "memory_of_change": memory_of_change.get_state() if memory_of_change else None,
    }


@router.post("/step")
def cycle_step(req: CycleStepRequest) -> Dict[str, Any]:
    if cognitive_cycle is None:
        return {"ok": False, "error": "cognitive_cycle not wired"}
    result = cognitive_cycle.step(
        text=req.text,
        source=req.source,
        confidence=req.confidence,
        language=req.language,
        context=req.context,
        external=req.source not in ("internal_inference", "internal_hypothesis"),
    )
    return {"ok": True, "result": result.to_dict()}


@router.get("/metrics")
def cycle_metrics() -> Dict[str, Any]:
    if cognitive_cycle is None:
        return {"ok": False, "error": "cognitive_cycle not wired"}
    return {"ok": True, "metrics": cognitive_cycle.get_metrics()}


@router.get("/predictions")
def cycle_predictions(n: int = 20) -> Dict[str, Any]:
    if prediction_engine is None:
        return {"ok": False, "error": "prediction_engine not wired"}
    return {"ok": True, "history": prediction_engine.get_history(n=n)}


@router.get("/beliefs")
def cycle_beliefs(status: Optional[str] = None,
                  kind: Optional[str] = None) -> Dict[str, Any]:
    if memory_of_change is None:
        return {"ok": False, "error": "memory_of_change not wired"}
    beliefs = memory_of_change.get_beliefs(status=status, kind=kind)
    return {
        "ok": True,
        "beliefs": [b.to_dict() for b in beliefs],
        "count": len(beliefs),
    }


@router.get("/revisions")
def cycle_revisions(belief_id: Optional[str] = None,
                    limit: int = 100) -> Dict[str, Any]:
    if memory_of_change is None:
        return {"ok": False, "error": "memory_of_change not wired"}
    revisions = memory_of_change.get_revisions(belief_id=belief_id, limit=limit)
    return {
        "ok": True,
        "revisions": [r.to_dict() for r in revisions],
        "count": len(revisions),
    }
