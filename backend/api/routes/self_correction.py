"""VERIFIED RUNTIME SELF-CORRECTION endpoints.

Live read-only projection of the verified self-correction ledger: the
O₀ → L → A → B → O₁ → ΔOutcome episodes, the honest verdict (VERIFIED /
NOT VERIFIED / INSUFFICIENT EVIDENCE), the causal attribution
(DIRECT / PLAUSIBLE / CONTRADICTED / INSUFFICIENT_EVIDENCE), per-episode
evidence, the WHY answers and the aggregate metrics. No mock, no LLM, no
fabricated data: everything is read from the real SelfCorrectionStore, which
references the existing runtime events by their real ids.
"""
from __future__ import annotations

import logging
from typing import Any, Dict

from fastapi import APIRouter, HTTPException, Query

from api.routes._shared import _sm

log = logging.getLogger("aeon")
router = APIRouter()


def _store() -> Any:
    store = getattr(_sm, "self_correction", None)
    if store is None:
        raise HTTPException(status_code=503, detail="self correction not wired")
    return store


@router.get("/self-correction/state")
def self_correction_state() -> Dict[str, Any]:
    """Aggregate state of the verified self-correction ledger."""
    return _store().state()


@router.get("/self-correction/episodes")
def self_correction_episodes(
    concept: str = Query("", description="filter by concept"),
    limit: int = Query(200, ge=1, le=1000),
) -> Dict[str, Any]:
    store = _store()
    episodes = store.episodes(concept) if concept else []
    if not concept:
        all_eps = []
        for eps in getattr(store, "_episodes", {}).values():
            all_eps.extend(eps)
        all_eps.sort(key=lambda e: e.get("timestamp") or 0, reverse=True)
        episodes = all_eps
    return {
        "concept": concept,
        "total": len(episodes),
        "episodes": episodes[-limit:],
    }


@router.get("/self-correction/timeline/{concept}")
def self_correction_timeline(concept: str) -> Dict[str, Any]:
    """The OUTCOME → LEARNING → ADAPTATION → BEHAVIOR → OUTCOME → IMPROVEMENT
    chain for a concept, from real evidence only (NOT MEASURABLE where no
    real pair exists)."""
    return _store().timeline(concept)


@router.get("/self-correction/evidence/{episode_id}")
def self_correction_evidence(episode_id: str) -> Dict[str, Any]:
    """Per-episode evidence: the episode plus the real underlying evidence
    currently present in the stores."""
    result = _store().evidence(episode_id)
    if result is None:
        raise HTTPException(status_code=404, detail="episode not found")
    return result


@router.get("/self-correction/why/{episode_id}")
def self_correction_why(episode_id: str) -> Dict[str, Any]:
    """WHY this episode is (or is not) verified — gate-by-gate, real only."""
    result = _store().why(episode_id)
    if result is None:
        raise HTTPException(status_code=404, detail="episode not found")
    return result


@router.get("/self-correction/metrics")
def self_correction_metrics() -> Dict[str, Any]:
    return _store().metrics()


# ── verified-correction namespace (spec §15) ────────────────────────────
# The repeated-verification view: O₀ → L → A → B → O₁ → O₂, where VERIFIED
# requires ≥2 POST-CHANGE outcomes that each improve on the pre-change
# baseline O₀ across ≥2 sessions (restart survival). All real, all gated.

@router.get("/self-correction/correction/state")
def correction_state() -> Dict[str, Any]:
    """Verified-correction aggregate state (incl. pending / improvement
    counts and stable correction_episode_id per concept)."""
    return _store().state()


@router.get("/self-correction/correction/timeline/{concept}")
def correction_timeline(concept: str) -> Dict[str, Any]:
    """The O₀ → LEARNING → ADAPTATION → BEHAVIOR → O₁ → POST-CHANGE OUTCOME →
    REPEATED IMPROVEMENT chain for a concept (real evidence only)."""
    return _store().timeline(concept)


@router.get("/self-correction/correction/evidence/{concept}")
def correction_evidence(concept: str) -> Dict[str, Any]:
    """The real evidence for a concept incl. the repeated-verification
    measurements: baseline_before_change (O₀), post_change_outcomes,
    improvements_after and the negative gates."""
    return _store().evidence_for_concept(concept)


@router.get("/self-correction/correction/episodes/{concept}")
def correction_episodes(concept: str) -> Dict[str, Any]:
    """All correction-episode ledger entries for a concept (append-only, with
    correction_episode_id, session_before/session_after, behavior_before/
    after, evidence and reason)."""
    store = _store()
    return {
        "concept": concept,
        "total": len(store.episodes(concept)),
        "episodes": store.episodes(concept),
    }


@router.get("/self-correction/correction/why-verified/{concept}")
def correction_why_verified(concept: str) -> Dict[str, Any]:
    """WHY the concept IS or IS NOT SELF-CORRECTION VERIFIED — every gate with
    real numbers: outcomes, learning, behavior_change, outcome_after_behavior,
    repeated_improvement, latest_outcome_improves, repeated_across_sessions,
    negative_outcome, negative_learning, adaptation."""
    return _store().why_verified(concept)
