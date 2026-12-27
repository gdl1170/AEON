from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from api.routes._shared import _sm
from core.auth import require_poweruser

log = logging.getLogger("aeon")
router = APIRouter()

# Canonical source-evolution event types forwarded on the live stream. Every
# frame is a REAL pipeline event recorded by the observatory; nothing is
# fabricated. Graph consumers rely on this exact set to rebuild the
# SOURCE → CANDIDATE → CONCEPT → RELATION → INFERENCE chain live.
EVOLUTION_EVENT_TYPES = frozenset({
    "source.acquired", "source.processed", "source.coverage.changed",
    "source.knowledge.changed", "source.reprocess.required",
    "source.reprocessed", "source.revisit.scheduled",
    "source.revisit.started", "source.revisit.completed",
    "knowledge.re_evaluated", "knowledge_added",
    "knowledge.consolidated", "knowledge.evolved",
    "candidate.created", "candidate.validated", "candidate.rejected",
    "candidate.conflicting", "candidate.pending",
    "candidate.reinforced",
    "relation.created", "inference.created",
    "reprocessing.requested", "reprocessing.started",
    "reprocessing.completed", "concept.created", "concept.updated",
    "reflection.completed", "knowledge.gap",
    "knowledge.used", "knowledge.evolved", "knowledge.decayed",
    "knowledge.reconstructed", "contradiction.detected",
    "knowledge.adapted", "knowledge.learning", "behavior.changed",
    "evolution.observed", "evolution.adaptation", "evolution.learning",
    "evolution.consolidated", "evolution.reinforced",
    "evolution.weakened", "evolution.reprocessing",
    "evolution.structural_change", "evolution.evolved",
    "evolution.identity_change", "evolution.identity_verified",
    "evolution.reactivated",
    "evolution.candidate", "evolution.validated", "evolution.verified",
    "evolution.rejected", "evolution.weakened", "evolution.revised",
    "self_correction.detected", "self_correction.verified",
    "self_correction.not_verified", "self_correction.insufficient_evidence",
    "self_correction.episode_started", "self_correction.outcome_measured",
    "self_correction.learning", "self_correction.behavior_changed",
    "self_correction.verification",
    "continuity.observed", "continuity.persisted",
    "continuity.reused", "continuity.outcome",
    "continuity.verified", "continuity.not_verified",
})


def _forwardable_event_type(et: str) -> bool:
    return et in EVOLUTION_EVENT_TYPES


def _persist():
    _sm.persist()


def _engine():
    engine = getattr(_sm, "source_reprocessing_engine", None)
    if engine is None:
        raise HTTPException(status_code=503, detail="source evolution not wired")
    return engine


def _continuum():
    sc = getattr(_sm, "source_continuum", None)
    if sc is None:
        raise HTTPException(status_code=503, detail="source_continuum not wired")
    return sc


def _find_segment(source_id: str, segment_id: str):
    """Map a segment_id (``seg_N``) to (record, unit). Real data only."""
    sc = _continuum()
    rec = sc.get_source(source_id)
    if rec is None:
        raise HTTPException(status_code=404, detail="source not found")
    if segment_id.startswith("seg_"):
        try:
            idx = int(segment_id[4:])
        except ValueError:
            raise HTTPException(status_code=400, detail="invalid segment_id")
        if idx < len(rec.units):
            return rec, rec.units[idx]
    raise HTTPException(status_code=404, detail="segment not found")


class EvaluateRequest(BaseModel):
    demand_topics: Optional[List[str]] = None
    context_concepts: Optional[List[str]] = None
    scheduled_interval: Optional[float] = None
    budget_units: Optional[int] = None
    weights: Optional[Dict[str, float]] = None
    demand: float = 0.0


class ReprocessRequest(BaseModel):
    max_units: Optional[int] = None
    reason: str = "trigger:reprocess"
    trigger: str = "manual"


class QuestionRequest(BaseModel):
    question: str = Field(..., min_length=3)
    max_units: int = Field(4, ge=1, le=12)


class ReflectRequest(BaseModel):
    max_units: int = Field(4, ge=1, le=12)


