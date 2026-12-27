"""Interaction stage for /ask: experience, transparency and curiosity.

Extracted from ``api.routes.ask._ask_sync`` (migration table blocks 4, 11, 13).
This owns the *interaction* concern only — experience creation, the
orchestrator's transparency report, and curiosity questions — and never the
cognitive answer. The orchestrator and the router stay separate: this stage
consumes and produces explicit values, it does not merge the two engines.

Fail-open: a failure is reported through ``note_failure``; the answer stands.
"""

from __future__ import annotations

import logging
from typing import Any, Callable, Dict, List, Tuple

log = logging.getLogger("aeon")


class InteractionStage:
    """Experience creation, transparency and curiosity collection."""

    def __init__(self, note_failure: Callable[..., None]) -> None:
        self._note_failure = note_failure

    def create_and_process(
        self,
        orchestrator: Any,
        *,
        q: str,
        ctx_raw: Any,
        source_type: Any,
        process_deps: Dict[str, Any],
    ) -> Tuple[Any, Any, Any]:
        exp = None
        transparency_report = None
        orchestrator_result = None
        if orchestrator:
            try:
                exp = orchestrator.create_experience(
                    raw_input=q,
                    source_type=source_type,
                    context={"conversation_context": str(ctx_raw[:6] if ctx_raw else [])},
                )
                orchestrator_result, transparency_report = orchestrator.process(
                    exp=exp, **process_deps
                )
            except Exception as e:
                self._note_failure("interaction_orchestrator", e, phase="interaction", degraded=False)
                log.warning(f"InteractionOrchestrator failed: {e}")
        return exp, orchestrator_result, transparency_report

    def collect_curiosity(
        self,
        *,
        orchestrator_result: Any,
        exp: Any,
        curiosity_engine: Any,
        embedding: Any,
        q: str,
    ) -> List[str]:
        curiosity_questions: List[str] = []
        try:
            if orchestrator_result and orchestrator_result.get("curiosity_questions"):
                curiosity_questions = [str(x)[:120] for x in orchestrator_result["curiosity_questions"]]
            if not curiosity_questions and exp is not None and getattr(exp, "knowledge_gaps", None):
                curiosity_questions = [str(g)[:120] for g in exp.knowledge_gaps[:2]]
            if not curiosity_questions and curiosity_engine:
                curiosity_engine.identify_knowledge_gaps(embedding, q)
                curiosity_questions = curiosity_engine.generate_internal_questions(embedding, q, max_questions=2)
        except Exception as exc:
            self._note_failure("curiosity_gaps", exc)
        return curiosity_questions

    def apply_self_referential_curiosity(
        self,
        router_result: Dict[str, Any],
        current: List[str],
    ) -> List[str]:
        if router_result.get("response_mode") in (
            "self_reflection",
            "self_evolution",
            "self_knowledge",
            "domain_knowledge",
            "knowledge_composition",
        ):
            return [str(x)[:120] for x in router_result.get("curiosity_questions", [])]
        return current
