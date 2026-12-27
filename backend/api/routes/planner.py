"""PLANNER & EXECUTION endpoints (additive, read-only on the KG).

Exposes the real GoalPlanner + PlanExecutor on the live state: decompose a
goal into KG-grounded subgoals and execute them against the consolidated
knowledge graph. Honest by construction: non-grounded steps are reported as
such, never fabricated.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from api.routes._shared import _sm

log = logging.getLogger("aeon")
router = APIRouter(prefix="/planner", tags=["planner"])


def _kg() -> Any:
    kg = getattr(_sm, "knowledge_graph", None)
    if kg is None or len(getattr(kg, "nodes", {})) == 0:
        raise HTTPException(status_code=503, detail="knowledge graph not available")
    return kg


def _planner() -> Any:
    from core.planner import GoalPlanner
    return GoalPlanner(_kg())


def _executor() -> Any:
    from core.plan_executor import PlanExecutor
    reasoning = getattr(_sm, "reasoning_engine", None)
    return PlanExecutor(_kg(), reasoning_engine=reasoning)


class PlanRequest(BaseModel):
    goal: str
    concepts: Optional[List[str]] = None
    execute: bool = True


@router.get("/status")
def planner_status() -> Dict[str, Any]:
    kg = _kg()
    return {
        "kg_nodes": len(kg.nodes),
        "kg_edges": len(kg.edges),
        "consolidated_nodes": sum(
            1 for n in kg.nodes.values() if getattr(n, "consolidation_score", 0) > 0
        ),
        "planner": "available",
        "executor": "available",
    }


@router.post("/plan")
def plan_execute(body: PlanRequest) -> Dict[str, Any]:
    if not body.goal or not body.goal.strip():
        raise HTTPException(status_code=422, detail="goal is required")
    planner = _planner()
    plan = planner.plan(body.goal.strip(), concepts=body.concepts)
    response: Dict[str, Any] = {"plan": plan.to_dict()}
    if body.execute:
        response["execution"] = _executor().execute(plan).to_dict()
    return response