@router.get("/source-evolution/overview")
def source_evolution_overview() -> Dict[str, Any]:
    """Aggregate overview: coverage + metrics + lifecycle distribution."""
    sc = _continuum()
    return {
        "coverage_report": sc.coverage_report().to_dict(),
        "metrics": sc.metrics(),
        "cei_contribution": sc.cei_contribution(),
    }


@router.get("/source-evolution/sources")
def source_evolution_sources() -> List[Dict[str, Any]]:
    # The text of every unit is served by /segments; here it made a 13 MB list
    # that the panels reload every five seconds.
    return [{k: v for k, v in row.items() if k not in ("units", "processing_history")}
            for row in _continuum().list_sources()]


@router.get("/source-evolution/sources/{source_id}")
def source_evolution_source(source_id: str) -> Dict[str, Any]:
    sc = _continuum()
    rec = sc.get_source(source_id)
    if rec is None:
        raise HTTPException(status_code=404, detail="source not found")
    data = rec.to_dict()
    data["coverage_report"] = sc.coverage_report(source_id=source_id).to_dict()
    return data


@router.get("/source-evolution/sources/{source_id}/coverage")
def source_evolution_coverage(source_id: str) -> Dict[str, Any]:
    sc = _continuum()
    if sc.get_source(source_id) is None:
        raise HTTPException(status_code=404, detail="source not found")
    return sc.coverage_report(source_id=source_id).to_dict()


@router.get("/source-evolution/sources/{source_id}/segments")
def source_evolution_segments(source_id: str) -> List[Dict[str, Any]]:
    sc = _continuum()
    rec = sc.get_source(source_id)
    if rec is None:
        raise HTTPException(status_code=404, detail="source not found")
    out = []
    for u in rec.units:
        d = u.to_dict()
        d["source_id"] = rec.source_id
        d["source_type"] = rec.source_type
        d["origin"] = rec.origin
        out.append(d)
    return out


@router.get("/source-evolution/segments/{source_id}/{segment_id}")
def source_evolution_segment(source_id: str, segment_id: str) -> Dict[str, Any]:
    rec, unit = _find_segment(source_id, segment_id)
    d = unit.to_dict()
    d["source_id"] = rec.source_id
    d["source_type"] = rec.source_type
    d["origin"] = rec.origin
    d["lifecycle"] = rec.lifecycle
    eig = _continuum().expected_information_gain(
        source_id=rec.source_id, unit_index=unit.index)["targets"]
    d["eig"] = eig[0]["eig"] if eig else 0.0
    return d


@router.post("/source-evolution/segments/{source_id}/{segment_id}/reprocess")
def source_evolution_reprocess_segment(
    source_id: str, segment_id: str,
    req: ReprocessRequest, _user: dict = Depends(require_poweruser),
) -> Dict[str, Any]:
    rec, unit = _find_segment(source_id, segment_id)
    out = _engine().reprocess(
        source_id=rec.source_id,
        unit_index=unit.index,
        reason=req.reason,
        trigger=req.trigger,
    )
    _persist()
    return out


@router.post("/source-evolution/sources/{source_id}/reprocess")
def source_evolution_reprocess_source(
    source_id: str,
    req: ReprocessRequest, _user: dict = Depends(require_poweruser),
) -> Dict[str, Any]:
    sc = _continuum()
    if sc.get_source(source_id) is None:
        raise HTTPException(status_code=404, detail="source not found")
    out = _engine().reprocess(
        source_id=source_id,
        max_units=req.max_units,
        reason=req.reason,
        trigger=req.trigger,
    )
    _persist()
    return out


@router.post("/source-evolution/evaluate")
def source_evolution_evaluate(
    req: EvaluateRequest, _user: dict = Depends(require_poweruser)
) -> Dict[str, Any]:
    """Trigger evaluation (demand/curiosity/error/concept/scheduled)."""
    out = _engine().evaluate(
        demand_topics=req.demand_topics,
        context_concepts=req.context_concepts,
        scheduled_interval=req.scheduled_interval,
        budget_units=req.budget_units,
        weights=req.weights,
        demand=req.demand,
    )
    _persist()
    return out


