"""Quality of knowledge: read it, review it. Reading changes nothing.

A decision never edits the graph: it is written, with its author and reason, in
the quality ledger. A correction is submitted to the acquisition engine as a
new candidate and the old version is kept.
"""
from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from api.routes._shared import _sm
from core.auth import require_poweruser
from core.launch_policy import durability_report
from core.quality.gate import enabled

router = APIRouter()

#: While books are being read the graph changes every few seconds.
PANEL_AGE = 30.0


class Decision(BaseModel):
    decision: str = Field(max_length=20)
    note: str = Field(default="", max_length=500)


class ConflictState(BaseModel):
    state: str = Field(max_length=20)
    note: str = Field(default="", max_length=500)


class Note(BaseModel):
    note: str = Field(default="", max_length=500)


def _engine() -> Any:
    engine = getattr(_sm, "quality", None)
    if engine is None:
        raise HTTPException(status_code=503, detail="Controllo della qualità non disponibile")
    return engine


def _author(user: Any) -> str:
    return str((user or {}).get("username") or (user or {}).get("sub") or "poweruser")


@router.get("/quality/overview")
def quality_overview() -> Dict[str, Any]:
    return {**_engine().overview(max_age=PANEL_AGE), "gate_enabled": enabled(), **durability_report()}


@router.get("/quality/anomalies")
def quality_anomalies(severity: str = "", category: str = "", status: str = "",
                      limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0)) -> Dict[str, Any]:
    return _engine().anomalies(severity, category, status, limit, offset)


@router.get("/quality/conflicts")
def quality_conflicts() -> Dict[str, Any]:
    conflicts = _engine().census(PANEL_AGE)["conflicts"]
    return {"total": len(conflicts), "items": conflicts}


@router.get("/quality/items/{item_id}")
def quality_item(item_id: str) -> Dict[str, Any]:
    item = _engine().item(item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Nessuna relazione o concetto con questo identificativo")
    return item


@router.get("/quality/concepts/{label}")
def quality_concept(label: str) -> Dict[str, Any]:
    card = _engine().concept(label)
    if card is None:
        raise HTTPException(status_code=404, detail="Concetto non presente nel grafo")
    return card


@router.post("/quality/census")
def quality_census(_user: dict = Depends(require_poweruser)) -> Dict[str, Any]:
    """Compare with the last census and write down what changed."""
    return {**_engine().record(), **durability_report()}


@router.post("/quality/items/{item_id}/review")
def quality_review(item_id: str, body: Decision, user: dict = Depends(require_poweruser)) -> Dict[str, Any]:
    try:
        return _engine().review(item_id, body.decision, _author(user), body.note)
    except KeyError:
        raise HTTPException(status_code=404, detail="Voce non trovata") from None
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None


@router.post("/quality/items/{item_id}/correct")
def quality_correct(item_id: str, body: Note, user: dict = Depends(require_poweruser)) -> Dict[str, Any]:
    try:
        return _engine().correct(item_id, _author(user), body.note)
    except KeyError:
        raise HTTPException(status_code=404, detail="Relazione non trovata") from None
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None


@router.post("/quality/conflicts/{conflict_id}")
def quality_conflict_state(conflict_id: str, body: ConflictState,
                           user: dict = Depends(require_poweruser)) -> Dict[str, Any]:
    try:
        return _engine().ledger.set_conflict(conflict_id, body.state, _author(user), body.note)
    except KeyError:
        raise HTTPException(status_code=404, detail="Conflitto non trovato") from None
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
