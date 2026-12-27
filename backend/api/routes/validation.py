from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from api.routes._shared import validation

log = logging.getLogger("aeon")

router = APIRouter()


class ValidationStartRequest(BaseModel):
    label: str = ""


@router.post("/validation/start")
async def validation_start(request: ValidationStartRequest):
    if validation.active:
        return {"status": "already_active", "session_id": validation._current_session}
    sid = validation.start_session(label=request.label)
    return {"status": "started", "session_id": sid}


@router.post("/validation/stop")
async def validation_stop():
    if not validation.active:
        return {"status": "no_active_session"}
    report = validation.stop_session()
    return {"status": "stopped", "report": report}


@router.get("/validation/state")
async def validation_state():
    return validation.get_state()


@router.get("/validation/report")
async def validation_report(index: int = Query(-1)):
    if index < 0:
        report = validation.get_latest_report()
    else:
        report = validation.get_report(index)
    if report is None:
        return {"status": "no_report"}
    return {"status": "ok", "report": report}


@router.get("/validation/history")
async def validation_history(limit: int = Query(50)):
    return {
        "history": validation.get_history(limit=limit),
        "reports": validation.get_all_reports(),
    }


@router.get("/validation/snapshots")
async def validation_snapshots():
    return {
        "snapshots": [
            {"id": sid, "timestamp": s.timestamp, "label": s.label}
            for sid, s in validation.snapshots.items()
        ],
        "count": len(validation.snapshots),
    }


@router.get("/validation/snapshot/{snapshot_id}")
async def validation_snapshot(snapshot_id: str):
    s = validation.get_snapshot(snapshot_id)
    if s is None:
        raise HTTPException(status_code=404, detail="Snapshot not found")
    return {"snapshot": s}
