"""Final answer assembly for /ask.

Extracted from ``api.routes.ask._ask_sync`` (migration table blocks 31 and 32).
Owns the last mile: sanitize the confidence pair, build the certified result
payload, and finalize the request (cache flags, request metrics, optional R12
appendix, response-cache put).

No new reasoning happens here. R12 stays optional, gated by the caller and
wrapped so it can never fail the request.
"""

from __future__ import annotations

import logging
import time
from typing import Any, Callable, Dict, Tuple

import numpy as np

log = logging.getLogger("aeon")


class AnswerComposer:
    """Sanitize, assemble and finalize the /ask result."""

    def __init__(self, note_failure: Callable[..., None]) -> None:
        self._note_failure = note_failure

    def sanitize_confidence(self, confidence: Any, doubt: Any) -> Tuple[Any, Any]:
        """Replace NaN/inf/None with the documented pessimistic defaults."""
        if confidence is None or (isinstance(confidence, float) and (np.isnan(confidence) or np.isinf(confidence))):
            confidence = 0.05
        if doubt is None or (isinstance(doubt, float) and (np.isnan(doubt) or np.isinf(doubt))):
            doubt = 0.95
        return confidence, doubt

    def assemble(
        self,
        *,
        answer: str,
        confidence: Any,
        doubt: Any,
        router_result: Dict[str, Any],
        extras: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Build the certified payload. Key set and order are the contract."""
        return {
            "answer": answer,
            "confidence": confidence,
            "doubt": doubt,
            # Degradation contract, carried through to the API payload. The
            # router publishes it on every return path; /ask must not drop it.
            "degraded": bool(router_result.get("degraded", False)),
            "degraded_phases": list(router_result.get("degraded_phases") or []),
            "degradation_cap": float(router_result.get("degradation_cap", 1.0) or 1.0),
            "degradation_reason": str(router_result.get("degradation_reason") or ""),
            "learning_event": bool(extras["change_decision"]["should_change"]),
            "verdict": extras["verdict"],
            "num_activated": extras["num_activated"],
            "structured": extras["structured"],
            # Same reasons as ``structured.doubt_reasons`` with a machine-usable
            # kind (``DOUBT_REASON_KINDS``). The string list keeps its contract.
            "doubt_reasons_detailed": list(
                getattr(extras["structured"], "doubt_reasons_detailed", []) or []
            ),
            "evaluator": extras["evaluator_output"],
            "autonomy": extras["autonomy"],
            "progression": extras["prog_vector"],
            "exploration_level": extras["exploration_level"],
            "question_type": extras["question_type"],
            "reasoning_conclusion": (
                extras["reasoning_output"].conclusion[:300]
                if extras["reasoning_output"] and hasattr(extras["reasoning_output"], "conclusion")
                else None
            ),
            "argumentation": (
                extras["argumentation_plan"].to_dict() if extras["argumentation_plan"] is not None else None
            ),
            "argumentation_validation": (
                extras["argumentation_validation"].to_dict()
                if extras["argumentation_validation"] is not None
                else None
            ),
            "simulation_outcome": (
                extras["simulation_result"].predicted_outcome[:300]
                if extras["simulation_result"] and hasattr(extras["simulation_result"], "predicted_outcome")
                else None
            ),
            "curiosity_questions": [item[:120] for item in (extras["curiosity_questions"] or [])],
            "interaction_controller": (
                extras["interaction_decision"].to_dict() if extras["interaction_decision"] else None
            ),
            "language_analysis": extras["language_analysis"],
            "cre_response_id": extras["response_id"],
            "intent": extras["intent"],
            "knowledge_status": extras["knowledge_status"],
            "question_driven_reprocessing": extras["question_driven"],
            "entities": extras["entities"],
            "related_concepts": extras["related_concepts"],
            "reasoning_status": extras["reasoning_status"],
            "value_evaluation": extras["value_evaluation"],
            "philosophical_analysis": extras["philosophical_analysis"],
            "argumentative_text": extras["argumentative_text"],
            # ── Pass through new cognitive framework fields ──
            "response_mode": router_result.get("response_mode", ""),
            "response_mode_explanation": router_result.get("response_mode_explanation", ""),
            "self_model_confidence": router_result.get("self_model_confidence", 0.0),
            "knowledge_confidence": router_result.get("knowledge_confidence", 0.0),
            "external_sources": router_result.get("external_sources", 0),
            "reasoning_required": router_result.get("reasoning_required", False),
            "self_reflection": router_result.get("self_reflection"),
            "consensus": router_result.get("consensus"),
            "fused_knowledge": router_result.get("fused_knowledge"),
            "explanation": router_result.get("explanation"),
            "confidence_breakdown": router_result.get("confidence_breakdown"),
            "cognitive_synthesis": router_result.get("cognitive_synthesis"),
            "transparency": (
                extras["transparency_report"].to_dict() if extras["transparency_report"] else None
            ),
            "world_model_feedback": extras["wm_feedback"],
            "domain_knowledge": router_result.get("domain_knowledge"),
            "knowledge_artifact": router_result.get("knowledge_artifact"),
            "domain_validation": router_result.get("domain_validation"),
            "domain_evolution": router_result.get("domain_evolution"),
            "knowledge_level": router_result.get("knowledge_level", ""),
            "resolved_concepts": router_result.get("resolved_concepts", []),
            "unresolved_terms": router_result.get("unresolved_terms", []),
            "registered_knowledge_gaps": router_result.get("registered_knowledge_gaps"),
            "cognitive_reasoning": router_result.get("cognitive_reasoning"),
            "provenance": router_result.get("provenance"),
            # ── Cognitive Query Router: classification diagnostics ──
            "query_router": extras["query_router"],
            "query_router_diagnostic": extras["query_router_diagnostic"],
        }

    def finalize(
        self,
        result: Dict[str, Any],
        *,
        q: str,
        embedding: Any,
        fingerprint: str,
        response_cache: Any,
        publish_metrics: Callable[[Dict[str, Any]], Any],
        sm: Any,
        r12_enabled: bool,
        cre: Any = None,
    ) -> Dict[str, Any]:
        result["cache_hit"] = False
        result["_cache_created_at"] = time.time()
        integrity = getattr(sm, "integrity", None)
        if integrity is not None:
            ident = result.get("cre_response_id")
            integrity.review(result, q, record=cre.get_response(ident) if cre is not None and ident else None)
        # Per-request metrics: what actually ran, what was reused, what
        # failed. Counters only — no query text, no user content.
        publish_metrics(result)
        if r12_enabled:
            # R12: Answer Intelligence Engine (deterministic, zero-LLM).
            # Observability only: the certified answer stays the canonical
            # one; this appendix can never alter it or fail the request.
            try:
                from core.answer.orchestrator import answer_sync as r12_answer_sync

                kg = getattr(sm, "knowledge_graph", None)
                if kg is not None:
                    r12 = r12_answer_sync(q, kg=kg)
                    result["answer_intelligence"] = r12.to_dict()
            except Exception as e:  # noqa: BLE001 — never break /ask
                self._note_failure("r12_answer_intelligence", e, phase="answer_intelligence", degraded=False)
                log.warning(f"R12 answer_intelligence failed: {e}")
        response_cache.put(embedding, result, fingerprint)
        return result
