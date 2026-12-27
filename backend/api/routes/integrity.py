"""AEON Reasoning & Evidence Quality: how each answer was checked, and what the kept knowledge would need. Read-only."""
from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException

from api.routes._shared import _sm
from core.auth import require_poweruser
from core.integrity.gate import enabled

router = APIRouter()


def _service() -> Any:
    service = getattr(_sm, "integrity", None)
    if service is None:
        raise HTTPException(status_code=503, detail="Controllo delle risposte non disponibile")
    return service


# The last questions of everybody are in here: poweruser only.
@router.get("/integrity/overview")
def integrity_overview(user: Any = Depends(require_poweruser)) -> Dict[str, Any]:
    return {**_service().overview(), "gate_enabled": enabled()}


@router.get("/integrity/answers/{response_id}")
def integrity_answer(response_id: str) -> Dict[str, Any]:
    """The checks, claims, evidence and steps of one answer; its id is known only to who received it."""
    found = _service().report(response_id)
    if found is None:
        raise HTTPException(status_code=404, detail="Risposta non trovata: AEON conserva solo le ultime, e solo da quando è acceso")
    return found


@router.get("/integrity/census")
def integrity_census(user: Any = Depends(require_poweruser)) -> Dict[str, Any]:
    """Noise and open references in what is already kept. Some seconds of work; nothing is changed."""
    return _service().census()
