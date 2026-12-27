"""Response pipeline for /ask: argumentation planning and composition.

Extracted from ``api.routes.ask._ask_sync`` (migration table block 21 and the
composition part of block 32). Owns the *organising* of already-produced
cognitive output into a verifiable, transparent response. No new reasoning is
performed here; it consumes what the router and modules produced.

Both steps are fail-open: a failure is reported through ``note_failure`` and
the answer stands without the decoration.
"""

from __future__ import annotations

import logging
from typing import Any, Callable, Dict, List, Optional, Tuple

log = logging.getLogger("aeon")


class ResponsePipeline:
    """Argumentation planning + response composition."""

    def __init__(self, note_failure: Callable[..., None]) -> None:
        self._note_failure = note_failure

    def plan_argumentation(
        self,
        *,
        q: str,
        router_result: Dict[str, Any],
        reasoning_output: Any,
        lossless_blob_fn: Callable[[Any], Any],
        planner: Any,
        validator: Any,
    ) -> Tuple[Any, Any]:
        plan_out = None
        validation_out = None
        try:
            lossless_blob = None
            if reasoning_output is not None:
                lossless_blob = lossless_blob_fn(reasoning_output)
            plan = planner.plan(
                query=q,
                router_result=router_result,
                reasoning_output=reasoning_output,
                lossless_blob=lossless_blob,
            )
            validation = validator.validate(plan)
            if validation.adjusted_level is not None and validation.adjusted_level != plan.argumentation_level:
                plan.argumentation_level = validation.adjusted_level
            plan_out = plan
            validation_out = validation
        except Exception as e:
            self._note_failure("argumentation_planning", e, phase="composizione", degraded=False)
            log.warning("Argumentation planning failed", exc_info=True)
        return plan_out, validation_out

    def compose(
        self,
        *,
        compose_fn: Callable[..., Any],
        router_result: Dict[str, Any],
        structured: Any,
        q: str,
        question_type: str,
        reasoning_output: Any,
        best_deductive: Any,
        curiosity_questions: List[str],
        embed_fn: Callable[[str], Any],
        policy: Optional[Dict[str, Any]],
    ) -> Optional[Dict[str, Any]]:
        try:
            composition = compose_fn(
                router_result=router_result,
                structured=structured,
                query=q,
                question_type=question_type,
                reasoning_conclusion=(
                    (best_deductive.conclusion if best_deductive is not None else reasoning_output.conclusion)[:300]
                    if reasoning_output and hasattr(reasoning_output, "conclusion")
                    else None
                ),
                curiosity_questions=curiosity_questions or [],
                embed_fn=embed_fn,
                policy=policy,
            )
            return composition.to_dict()
        except Exception as e:
            self._note_failure("response_composer", e, phase="composizione", degraded=False)
            log.warning(f"ResponseComposer failed: {e}")
            return None
