from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Query
from pydantic import BaseModel

from api.routes._shared import identity_evolution, self_model, state
from models.identity_evolution import SelfKnowledgeRow

log = logging.getLogger("aeon")

router = APIRouter()


def _measured(report: Dict[str, Any]) -> Dict[str, Any]:
    """One stability for every panel, and no calibration before it can be
    measured (the engine returns a constant 0.5 below three evaluations)."""
    report["identity_stability"] = round(state.identity_stability, 4)
    if len(identity_evolution.evaluations) < 3:
        report["confidence_calibration"] = None
    return report


@router.get("/identity/state")
async def get_identity_state():
    data = identity_evolution.get_state()
    data["self_awareness_report"] = _measured(data["self_awareness_report"])
    return data


@router.get("/identity/snapshots")
async def get_identity_snapshots(limit: int = Query(50, le=500)):
    snaps = identity_evolution.snapshots[-limit:]
    return {
        "total": len(identity_evolution.snapshots),
        "snapshots": [s.to_dict() for s in snaps],
    }


@router.get("/identity/events")
async def get_identity_events(limit: int = Query(20, le=200),
                               event_type: Optional[str] = Query(None)):
    events = identity_evolution.history
    if event_type:
        events = [e for e in events if e.event_type.value == event_type]
    return {
        "total": len(events),
        "events": [e.to_dict() for e in events[-limit:]],
    }


@router.get("/identity/evaluations")
async def get_identity_evaluations(limit: int = Query(10, le=100)):
    return {
        "total": len(identity_evolution.evaluations),
        "evaluations": [e.to_dict() for e in identity_evolution.evaluations[-limit:]],
    }


@router.post("/identity/evaluate")
async def run_self_evaluation():
    state_data = _build_state_data()
    evaluations = identity_evolution.evaluate_self(state_data)
    return {
        "evaluations": [e.to_dict() for e in evaluations],
        "count": len(evaluations),
    }


@router.get("/identity/knowledge-matrix")
async def get_knowledge_matrix():
    return {
        "matrix": [r.to_dict() for r in identity_evolution.knowledge_matrix],
        "count": len(identity_evolution.knowledge_matrix),
    }


@router.get("/identity/autobiography")
async def get_autobiography(max_entries: int = Query(20, le=100)):
    bio = identity_evolution.generate_autobiography(max_entries)
    return {
        "total": len(identity_evolution.autobiography),
        "entries": [e.to_dict() for e in bio],
    }


@router.get("/identity/report")
async def get_self_awareness_report():
    report = identity_evolution.generate_self_awareness_report()
    return {"report": _measured(report.to_dict())}


@router.get("/identity/conflicts")
async def get_identity_conflicts():
    active = [c for c in identity_evolution.conflicts if c.detected]
    return {
        "total_conflicts": len(identity_evolution.conflicts),
        "active_conflicts": len(active),
        "conflicts": [c.to_dict() for c in active],
    }


@router.get("/identity/predict")
async def predict_identity(horizon: int = Query(10, le=100)):
    prediction = identity_evolution.predict_identity(horizon)
    return {"prediction": prediction.to_dict()}


class ConflictCheckRequest(BaseModel):
    decision_a: str
    decision_b: str
    values_a: List[str]
    values_b: List[str]
    goals_a: List[str]
    goals_b: List[str]


@router.post("/identity/check-conflict")
async def check_identity_conflict(request: ConflictCheckRequest):
    conflict = identity_evolution.detect_conflict(
        request.decision_a, request.decision_b,
        request.values_a, request.values_b,
        request.goals_a, request.goals_b,
    )
    return {"conflict": conflict.to_dict()}


class ResolveConflictRequest(BaseModel):
    decision_a: str
    decision_b: str
    resolution: str


@router.post("/identity/resolve-conflict")
async def resolve_identity_conflict(request: ResolveConflictRequest):
    for c in identity_evolution.conflicts:
        if c.decision_a == request.decision_a and c.decision_b == request.decision_b:
            identity_evolution.resolve_conflict(c, request.resolution)
            return {"status": "resolved", "resolution": request.resolution}
    return {"status": "not_found", "message": "No matching conflict found"}


class IdentityQuestionRequest(BaseModel):
    question: str


@router.post("/identity/ask")
async def ask_identity(request: IdentityQuestionRequest):
    return identity_evolution.answer_identity_question(request.question)


@router.get("/identity/history")
async def get_identity_history():
    change_data = identity_evolution._answer_how_changed()
    return {
        "changes": change_data.get("changes", {}),
        "total_events": len(identity_evolution.history),
        "recent_events": [e.to_dict() for e in identity_evolution.history[-20:]],
    }


@router.get("/identity/summary")
async def get_identity_summary():
    report = identity_evolution.generate_self_awareness_report()
    who = identity_evolution._answer_who_am_i()
    caps = identity_evolution._answer_what_can_i_do()
    limits = identity_evolution._answer_limitations()
    return {
        "report": report.to_dict(),
        "identity": who,
        "capabilities": caps,
        "limitations": limits,
        "snapshot_count": len(identity_evolution.snapshots),
        "events_count": len(identity_evolution.history),
    }


class UpdateKnowledgeMatrixRequest(BaseModel):
    entries: List[Dict[str, Any]]


@router.post("/identity/knowledge-matrix")
async def update_knowledge_matrix(request: UpdateKnowledgeMatrixRequest):
    identity_evolution.knowledge_matrix = []
    for entry in request.entries:
        identity_evolution.knowledge_matrix.append(SelfKnowledgeRow(
            capability=entry.get("capability", ""),
            knowledge=entry.get("knowledge", "low"),
            understanding=entry.get("understanding", "low"),
            confidence=entry.get("confidence", 0.0),
        ))
    return {"status": "updated", "count": len(identity_evolution.knowledge_matrix)}


def _build_state_data() -> Dict[str, Any]:
    caps = {}
    if hasattr(self_model, 'capabilities'):
        caps = dict(self_model.capabilities)
    return {
        "capability_profile": caps,
        "confidence_profile": {"overall": state.average_confidence if hasattr(state, 'average_confidence') else 0.5},
    }
