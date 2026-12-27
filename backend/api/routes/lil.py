from __future__ import annotations

import logging
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from api.routes._shared import (
    air,
    contradiction_objects,
    feedback_learner,
    lil_interface,
)
from core.auth import require_poweruser

log = logging.getLogger("aeon")
router = APIRouter()


class UnderstandRequest(BaseModel):
    text: str
    language: str = "it"


class RespondRequest(BaseModel):
    text: str
    language: str = "it"


class ExpressRequest(BaseModel):
    goal: str = "inform"
    concepts: List[str] = []
    propositions: List[dict] = []
    language: str = "it"
    audience: str = "user"
    tone: str = "neutral"


class PropositionRequest(BaseModel):
    subject: str
    predicate: str
    object: str
    confidence: float = 0.5
    sources: List[str] = []
    context: str = ""


class FeedbackRequest(BaseModel):
    response_id: str
    feedback_type: str
    rating: float = 0.5
    language: str = "it"


class ContradictionRequest(BaseModel):
    claim_a: str
    claim_b: str
    source_a: str = ""
    source_b: str = ""
    context: str = ""
    evidence_a: List[str] = []
    evidence_b: List[str] = []


@router.post("/lil/understand")
async def lil_understand(request: UnderstandRequest,
                         _user: dict = Depends(require_poweruser)):
    if lil_interface is None:
        raise HTTPException(status_code=503, detail="LIL interface not bound")
    return lil_interface.understand(request.text, request.language)


@router.post("/lil/respond")
async def lil_respond(request: RespondRequest,
                      _user: dict = Depends(require_poweruser)):
    if lil_interface is None:
        raise HTTPException(status_code=503, detail="LIL interface not bound")
    return lil_interface.respond(request.text, request.language)


@router.post("/lil/express")
async def lil_express(request: ExpressRequest,
                      _user: dict = Depends(require_poweruser)):
    if lil_interface is None:
        raise HTTPException(status_code=503, detail="LIL interface not bound")
    from models.lil_models import CommunicationGoal

    try:
        goal = CommunicationGoal(request.goal)
    except ValueError:
        goal = CommunicationGoal.INFORM

    props = []
    if air is not None:
        for pd in request.propositions:
            try:
                prop = air.register_proposition(
                    subject=pd["subject"],
                    predicate=pd.get("predicate", "è legato a"),
                    obj=pd["object"],
                    confidence=pd.get("confidence", 0.5),
                    sources=pd.get("sources", []),
                    context=pd.get("context", ""),
                )
                props.append(prop)
            except Exception:
                continue
    return lil_interface.express(
        propositions=props,
        goal=goal,
        concepts=request.concepts,
        language=request.language,
    )


@router.post("/lil/proposition")
async def lil_proposition(request: PropositionRequest,
                          _user: dict = Depends(require_poweruser)):
    if air is None:
        raise HTTPException(status_code=503, detail="AIR engine not bound")
    prop = air.register_proposition(
        subject=request.subject,
        predicate=request.predicate,
        obj=request.object,
        confidence=request.confidence,
        sources=request.sources,
        context=request.context,
    )
    return prop.to_dict()


@router.get("/lil/propositions")
async def lil_propositions(status: str = Query("", description="supported|hypothesis|conflict|unknown")):
    if air is None:
        raise HTTPException(status_code=503, detail="AIR engine not bound")
    return {
        "propositions": air.get_propositions(status=status or None),
        "state": air.get_state(),
    }


@router.post("/lil/feedback")
async def lil_feedback(request: FeedbackRequest,
                       _user: dict = Depends(require_poweruser)):
    if feedback_learner is None:
        raise HTTPException(status_code=503, detail="Feedback learner not bound")
    from models.lil_models import LinguisticFeedbackType

    try:
        ftype = LinguisticFeedbackType(request.feedback_type)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Unknown feedback type: {request.feedback_type}")
    return feedback_learner.record_feedback(
        request.response_id, ftype, request.rating, request.language,
    )


@router.get("/lil/strategies")
async def lil_strategies(language: str = "it", limit: int = 10):
    if lil_interface is None:
        raise HTTPException(status_code=503, detail="LIL interface not bound")
    return {"strategies": lil_interface.get_best_strategies(language, limit)}


@router.post("/lil/contradictions")
async def lil_contradictions_create(request: ContradictionRequest,
                                    _user: dict = Depends(require_poweruser)):
    if contradiction_objects is None:
        raise HTTPException(status_code=503, detail="Contradiction engine not bound")
    return contradiction_objects.create_from_claims(
        claim_a=request.claim_a,
        claim_b=request.claim_b,
        source_a=request.source_a,
        source_b=request.source_b,
        context=request.context,
        evidence_a=request.evidence_a,
        evidence_b=request.evidence_b,
    )


@router.get("/lil/contradictions")
async def lil_contradictions_list(status: str = Query(""), contradiction_type: str = Query("")):
    if contradiction_objects is None:
        raise HTTPException(status_code=503, detail="Contradiction engine not bound")
    return {
        "contradictions": contradiction_objects.get_contradictions(
            status=status or None,
            contradiction_type=contradiction_type or None,
        ),
    }


@router.post("/lil/contradictions/explain")
async def lil_contradiction_explain(contradiction_id: str = Query(...), language: str = "it",
                                    _user: dict = Depends(require_poweruser)):
    if contradiction_objects is None:
        raise HTTPException(status_code=503, detail="Contradiction engine not bound")
    explanation = contradiction_objects.explain(contradiction_id, language)
    if explanation is None:
        raise HTTPException(status_code=404, detail="Contradiction not found")
    return {"contradiction_id": contradiction_id, "explanation": explanation}


@router.post("/lil/contradictions/resolve")
async def lil_contradiction_resolve(contradiction_id: str = Query(...),
                                    resolution_strategy: str = Query(""),
                                    preferred_claim: str = Query(""),
                                    _user: dict = Depends(require_poweruser)):
    if contradiction_objects is None:
        raise HTTPException(status_code=503, detail="Contradiction engine not bound")
    ok = contradiction_objects.resolve(contradiction_id, resolution_strategy, preferred_claim)
    if not ok:
        raise HTTPException(status_code=404, detail="Contradiction not found")
    return {"contradiction_id": contradiction_id, "status": "resolved"}


@router.get("/lil/state")
async def lil_state():
    if lil_interface is None:
        raise HTTPException(status_code=503, detail="LIL interface not bound")
    return lil_interface.get_state()
