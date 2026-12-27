"""AEON Linguistic Intelligence: read a text, look a word up, decide on what was learned.

Reading changes nothing. A decision changes the dictionary of ALIE, never the graph,
and every version of the dictionary can be brought back.
"""
from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from api.routes._shared import _sm
from core.auth import require_poweruser
from core.launch_policy import durability_report
from core.linguistic.gate import enabled
from core.linguistic.registry import LEARNED, RECORD_TYPES, STATES, RegistryError
from core.quality.taxonomy import NODE_TYPES

router = APIRouter()

#: Longer texts are read as documents, not in the inspector.
LONGEST = 20000


class Text(BaseModel):
    text: str = Field(min_length=1, max_length=LONGEST)
    title: str = Field(default="", max_length=300)
    domain: str = Field(default="", max_length=60)
    language: str = Field(default="", max_length=8)


class Review(BaseModel):
    state: str = Field(max_length=30)
    note: str = Field(default="", max_length=500)
    changes: Dict[str, str] = Field(default_factory=dict)


class Version(BaseModel):
    number: int = Field(ge=0)
    note: str = Field(default="", max_length=500)


def _service() -> Any:
    service = getattr(_sm, "linguistic", None)
    if service is None:
        raise HTTPException(status_code=503, detail="Motore linguistico non disponibile")
    return service


def _author(user: Any) -> str:
    return str((user or {}).get("username") or (user or {}).get("sub") or "poweruser")


@router.get("/linguistic/overview")
def linguistic_overview() -> Dict[str, Any]:
    return {**_service().overview(), "gate_enabled": enabled(), **durability_report()}


@router.get("/linguistic/predicates")
def linguistic_predicates() -> Dict[str, Any]:
    return {"items": list(_service().alie.predicates.definitions.values())}


@router.get("/linguistic/records")
def linguistic_records(kind: str = "", state: str = "", query: str = Query("", max_length=100), language: str = "",
                       limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0)) -> Dict[str, Any]:
    found = _service().registry.records(kind, state, query, language)
    return {"total": len(found), "items": found[offset:offset + limit], "states": STATES, "kinds": {k: RECORD_TYPES[k][1] for k in LEARNED},
            "categories": {k: label for k, (_, label) in NODE_TYPES.items()}}


@router.get("/linguistic/readings")
def linguistic_readings(limit: int = Query(50, ge=1, le=500)) -> Dict[str, Any]:
    """The relations ALIE has read in more than one way, with every reading."""
    found = _service().registry.reread()
    return {"total": len(found), "items": [{"candidate": k, "readings": v} for k, v in found[-limit:]]}


@router.get("/linguistic/report")
def linguistic_report(limit: int = Query(50, ge=1, le=1000)) -> Dict[str, Any]:
    """What ALIE finds in the knowledge AEON already has. Nothing is changed."""
    return _service().report(limit)


@router.get("/linguistic/terms/{term}")
def linguistic_term(term: str, other: str = Query("", max_length=100)) -> Dict[str, Any]:
    """The meanings and the synonyms of a term; with ``other``, how the two stand to each other."""
    alie = _service().alie
    return {"term": term, "meanings": alie.synonyms.synonyms(term), "relation": alie.synonyms.relation(term, other) if other else None}


@router.post("/linguistic/analyze")
def linguistic_analyze(body: Text, _user: dict = Depends(require_poweruser)) -> Dict[str, Any]:
    service = _service()
    a = service.analyse(body.text, body.title, body.domain, body.language)
    return {**a.to_dict(), "steps": [service.alie.explain(a, s.i) for s in a.segments[:60]]}


@router.post("/linguistic/study")
def linguistic_study(_user: dict = Depends(require_poweruser)) -> Dict[str, Any]:
    """Read the documents AEON keeps, to learn their words. The graph is not touched."""
    return {"started": _service().study_documents(), **durability_report()}


@router.post("/linguistic/rollback")
def linguistic_rollback(body: Version, user: dict = Depends(require_poweruser)) -> Dict[str, Any]:
    try:
        return _service().registry.rollback(body.number, _author(user), body.note)
    except KeyError:
        raise HTTPException(status_code=404, detail="Versione del dizionario non trovata") from None


@router.post("/linguistic/records/{record_id}/review")
def linguistic_review(record_id: str, body: Review, user: dict = Depends(require_poweruser)) -> Dict[str, Any]:
    try:
        return _service().registry.decide(record_id, body.state, _author(user), body.note, body.changes)
    except KeyError:
        raise HTTPException(status_code=404, detail="Voce non trovata") from None
    except RegistryError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
