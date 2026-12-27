"""AUTONOMOUS COGNITIVE CONTINUITY endpoints.

Live read-only projection of the cognitive-continuity coordinator: whether a
VERIFIED self-correction became a stable, persisted, autonomously-reused part
of future behavior. Every endpoint reads real evidence from the real stores
(experience, learning, behavior change, verified self-correction, persistence,
restart survival, autonomous reuse, improved outcome, repeated outcome) and
returns the honest verdict AUTONOMOUS CONTINUITY VERIFIED / NOT VERIFIED /
PARTIAL. No mock, no LLM, no fabricated data.
"""
from __future__ import annotations

import logging
from typing import Any, Dict

from fastapi import APIRouter, HTTPException, Query

from api.routes._shared import _sm

log = logging.getLogger("aeon")
router = APIRouter()


def _store() -> Any:
    store = getattr(_sm, "cognitive_continuity", None)
    if store is None:
        raise HTTPException(status_code=503, detail="cognitive continuity not wired")
    return store


@router.get("/cognitive-continuity/state")
def continuity_state() -> Dict[str, Any]:
    """Aggregate continuity state: verdicts per concept + honest counters."""
    return _store().state()


@router.get("/cognitive-continuity/verification/{concept}")
def continuity_verification(concept: str) -> Dict[str, Any]:
    """The AUTONOMOUS CONTINUITY verdict for one concept with all nine gates."""
    return _store().verification(concept)


@router.get("/cognitive-continuity/why/{concept}")
def continuity_why(concept: str) -> Dict[str, Any]:
    """WHY IS CONTINUITY VERIFIED? — gate-by-gate HAVE/NEED/GAP + evidence."""
    return _store().why(concept)


@router.get("/cognitive-continuity/evidence/{concept}")
def continuity_evidence(concept: str) -> Dict[str, Any]:
    """The full real evidence gathered for the continuity verdict."""
    return _store()._evidence(concept)


@router.get("/cognitive-continuity/timeline/{concept}")
def continuity_timeline(concept: str) -> Dict[str, Any]:
    """The 13-step real cognitive history SOURCE → … → AUTONOMOUS CONTINUITY."""
    return _store().timeline(concept)


@router.get("/cognitive-continuity/outcomes/{concept}")
def continuity_outcomes(concept: str) -> Dict[str, Any]:
    """Real before/after/delta per measured outcome + counterfactual A/B."""
    return _store().outcomes(concept)


@router.get("/cognitive-continuity/observations/{concept}")
def continuity_observations(concept: str,
                            limit: int = Query(default=200, le=1000)) -> Dict[str, Any]:
    """Append-only continuity observation ledger for one concept."""
    obs = _store().observations(concept)
    return {"concept": concept, "observations": obs[-limit:]}


@router.get("/cognitive-continuity/metrics")
def continuity_metrics() -> Dict[str, Any]:
    """EC / PS / AR / OI / RS / CC — each with value, source, calculation,
    evidence; unmeasurable metrics are None with an explicit reason."""
    return _store().metrics()
