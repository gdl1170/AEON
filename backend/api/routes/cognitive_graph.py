"""Cognitive evolution graph endpoints.

Live, real-data projection of the SOURCE → CANDIDATE → CONCEPT → RELATION →
INFERENCE continuum. No mock data: every node/edge is derived from the actual
runtime state (Source Continuum + Candidate store + Knowledge Graph +
Reasoning Memory).
"""
from __future__ import annotations

import logging
from time import time as _time
from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException, Query

from api.routes._shared import _sm

log = logging.getLogger("aeon")
router = APIRouter()


def _bounded(graph: Dict[str, Any], limit: int) -> Dict[str, Any]:
    """The most recent nodes of EACH type, in turn: by date alone the text
    segments fill the whole view. ``summary`` keeps the real totals."""
    nodes = graph["nodes"]
    if limit and len(nodes) > limit:
        by_type: Dict[str, list] = {}
        for n in sorted(nodes, key=lambda n: -float(n.get("timestamp") or 0)):
            by_type.setdefault(n["type"], []).append(n)
        ranked = sorted((i, t) for t, group in by_type.items() for i in range(len(group)))
        nodes = [by_type[t][i] for i, t in ranked[:limit]]
        ids = {n["id"] for n in nodes}
        graph["edges"] = [e for e in graph["edges"] if e["source"] in ids and e["target"] in ids]
        graph["nodes"] = nodes
    graph["summary"]["shown_nodes"] = len(nodes)
    graph["summary"]["shown_edges"] = len(graph["edges"])
    return graph


def _now() -> float:
    return _time()


def _components():
    return (
        getattr(_sm, "source_continuum", None),
        getattr(_sm, "acquisition", None),
        getattr(_sm, "reasoning_memory", None),
    )


@router.get("/cognitive-graph/state")
def cognitive_graph_state(
    source_id: Optional[str] = Query(None, description="filter to a single source"),
    limit: int = Query(0, ge=0, description="at most N nodes, most recent first; 0 = all"),
) -> Dict[str, Any]:
    continuum, acquisition, reasoning = _components()
    if continuum is None or acquisition is None:
        raise HTTPException(status_code=503, detail="cognitive graph not wired")
    from core.cognitive_graph_builder import build_cognitive_graph
    return _bounded(build_cognitive_graph(continuum, acquisition, reasoning,
                                          source_filter=source_id), limit)


@router.get("/cognitive-graph/state/{source_id}")
def cognitive_graph_state_by_source(
    source_id: str, limit: int = Query(0, ge=0),
) -> Dict[str, Any]:
    continuum, acquisition, reasoning = _components()
    if continuum is None or acquisition is None:
        raise HTTPException(status_code=503, detail="cognitive graph not wired")
    if continuum.get_source(source_id) is None:
        raise HTTPException(status_code=404, detail="source not found")
    from core.cognitive_graph_builder import build_cognitive_graph
    return _bounded(build_cognitive_graph(continuum, acquisition, reasoning,
                                          source_filter=source_id), limit)


@router.get("/cognitive-graph/lineage/{entity_id}")
def cognitive_graph_lineage(entity_id: str) -> Dict[str, Any]:
    """Real lineage chain from any entity back to its original source.

    ``entity_id`` may be a source id (``src_*``), a candidate id, a concept
    node id or label, an inference id or a segment id (``seg_N``).
    """
    continuum, acquisition, reasoning = _components()
    if continuum is None or acquisition is None:
        raise HTTPException(status_code=503, detail="cognitive graph not wired")
    from core.cognitive_graph_builder import resolve_lineage
    result = resolve_lineage(continuum, acquisition, reasoning, entity_id)
    if not result.get("found"):
        raise HTTPException(status_code=404, detail="entity not found")
    return result


@router.get("/cognitive-graph/unprocessed")
def cognitive_graph_unprocessed() -> Dict[str, Any]:
    """What was NOT assimilated yet: real segments still in unresolved states
    (unseen/pending/rejected/conflicting/revisit_required/obsolete), with the
    reason and the source they came from. Nothing is fabricated."""
    continuum = getattr(_sm, "source_continuum", None)
    if continuum is None:
        raise HTTPException(status_code=503, detail="source continuum not wired")
    from core.source_continuum import UNRESOLVED_STATES
    out = []
    for rec in (getattr(continuum, "_sources", {}) or {}).values():
        for unit in list(getattr(rec, "units", []) or []):
            state = str(getattr(unit, "state", "") or "")
            if state not in UNRESOLVED_STATES:
                continue
            out.append({
                "source_id": rec.source_id,
                "origin": rec.origin,
                "segment_id": getattr(unit, "segment_id", None)
                              or f"seg_{getattr(unit, 'index', 0)}",
                "state": state,
                "candidates": list(getattr(unit, "candidates", []) or []),
                "revisit_count": getattr(unit, "revisit_count", 0),
                "relevance": round(float(getattr(unit, "relevance", 0.0) or 0.0), 4),
                "confidence": round(float(getattr(unit, "confidence", 0.0) or 0.0), 4),
                "last_processed_at": getattr(unit, "last_processed_at", None),
                "excerpt": str(getattr(unit, "text", ""))[:240],
            })
    return {
        "unprocessed_backlog": len(out),
        "segments": out,
        "generated_at": _now(),
    }
