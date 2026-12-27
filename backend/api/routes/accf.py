from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from api.routes import _shared
from api.routes._shared import _sm
from core.dcf.accf.models import (
    EventPriority,
    TellingEventType,
    ThinkingEventType,
)
from core.live_metrics import live_metrics

log = logging.getLogger("api.accf")
router = APIRouter(prefix="/accf", tags=["accf"])


def _get_thinking():
    engine = getattr(_sm, "accf_thinking", None)
    if not engine:
        raise HTTPException(status_code=503, detail="ACCF Thinking Engine not initialized")
    return engine


def _get_telling():
    engine = getattr(_sm, "accf_telling", None)
    if not engine:
        raise HTTPException(status_code=503, detail="ACCF Telling Engine not initialized")
    return engine


def _get_bus():
    bus = getattr(_sm, "accf_bus", None)
    if not bus:
        raise HTTPException(status_code=503, detail="ACCF Event Bus not initialized")
    return bus


# ─── Thinking API ───

@router.get("/thinking/live")
async def get_thinking_live(
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    event_type: Optional[str] = None,
):
    bus = _get_bus()
    events = bus.get_thinking_history(event_type=event_type, limit=limit, offset=offset)
    # The cognitive tick thinks every two seconds on its own store; the event
    # bus alone left this feed at 0 while thousands of thoughts were produced.
    runtime = getattr(_shared._sm, "runtime", None)
    tick = [] if offset or event_type not in (None, "self_evaluation") else [
        {
            "id": t["thought_id"], "type": "self_evaluation", "title": "Attività spontanea",
            "description": t["content"], "confidence": t["confidence"], "priority": "low",
            "status": "completed", "timestamp": t["timestamp"], "source": t["source"],
            "workspace_id": "", "metadata": {},
        }
        for t in (x.to_dict() for x in reversed(list(getattr(runtime, "awake_thoughts", []) or [])))
    ]
    ticks = int(getattr(getattr(runtime, "state", None), "total_internal_thoughts", 0) or 0)
    return {
        "events": (tick + [
            {
                "id": e.id, "type": e.event_type.value, "title": e.title,
                "description": e.description, "confidence": e.confidence,
                "priority": e.priority.value, "status": e.status.value,
                "timestamp": e.timestamp, "source": e.source,
                "workspace_id": e.workspace_id, "metadata": e.metadata,
            }
            for e in events
        ])[:limit],
        "total": len(bus._thinking_history) + ticks,
    }


@router.get("/thinking/history")
async def get_thinking_history(
    event_type: Optional[str] = None,
    min_confidence: float = Query(0.0, ge=0.0, le=1.0),
    priority: Optional[str] = None,
    status: Optional[str] = None,
    limit: int = Query(100, ge=1, le=1000),
):
    bus = _get_bus()
    events = bus.query_thinking(
        types=[event_type] if event_type else None,
        min_confidence=min_confidence,
        priority=priority,
        status=status,
        limit=limit,
    )
    return {
        "events": [
            {
                "id": e.id, "type": e.event_type.value, "title": e.title,
                "description": e.description, "confidence": e.confidence,
                "priority": e.priority.value, "status": e.status.value,
                "timestamp": e.timestamp,
            }
            for e in events
        ],
        "total": len(events),
    }


@router.get("/thinking/workspaces")
async def get_thinking_workspaces():
    engine = _get_thinking()
    return {"workspaces": engine.get_state()["workspaces"]}


@router.get("/thinking/experiments")
async def get_thinking_experiments():
    engine = _get_thinking()
    return {"experiments": engine.get_state()["experiments"]}


@router.get("/thinking/reflections")
async def get_thinking_reflections():
    engine = _get_thinking()
    return {"reflections": engine.get_state()["reflections"]}


class CreateThinkingNoteRequest(BaseModel):
    event_type: str
    title: str = ""
    description: str = ""
    confidence: float = 0.0
    priority: str = "medium"
    source: str = ""
    workspace_id: str = ""


@router.post("/thinking/create-note")
async def create_thinking_note(req: CreateThinkingNoteRequest, request=None):
    engine = _get_thinking()
    try:
        etype = ThinkingEventType(req.event_type)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid event type: {req.event_type}")
    try:
        prio = EventPriority(req.priority)
    except ValueError:
        prio = EventPriority.MEDIUM

    event = await engine.publish_thinking_event(
        event_type=etype,
        title=req.title,
        description=req.description,
        confidence=min(1.0, max(0.0, req.confidence)),
        priority=prio,
        source=req.source or "user",
        workspace_id=req.workspace_id,
    )
    return {
        "id": event.id,
        "type": event.event_type.value,
        "title": event.title,
        "timestamp": event.timestamp,
    }


