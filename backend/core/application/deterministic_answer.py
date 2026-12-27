"""Terminal answers for requests the cognitive pipeline must not answer.

The Cognitive Query Router can already decide a request before any retrieval:
a computed value (Calculator) or the explicit statement that the requested
capability does not exist. Only COMPUTATIONAL used that answer
(``api/routes/ask.py`` short-circuit); ACTION and GENERATION fell through to
the pipeline and were answered with unrelated knowledge — "Scrivi un prototipo
Python" became "Conoscenza su Python".

This module builds the certified payload for those routes through the same
``AnswerComposer`` the canonical pipeline uses, so the response shape, the
response cache and the per-request metrics stay the contract they already are.
"""

from __future__ import annotations

from typing import Any, Dict

from core.cognitive_query_router import QueryCategory
from models.state import (
    EvaluatorOutput,
    EvidenceItem,
    ProgressionVectorAdvanced,
    StructuredResponse,
)


def route_carries_terminal_answer(route: Any) -> bool:
    """True when the route already holds the final answer for the request.

    KNOWLEDGE is excluded by definition (it must go and look). COMPUTATIONAL is
    excluded because the HTTP adapter answers it before the pipeline starts.
    An empty answer never short-circuits anything.
    """
    if route is None:
        return False
    category = getattr(route, "category", None)
    if category in (QueryCategory.KNOWLEDGE, QueryCategory.COMPUTATIONAL):
        return False
    return bool(str(getattr(route, "answer", "") or "").strip())


def build_deterministic_result(
    route: Any,
    *,
    q: str,
    embedding: Any,
    fingerprint: str,
    deps: Dict[str, Any],
    composer: Any,
) -> Dict[str, Any]:
    """Assemble the payload for a route whose answer is already final."""
    answer = str(route.answer)
    evaluator = deps.get("evaluator")
    verdict = evaluator.get_verdict(1.0, 0.0) if evaluator else "certain"
    evaluator_output = EvaluatorOutput(
        confidence=1.0,
        doubt=0.0,
        consistency=1.0,
        verdict=verdict,
        confidence_label="alta",
        doubt_explanation="",
        improvement_suggestion="",
    )
    structured = StructuredResponse(
        answer=answer,
        evidence=[
            EvidenceItem(
                source_type="capability",
                content=answer,
                confidence=1.0,
                reason=(
                    "Risposta deterministica del Cognitive Query Router: la "
                    f"richiesta è classificata come {route.category.value} e la "
                    "capacità operativa corrispondente non è disponibile. "
                    "Nessuna ricerca in conoscenza è stata eseguita."
                ),
                source_name="cognitive_query_router",
            )
        ],
        confidence_score=1.0,
        doubt_reasons=[],
        knowledge_gaps=[],
        processing_path="query_router.capability_unavailable",
        doubt_reasons_detailed=[
            {
                "kind": "capability_unavailable",
                "detail": (
                    "La richiesta richiede una capacità operativa che AEON non "
                    "possiede; nessun artefatto è stato prodotto."
                ),
            }
        ],
    )

    prog_vector = getattr(deps.get("progression"), "current", None)
    if prog_vector is None:
        prog_vector = ProgressionVectorAdvanced(
            knowledge_growth=0.0,
            problem_solving=0.0,
            adaptation_rate=0.0,
            efficiency=0.0,
            strategy_creation=0.0,
        )

    router_result: Dict[str, Any] = {
        "response_mode": "capability_unavailable",
        "response_mode_explanation": getattr(route, "reason", "") or "",
        "knowledge_status": "capability_unavailable",
        "knowledge_confidence": 0.0,
        "self_model_confidence": 0.0,
        "external_sources": 0,
        "reasoning_required": False,
        "confidence_breakdown": {
            "overall": 1.0,
            "source": 0.0,
            "evidence": 1.0,
            "coherence": 1.0,
            "reasoning": 0.0,
            "reason": "dichiarazione deterministica: capacità non disponibile",
        },
        "knowledge_level": "capability_unavailable",
        "degraded": False,
        "degraded_phases": [],
        "degradation_cap": 1.0,
        "degradation_reason": "",
    }

    extras = {
        "change_decision": {"should_change": False},
        "verdict": verdict,
        "num_activated": 0,
        "structured": structured,
        "evaluator_output": evaluator_output,
        "autonomy": deps.get("autonomy"),
        "prog_vector": prog_vector,
        "exploration_level": 0.0,
        "question_type": route.category.value,
        "reasoning_output": None,
        "argumentation_plan": None,
        "argumentation_validation": None,
        "simulation_result": None,
        "curiosity_questions": [],
        "interaction_decision": None,
        "language_analysis": None,
        "response_id": "",
        "intent": route.category.name,
        "knowledge_status": "capability_unavailable",
        "question_driven": None,
        "entities": [],
        "related_concepts": [],
        "reasoning_status": "NOT_REQUIRED",
        "value_evaluation": None,
        "philosophical_analysis": None,
        "argumentative_text": None,
        "transparency_report": None,
        "wm_feedback": None,
        "query_router": route.to_dict(),
        "query_router_diagnostic": _diagnostic(deps.get("query_router"), route),
    }

    result = composer.assemble(
        answer=answer,
        confidence=1.0,
        doubt=0.0,
        router_result=router_result,
        extras=extras,
    )

    state = deps.get("state")
    if state is not None:
        # The request was served, so it counts as one answer; the confidence
        # averages are knowledge averages and a capability statement is not a
        # knowledge answer, so they are deliberately left alone.
        state.total_answers += 1

    return composer.finalize(
        result,
        q=q,
        embedding=embedding,
        fingerprint=fingerprint,
        response_cache=deps["response_cache"],
        publish_metrics=deps["publish_request_metrics"],
        sm=deps.get("sm"),
        r12_enabled=False,
    )


def _diagnostic(query_router: Any, route: Any) -> Any:
    if query_router is None or not hasattr(query_router, "diagnostic"):
        return None
    return query_router.diagnostic(route)
