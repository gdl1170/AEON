from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from fastapi import APIRouter, Query

from api.routes._shared import (
    fabric,
)

log = logging.getLogger("aeon")
router = APIRouter()


@router.get("/fabric/status")
async def fabric_status():
    return fabric.get_status()


@router.get("/fabric/modules")
async def fabric_modules():
    return fabric.get_modules_status()


@router.get("/fabric/events")
async def fabric_events(limit: int = Query(100, ge=1, le=1000),
                        event_type: Optional[str] = None,
                        module_id: Optional[str] = None):
    return fabric.get_event_timeline(limit=limit)


@router.get("/fabric/scheduler")
async def fabric_scheduler():
    return fabric.scheduler.get_tasks()


@router.get("/fabric/tasks")
async def fabric_tasks():
    return fabric.scheduler.get_tasks()


@router.get("/fabric/snapshots")
async def fabric_snapshots(limit: int = Query(50, ge=1, le=500)):
    return fabric.get_snapshots(limit=limit)


@router.get("/fabric/state")
async def fabric_state():
    return fabric.get_state()


@router.get("/fabric/conflicts")
async def fabric_conflicts(limit: int = Query(50, ge=1, le=500)):
    return fabric.get_conflicts(limit=limit)


@router.get("/fabric/workers")
async def fabric_workers():
    return fabric.get_workers_status()


@router.post("/fabric/module/{module_id}/pause")
async def fabric_module_pause(module_id: str):
    ok = fabric.scheduler.pause_module(module_id)
    return {"success": ok, "module_id": module_id}


@router.post("/fabric/module/{module_id}/resume")
async def fabric_module_resume(module_id: str):
    ok = fabric.scheduler.resume_module(module_id)
    return {"success": ok, "module_id": module_id}


@router.post("/fabric/module/{module_id}/restart")
async def fabric_module_restart(module_id: str):
    ok = fabric.scheduler.restart_module(module_id)
    return {"success": ok, "module_id": module_id}


@router.post("/fabric/enqueue")
async def fabric_enqueue(module_id: str = Query(...), action: str = Query("process"),
                         payload: Optional[Dict[str, Any]] = None):
    task = {"action": action, **(payload or {})}
    await fabric.scheduler.enqueue(module_id, task)
    return {"success": True, "module_id": module_id, "action": action}


@router.get("/fabric/metrics")
async def fabric_metrics():
    metrics = fabric.scheduler.get_all_metrics()
    return {mid: m.to_dict() for mid, m in metrics.items()}