# ─── Telling API ───

@router.get("/telling/feed")
async def get_telling_feed(
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    event_type: Optional[str] = None,
):
    bus = _get_bus()
    events = bus.get_telling_history(event_type=event_type, limit=limit, offset=offset)
    return {
        "events": [
            {
                "id": e.id, "type": e.event_type.value, "title": e.title,
                "description": e.description, "narrative_text": e.narrative_text,
                "confidence": e.confidence, "priority": e.priority.value,
                "status": e.status.value, "timestamp": e.timestamp,
                "source": e.source, "metrics": e.metrics,
            }
            for e in events
        ],
        "total": len(bus._telling_history),
    }


@router.get("/telling/discoveries")
async def get_telling_discoveries():
    engine = _get_telling()
    return {"discoveries": engine.get_state()["discoveries"]}


@router.get("/telling/evolution")
async def get_telling_evolution():
    engine = _get_telling()
    # The engine never counts the graph: its two fields stayed at 0.
    m = live_metrics(_sm)
    return {**engine.get_state()["state"],
            "knowledge_base_size": m["kg_nodes"], "relations_count": m["kg_edges"],
            "avg_confidence": m["average_confidence"] if m["answers"] else None}


@router.get("/telling/security")
async def get_telling_security():
    bus = _get_bus()
    events = bus.get_telling_history(event_type="security", limit=100)
    return {
        "events": [
            {
                "id": e.id, "title": e.title, "description": e.description,
                "narrative_text": e.narrative_text, "timestamp": e.timestamp,
                "priority": e.priority.value,
            }
            for e in events
        ],
    }


@router.get("/telling/story")
async def get_telling_story():
    engine = _get_telling()
    return {"narratives": engine.get_state()["narratives"]}


@router.get("/telling/search")
async def search_telling(query: str = Query("", min_length=1), limit: int = Query(20, ge=1, le=100)):
    engine = _get_telling()
    results = engine.search(query, limit=limit)
    return {"results": results}


class PublishTellingRequest(BaseModel):
    event_type: str
    title: str = ""
    description: str = ""
    narrative_text: str = ""
    confidence: float = 0.0
    priority: str = "medium"
    source: str = ""
    metrics: dict = {}


@router.post("/telling/publish")
async def publish_telling(req: PublishTellingRequest, request=None):
    engine = _get_telling()
    try:
        etype = TellingEventType(req.event_type)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid event type: {req.event_type}")
    try:
        prio = EventPriority(req.priority)
    except ValueError:
        prio = EventPriority.MEDIUM

    event = await engine.publish_telling_event(
        event_type=etype,
        title=req.title,
        description=req.description,
        narrative_text=req.narrative_text,
        confidence=min(1.0, max(0.0, req.confidence)),
        priority=prio,
        source=req.source or "user",
        metrics=req.metrics,
    )
    return {
        "id": event.id,
        "type": event.event_type.value,
        "title": event.title,
        "narrative_text": event.narrative_text,
        "timestamp": event.timestamp,
    }


# ─── Combined / All Events ───

@router.get("/events")
async def get_all_events(
    domain: Optional[str] = Query(None, pattern="^(thinking|telling)$"),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    bus = _get_bus()
    thinking = bus.get_thinking_history(limit=limit, offset=offset)
    telling = bus.get_telling_history(limit=limit, offset=offset)
    combined = []
    for e in thinking:
        combined.append({
            "id": e.id, "domain": "thinking", "type": e.event_type.value,
            "title": e.title, "description": e.description,
            "confidence": e.confidence, "priority": e.priority.value,
            "status": e.status.value, "timestamp": e.timestamp,
        })
    for e in telling:
        combined.append({
            "id": e.id, "domain": "telling", "type": e.event_type.value,
            "title": e.title, "description": e.description,
            "narrative_text": e.narrative_text,
            "confidence": e.confidence, "priority": e.priority.value,
            "status": e.status.value, "timestamp": e.timestamp,
        })
    combined.sort(key=lambda x: x["timestamp"], reverse=True)
    if domain:
        combined = [c for c in combined if c["domain"] == domain]
    return {"events": combined[offset:offset + limit], "total": len(combined)}


@router.get("/statistics")
async def get_accf_statistics():
    bus = _get_bus()
    return bus.get_statistics()
