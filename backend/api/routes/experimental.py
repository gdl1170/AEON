"""Experimental answer route (EPIC G).

Endpoint: ``POST /api/v1/experimental/ask``

Default OFF by env ``AEON_EXPERIMENTAL_ANSWER`` (1/true/yes/on). When the flag
is absent the endpoint is explicitly unavailable (HTTP 404) — the certified
``/ask`` path and the canonical behaviour are never touched.

The endpoint is a thin, read-only wrapper over the validation-aware evidence
layer in ``core.experimental_answer`` (which reuses the R12 engine).
"""

import os
from typing import List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter(prefix="/experimental", tags=["experimental"])

_FLAG = "AEON_EXPERIMENTAL_ANSWER"


def _enabled() -> bool:
    return (os.environ.get(_FLAG) or "").strip().lower() in (
        "1",
        "true",
        "yes",
        "on",
    )


class ExperimentalAskRequest(BaseModel):
    question: str
    conversation_id: Optional[str] = None
    previous_question: Optional[str] = None
    history: Optional[List[dict]] = None


@router.post("/ask", response_model=None)
async def experimental_ask(req: ExperimentalAskRequest):
    if not _enabled():
        raise HTTPException(
            status_code=404,
            detail=(
                "experimental answer mode disabled (default OFF). "
                f"Set {_FLAG}=1 to enable."
            ),
        )

    try:
        from core.answer.models import ConversationContext
        from core.experimental_answer import answer_grounded
    except Exception as e:  # pragma: no cover — defensive only
        raise HTTPException(status_code=500, detail=f"experimental module unavailable: {e}")

    context = None
    if req.previous_question or req.history:
        context = ConversationContext(
            previous_question=req.previous_question or "",
            messages=list(req.history or []),
        )

    return answer_grounded(question=req.question, context=context)
