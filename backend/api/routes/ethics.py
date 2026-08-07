from __future__ import annotations

import logging
import time
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

log = logging.getLogger("aeon.api.ethics")

router = APIRouter(prefix="/ethics", tags=["ethics"])


class AssessRequest(BaseModel):
    action: str
    context: Dict[str, Any]
    value_scores: Optional[Dict[str, float]] = None


class NudgeAckRequest(BaseModel):
    nudge_id: str


class DilemmaResolveRequest(BaseModel):
    dilemma_id: str
    chosen_option: int


@router.post("/assess")
async def assess_decision(req: AssessRequest) -> Dict:
    from api.routes._shared import _sm
    s = _sm
    if not s.ethical_router:
        raise HTTPException(status_code=503, detail="Ethical router not initialized")
    assessment = s.ethical_router.assess_decision(
        action=req.action,
        context=req.context,
        value_scores=req.value_scores,
    )
    return {
        "verdict": assessment.verdict.value,
        "violations": assessment.principle_violations,
        "warnings": assessment.warnings,
        "nudges": assessment.nudges,
        "confidence": assessment.confidence,
        "suggestions": s.ethical_router.get_nudge_suggestions(assessment),
    }


@router.post("/nudge/acknowledge")
async def acknowledge_nudge(req: NudgeAckRequest) -> Dict:
    from api.routes._shared import _sm
    s = _sm
    if not s.ethical_nudge:
        raise HTTPException(status_code=503, detail="Nudge engine not initialized")
    ok = s.ethical_nudge.acknowledge_nudge(req.nudge_id)
    return {"acknowledged": ok}


@router.get("/nudges")
async def get_nudges() -> Dict:
    from api.routes._shared import _sm
    s = _sm
    if not s.ethical_nudge:
        return {"nudges": [], "stats": {}}
    return {
        "nudges": s.ethical_nudge.get_active_nudges(),
        "stats": s.ethical_nudge.get_stats(),
    }


@router.get("/review-board/pending")
async def get_pending_reviews() -> Dict:
    from api.routes._shared import _sm
    s = _sm
    if not s.ethics_review_board:
        return {"pending": [], "stats": {}}
    return {
        "pending": s.ethics_review_board.get_pending(),
        "stats": s.ethics_review_board.get_stats(),
    }


@router.get("/dilemmas/active")
async def get_active_dilemmas() -> Dict:
    from api.routes._shared import _sm
    s = _sm
    if not s.dilemma_resolver:
        return {"dilemmas": [], "stats": {}}
    return {
        "dilemmas": s.dilemma_resolver.get_active_dilemmas(),
        "stats": s.dilemma_resolver.get_stats(),
    }


@router.get("/stats")
async def get_ethics_stats() -> Dict:
    from api.routes._shared import _sm
    s = _sm
    return {
        "router": s.ethical_router.get_stats() if s.ethical_router else {},
        "nudge": s.ethical_nudge.get_stats() if s.ethical_nudge else {},
        "review_board": s.ethics_review_board.get_stats() if s.ethics_review_board else {},
        "dilemma_resolver": s.dilemma_resolver.get_stats() if s.dilemma_resolver else {},
    }
