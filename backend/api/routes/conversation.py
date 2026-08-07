from __future__ import annotations

import logging
from typing import List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from api.routes._shared import _sm

log = logging.getLogger("aeon")

router = APIRouter(prefix="/conversation", tags=["conversation"])


class StartSessionRequest(BaseModel):
    user_id: str = "default"


class AddTurnRequest(BaseModel):
    role: str
    content: str
    session_id: Optional[str] = None
    entities: Optional[List[str]] = None
    topics: Optional[List[str]] = None


class EndSessionRequest(BaseModel):
    session_id: Optional[str] = None


class SearchRequest(BaseModel):
    query: str
    max_results: int = 10


@router.post("/start")
async def start_session(request: StartSessionRequest):
    engine = getattr(_sm, 'conversation_learning', None)
    if not engine:
        raise HTTPException(status_code=503, detail="Conversation learning engine not available")
    
    session_id = engine.start_session(request.user_id)
    return {"session_id": session_id, "status": "started"}


@router.post("/turn")
async def add_turn(request: AddTurnRequest):
    engine = getattr(_sm, 'conversation_learning', None)
    if not engine:
        raise HTTPException(status_code=503, detail="Conversation learning engine not available")
    
    turn = engine.add_turn(
        role=request.role,
        content=request.content,
        session_id=request.session_id,
        entities=request.entities,
        topics=request.topics,
    )
    
    return {
        "turn_id": turn.id,
        "session_id": request.session_id or engine.current_session_id,
        "timestamp": turn.timestamp,
    }


@router.post("/end")
async def end_session(request: EndSessionRequest):
    engine = getattr(_sm, 'conversation_learning', None)
    if not engine:
        raise HTTPException(status_code=503, detail="Conversation learning engine not available")
    
    session = engine.end_session(request.session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    return {
        "session_id": session.id,
        "turn_count": len(session.turns),
        "knowledge_gained": session.knowledge_gained,
        "summary": session.summary,
    }


@router.get("/sessions")
async def get_sessions(user_id: Optional[str] = None):
    engine = getattr(_sm, 'conversation_learning', None)
    if not engine:
        raise HTTPException(status_code=503, detail="Conversation learning engine not available")
    
    return {"sessions": engine.get_all_sessions(user_id)}


@router.get("/sessions/{session_id}")
async def get_session(session_id: str):
    engine = getattr(_sm, 'conversation_learning', None)
    if not engine:
        raise HTTPException(status_code=503, detail="Conversation learning engine not available")
    
    if session_id not in engine.sessions:
        raise HTTPException(status_code=404, detail="Session not found")
    
    session = engine.sessions[session_id]
    return {
        "id": session.id,
        "user_id": session.user_id,
        "turns": [
            {
                "id": t.id,
                "role": t.role,
                "content": t.content,
                "timestamp": t.timestamp,
            }
            for t in session.turns
        ],
        "start_time": session.start_time,
        "end_time": session.end_time,
        "summary": session.summary,
        "knowledge_gained": session.knowledge_gained,
        "topics": session.topics_discussed,
    }


@router.get("/context")
async def get_context(session_id: Optional[str] = None, max_turns: int = 10):
    engine = getattr(_sm, 'conversation_learning', None)
    if not engine:
        raise HTTPException(status_code=503, detail="Conversation learning engine not available")
    
    context = engine.get_session_context(session_id, max_turns)
    return {"context": context}


@router.post("/search")
async def search_conversations(request: SearchRequest):
    engine = getattr(_sm, 'conversation_learning', None)
    if not engine:
        raise HTTPException(status_code=503, detail="Conversation learning engine not available")
    
    results = engine.search_conversations(request.query, request.max_results)
    return {"results": results}


@router.get("/knowledge")
async def get_knowledge(min_confidence: float = 0.5, limit: int = 50):
    engine = getattr(_sm, 'conversation_learning', None)
    if not engine:
        raise HTTPException(status_code=503, detail="Conversation learning engine not available")
    
    knowledge = engine.get_knowledge_from_conversations(min_confidence, limit)
    return {"knowledge": knowledge}


@router.post("/consolidate")
async def consolidate_knowledge():
    engine = getattr(_sm, 'conversation_learning', None)
    if not engine:
        raise HTTPException(status_code=503, detail="Conversation learning engine not available")
    
    consolidated = engine.consolidate_knowledge()
    return {"consolidated": consolidated, "status": "completed"}


@router.get("/stats")
async def get_stats():
    engine = getattr(_sm, 'conversation_learning', None)
    if not engine:
        raise HTTPException(status_code=503, detail="Conversation learning engine not available")
    
    return engine.get_stats()


@router.get("/state")
async def get_state():
    engine = getattr(_sm, 'conversation_learning', None)
    if not engine:
        raise HTTPException(status_code=503, detail="Conversation learning engine not available")
    
    return engine.get_state()
