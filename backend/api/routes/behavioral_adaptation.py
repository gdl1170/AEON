"""BEHAVIORAL COGNITIVE ADAPTATION endpoints.

Live read-only projection of the meta-network decision layer: Ch(t) computed
from real measured metrics (E, D, σ, P, B), the reasoning-strategy policy
learned from real outcomes, the behavior level per knowledge, and the honest
"WHAT CHANGED?" report. No mock, no LLM, no fabricated evidence: everything
is derived from the ReasoningPolicyStore / BehavioralAdaptationEngine.
"""
from __future__ import annotations

import logging
from typing import Any, Dict

from fastapi import APIRouter, HTTPException

from api.routes._shared import _sm

log = logging.getLogger("aeon")
router = APIRouter()


def _behavioral() -> Any:
    eng = getattr(_sm, "behavioral_adaptation", None)
    if eng is None:
        raise HTTPException(status_code=503, detail="behavioral adaptation not wired")
    return eng


def _policy() -> Any:
    pol = getattr(_sm, "reasoning_policy", None)
    if pol is None:
        raise HTTPException(status_code=503, detail="reasoning policy not wired")
    return pol


@router.get("/behavioral-adaptation/overview")
def behavioral_adaptation_overview() -> Dict[str, Any]:
    eng = _behavioral()
    return {
        "engine": eng.overview(),
        "policy": _policy().overview(),
    }


@router.get("/behavioral-adaptation/meta-decisions")
def behavioral_adaptation_meta_decisions(concept: str = "") -> Dict[str, Any]:
    eng = _behavioral()
    if concept:
        return {
            "concept": concept,
            "decisions": eng.meta_decisions(concept),
            "overview": eng.overview(),
        }
    flat = []
    for c, ds in getattr(eng, "_meta", {}).items():
        for d in ds:
            flat.append({**d, "concept": c})
    return {
        "decisions": flat[-50:],
        "overview": eng.overview(),
    }


@router.get("/behavioral-adaptation/what-changed/{concept}")
def behavioral_adaptation_what_changed(concept: str) -> Dict[str, Any]:
    """Before/After per dimension — or the honest statement that only the
    retrieval policy changed. Never fabricates a behavioral claim."""
    return _behavioral().what_changed(concept)


@router.get("/behavioral-adaptation/reasoning-policy/{context}")
def behavioral_adaptation_reasoning_policy(context: str) -> Dict[str, Any]:
    pol = _policy()
    return {
        "context": context,
        "evidence": pol.context_evidence(context),
        "preferred_order": pol.preferred_order(context),
        "default_order": pol.overview().get("strategies"),
        "decisions": pol.decisions(context)[-20:],
    }


@router.get("/behavioral-adaptation/levels")
def behavioral_adaptation_levels() -> Dict[str, Any]:
    """LEVEL 0–4 per knowledge: 0 stored, 1 reused, 2 utility learned,
    3 cognitive policy adapted, 4 observable behavioral change."""
    eng = _behavioral()
    return {
        "levels": eng.levels(),
        "scale": {
            "0": "knowledge stored",
            "1": "knowledge reused",
            "2": "knowledge utility learned",
            "3": "cognitive policy adapted",
            "4": "observable behavioral change",
        },
    }


@router.get("/behavioral-adaptation/level/{concept}")
def behavioral_adaptation_level(concept: str) -> Dict[str, Any]:
    return _behavioral().behavior_level(concept)


@router.get("/behavioral-adaptation/behavior-changes/{concept}")
def behavioral_adaptation_behavior_changes(concept: str) -> Dict[str, Any]:
    """Only real decision differences produce behavior.changed entries."""
    eng = _behavioral()
    return {
        "concept": concept,
        "changes": eng.behavior_changes(concept),
        "count": len(eng.behavior_changes(concept)),
    }