@router.get("/source-evolution/eig")
def source_evolution_eig(source_id: Optional[str] = None,
                         unit_index: Optional[int] = None,
                         demand: float = 0.0) -> Dict[str, Any]:
    return _continuum().expected_information_gain(
        source_id=source_id, unit_index=unit_index, demand=demand)


@router.get("/source-evolution/ledger")
def source_evolution_ledger(limit: int = Query(100, le=1000)) -> List[Dict[str, Any]]:
    """Source lifecycle transitions recorded in the shared ledger."""
    ev = getattr(_sm, "evolution_history", None)
    if ev is None:
        return []
    return [
        t for t in ev.history(limit=limit)
        if t.get("action") == "source_evolution"
    ][-limit:]


@router.get("/source-evolution/metrics")
def source_evolution_metrics() -> Dict[str, Any]:
    return _continuum().metrics()


@router.get("/source-evolution/sources/{source_id}/longitudinal")
def source_evolution_longitudinal(source_id: str) -> Dict[str, Any]:
    """Longitudinal view: real SOURCE_STATE snapshot + growth metrics +
    timeline for one persistent source (no reload, no fabrication)."""
    sc = _continuum()
    if sc.get_source(source_id) is None:
        raise HTTPException(status_code=404, detail="source not found")
    return {
        "source_id": source_id,
        "snapshot": sc.source_state_snapshot(source_id),
        "metrics": sc.longitudinal_metrics(source_id),
        "timeline": sc.timeline(source_id),
    }


@router.post("/source-evolution/question-reprocess")
def source_evolution_question(
    req: QuestionRequest, _user: dict = Depends(require_poweruser)
) -> Dict[str, Any]:
    """Cycle-1: a question requiring not-yet-assimilated content. AEON
    detects the availability gap, selects the pertinent source and
    re-elaborates only the relevant segments — no file reload."""
    out = _continuum().reprocess_for_question(req.question, max_units=req.max_units)
    _persist()
    return out


@router.post("/source-evolution/sources/{source_id}/reflect")
def source_evolution_reflect(
    source_id: str,
    req: ReflectRequest, _user: dict = Depends(require_poweruser),
) -> Dict[str, Any]:
    """Cycle-2: real reflection over residual gaps; if a gap exists it
    requests and runs a second reprocessing pass on the same source."""
    sc = _continuum()
    if sc.get_source(source_id) is None:
        raise HTTPException(status_code=404, detail="source not found")
    out = sc.reflect(source_id, max_units=req.max_units)
    _persist()
    return out


@router.get("/source-evolution/archive/{source_id}")
def source_evolution_archive(source_id: str) -> Dict[str, Any]:
    out = _continuum().archive_source(source_id)
    _persist()
    return out


@router.get("/source-evolution/restore/{source_id}")
def source_evolution_restore(source_id: str) -> Dict[str, Any]:
    out = _continuum().restore_source(source_id)
    _persist()
    return out


@router.get("/source-evolution/stream")
async def source_evolution_stream():
    """Server-sent live stream of source-evolution events.

    The generator reads the observatory's rolling event buffer and forwards
    every source.* / knowledge.re_evaluated event in real time. No fake
    data: only events emitted by the canonical pipeline.
    """
    obs = getattr(_sm, "cognitive_evolution_observatory", None)
    if obs is None:
        raise HTTPException(status_code=503, detail="observatory not wired")

    async def event_stream():
        seen: set = set()
        while True:
            try:
                recent = list(getattr(obs, "traces", []) or [])[-100:]
                for ev in recent:
                    et = str(getattr(ev, "event_type", ""))
                    if not _forwardable_event_type(et):
                        continue
                    key = str(getattr(ev, "id", ""))
                    if key in seen:
                        continue
                    seen.add(key)
                    payload = ev.to_dict() if hasattr(ev, "to_dict") else vars(ev)
                    yield "data: %s\n\n" % json.dumps(payload, default=str)
                await asyncio.sleep(1.0)
            except GeneratorExit:
                return
            except Exception:
                await asyncio.sleep(1.0)
                continue

    return StreamingResponse(event_stream(), media_type="text/event-stream")
