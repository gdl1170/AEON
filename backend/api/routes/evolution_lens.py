"""AEON Cognitive Evolution Explorer / Evolution Lens API.

Read-only observability endpoints: every value is derived from real
internal stores by the CognitiveEvolutionObservatory. No generative
content — provenance and traceability only.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from api.routes._shared import _sm

router = APIRouter()


def _obs():
    obs = getattr(_sm, "cognitive_evolution_observatory", None)
    if obs is None:
        raise HTTPException(status_code=503, detail="Observatory not initialized")
    return obs


def _public_concept_inspector(payload: dict) -> dict:
    """Strip internal ids from inspector payloads."""
    out = dict(payload)
    if isinstance(out.get("creation"), dict):
        creation = {k: v for k, v in out["creation"].items() if k != "id"}
        out["creation"] = creation
    for rel in out.get("relations", []) or []:
        rel.pop("id", None)
    out["concept_id"] = None
    return out


# ── cognitive explorer ──────────────────────────────────────────────────────

@router.get("/cognitive/explorer/timeline")
def explorer_timeline(limit: int = 100, event_type: str | None = None,
                      source: str | None = None):
    obs = _obs()
    return {
        "timeline": obs.timeline(limit=limit, event_type=event_type, source=source),
        "grouped_by_day": obs.timeline_grouped(limit=limit),
        "total_traces": len(obs.traces),
        "snapshot": obs.snapshot(),
    }


def _concept_exists(obs, concept_id: str) -> bool:
    inspector = obs.concept_inspector(concept_id)
    return bool(inspector["trace_count"] > 0 or inspector["semantic_extracts"])


@router.get("/cognitive/explorer/concept/{concept_id}")
def explorer_concept(concept_id: str):
    obs = _obs()
    if not _concept_exists(obs, concept_id):
        raise HTTPException(status_code=404,
                            detail="Nessuna traccia per questo concetto")
    return _public_concept_inspector(obs.concept_inspector(concept_id))


@router.get("/cognitive/explorer/evolution/{concept}")
def explorer_evolution(concept: str):
    obs = _obs()
    return obs.concept_evolution(concept)


@router.get("/cognitive/explorer/reasoning/{trace_id}")
def explorer_reasoning(trace_id: str):
    obs = _obs()
    return obs.reasoning_traces(trace_id=trace_id)


@router.get("/cognitive/explorer/reasoning")
def explorer_reasoning_list(limit: int = 50):
    obs = _obs()
    return obs.reasoning_traces(limit=limit)


@router.get("/cognitive/explorer/memory-lineage/{item_id}")
def explorer_memory_lineage(item_id: str):
    obs = _obs()
    return obs.memory_lineage(item_id)


@router.get("/cognitive/explorer/graph")
def explorer_graph(limit: int = 40):
    obs = _obs()
    return obs.evolution_graph(limit=limit)


@router.get("/cognitive/explorer/self-dashboard")
def explorer_self_dashboard():
    """Self Reflection Dashboard: grouped timeline + report + snapshot."""
    obs = _obs()
    return {
        "timeline_grouped": obs.timeline_grouped(limit=100),
        "summary": obs.evolution_summary(),
        "snapshot": obs.snapshot(),
    }


@router.get("/cognitive/explorer/debug")
def explorer_debug(debug: bool = False):
    if not debug:
        raise HTTPException(status_code=403,
                            detail="Debug mode requires ?debug=true")
    obs = _obs()
    return obs.debug_state()


# ── evolution lens (user-facing) ────────────────────────────────────────────

@router.get("/evolution/summary")
def evolution_summary():
    obs = _obs()
    summary = obs.evolution_summary()
    summary["explanation"] = (
        "Report di auto-evoluzione derivato esclusivamente dalla memoria "
        "interna: concetti nuovi, consolidati, indeboliti e relazioni scoperte. "
        "Nessuna informazione inventata."
    )
    return summary


@router.get("/evolution/concepts")
def evolution_concepts(limit: int = 50):
    obs = _obs()
    store = obs._concept_store()
    concepts = []
    for c in list(store.values())[:limit]:
        label = (getattr(c, "linguistic_name", "") or
                 getattr(c, "label", "") or "")
        if not label:
            continue
        concepts.append({
            "name": str(label)[:60],
            "confidence": round(float(getattr(c, "confidence", 0.0) or 0.0), 3),
            "stability": round(float(getattr(c, "stability", 0.0) or 0.0), 3),
            "is_emergent": bool(getattr(c, "is_emergent", False)),
            "formed_at": float(getattr(c, "formed_at", 0.0) or 0.0),
        })
    concepts.sort(key=lambda x: x["formed_at"], reverse=True)
    return {"concepts": concepts, "total": len(store)}


@router.get("/evolution/concept/{concept_id}")
def evolution_concept(concept_id: str):
    obs = _obs()
    if not _concept_exists(obs, concept_id):
        raise HTTPException(status_code=404,
                            detail="Nessuna traccia per questo concetto")
    out = _public_concept_inspector(obs.concept_inspector(concept_id))
    out["evolution"] = obs.concept_evolution(concept_id)
    out["explain"] = obs.explain(concept_id)
    return out


@router.get("/evolution/timeline")
def evolution_timeline(limit: int = 100):
    obs = _obs()
    return {
        "timeline": obs.timeline(limit=limit),
        "grouped_by_day": obs.timeline_grouped(limit=limit),
        "total_traces": len(obs.traces),
    }


@router.get("/evolution/explain/{concept}")
def evolution_explain(concept: str):
    obs = _obs()
    return obs.explain(concept)
