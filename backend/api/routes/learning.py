from __future__ import annotations

import logging
from typing import Any, Dict

import numpy as np
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from api.routes._shared import (
    _sm, engine, learning_controller, reflection_engine, experience_replay,
    state_analyzer, sufficiency_engine, trace,
)

log = logging.getLogger("aeon")

router = APIRouter()


class ExperienceRequest(BaseModel):
    content: str
    source: str = "api"
    source_quality: float = 0.5


class PromoteRequest(BaseModel):
    item_id: str
    target_state: str  # "hypothesis" | "validated"


class RecordExperienceRequest(BaseModel):
    event_type: str = "question_answer"
    question: str
    answer: str
    reasoning_type: str = "deductive"
    success: bool = True
    learning_value: float = 0.5
    confidence: float = 0.5


@router.post("/learning/process")
async def process_experience(req: ExperienceRequest):
    embedding = engine.embed_text(req.content)
    item = learning_controller.process_experience(
        content=req.content,
        embedding=embedding,
        source=req.source,
        source_quality=req.source_quality,
    )
    if item is None:
        raise HTTPException(status_code=400, detail="experience rejected by validation")
    return {
        "item_id": item.id,
        "confidence": round(item.confidence, 4),
        "status": str(item.status) if hasattr(item.status, 'value') else str(item.status),
        "source": item.source,
    }


@router.post("/learning/promote")
async def promote_knowledge(req: PromoteRequest):
    from models.state import CognitiveKnowledgeState
    try:
        target = CognitiveKnowledgeState(req.target_state)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"invalid target_state: {req.target_state}")
    ok = learning_controller.promote_knowledge(req.item_id, target)
    if not ok:
        raise HTTPException(status_code=404, detail="item not found or cannot promote")
    return {"item_id": req.item_id, "target_state": req.target_state, "promoted": True}


@router.get("/learning/events")
async def get_learning_events(limit: int = 50):
    return {"events": learning_controller.get_learning_events(limit=limit)}


@router.get("/learning/stats")
async def learning_stats():
    return learning_controller.get_state()


@router.post("/reflection/assess")
async def assess_reflection(question: str, answer: str, confidence: float = 0.5, doubt: float = 0.0):
    embedding = engine.embed_text(question)
    try:
        mem_items = _sm.memory.retrieve(embedding, top_k=5)
    except Exception:
        mem_items = []
    result = reflection_engine.reflect(
        question=question,
        embedding=embedding,
        candidate_answer=answer,
        confidence=confidence,
        doubt=doubt,
        memory_items=mem_items,
    )
    return result


@router.post("/experience/record")
async def record_experience(req: RecordExperienceRequest):
    embedding = engine.embed_text(f"{req.question} {req.answer}")
    exp_id = experience_replay.record_experience(
        event_type=req.event_type,
        question=req.question,
        answer=req.answer,
        embedding=embedding,
        reasoning_type=req.reasoning_type,
        success=req.success,
        learning_value=req.learning_value,
        confidence=req.confidence,
    )
    return {"experience_id": exp_id, "recorded": True}


@router.post("/experience/replay")
async def replay_experiences(top_k: int = 5, min_learning_value: float = 0.6):
    results = experience_replay.replay(top_k=top_k, min_learning_value=min_learning_value)
    return {"replayed": len(results), "details": results}


@router.get("/experience/stats")
async def experience_stats():
    return experience_replay.get_statistics()


@router.post("/analyzer/snapshot")
async def create_snapshot(label: str = "current"):
    state = state_analyzer.snapshot(label)
    return {"snapshot": label, "state": state}


@router.get("/analyzer/diff")
async def compare_snapshots(before: str = "before", after: str = "after"):
    return state_analyzer.diff(before, after)


@router.post("/analyzer/clear")
async def clear_snapshots():
    state_analyzer.clear()
    return {"cleared": True}


@router.get("/analyzer/state")
async def analyzer_state():
    return state_analyzer.get_state()


@router.post("/sufficiency/evaluate")
async def evaluate_sufficiency(question: str):
    embedding = engine.embed_text(question)
    result = sufficiency_engine.evaluate(question, embedding)
    return result


class KnowledgeRequest(BaseModel):
    content: str
    source: str = "test"
    source_quality: float = 0.7


@router.post("/learning/validate")
async def validate_knowledge(req: KnowledgeRequest):
    embedding = engine.embed_text(req.content)
    is_valid, confidence, warnings = learning_controller.validate_knowledge(
        content=req.content,
        embedding=embedding,
        source=req.source,
        source_quality=req.source_quality,
    )
    return {
        "valid": is_valid,
        "confidence": round(confidence, 4),
        "warnings": warnings,
    }


@router.get("/trace/list")
async def list_traces(limit: int = 20):
    return {"traces": trace.get_all_traces(limit=limit)}


@router.get("/trace/{trace_id}")
async def get_trace(trace_id: str):
    t = trace.get_trace(trace_id)
    if t is None:
        raise HTTPException(status_code=404, detail="trace not found")
    return t
