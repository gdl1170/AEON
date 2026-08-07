from __future__ import annotations

import logging

from fastapi import APIRouter

from api.routes._shared import _sm, capability

log = logging.getLogger("aeon")
router = APIRouter(prefix="/capabilities", tags=["capabilities"])


@router.get("")
async def get_capabilities():
    return capability.get_state()


@router.get("/profile")
async def get_capability_profile():
    return {"profile": capability.get_profile()}


@router.get("/dashboard")
async def get_capability_dashboard():
    return {"dashboard": capability.get_dashboard()}


@router.get("/history")
async def get_capability_history():
    return {"history": capability.history}


@router.get("/evolution")
async def get_capability_evolution():
    return {"evolution": capability.get_evolution()}


@router.post("/initialize")
async def initialize_capabilities(maturity: str = "empty"):
    cap = capability.initialize(maturity)
    return {"status": "initialized", "maturity": maturity, "capabilities": cap.to_dict()}
