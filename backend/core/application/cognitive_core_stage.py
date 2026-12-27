"""Cognitive core stage for /ask.

Extracted from ``api.routes.ask._ask_sync`` (migration table blocks 20 and 22).
Owns exactly one thing: invoke ``CognitiveRouter.process`` once and normalise
its published contract into explicit values, including the explicit degrade
path when the pipeline raises.

The fallback is loud, not silent: the request continues with an honest
"unable to process" answer, ``response_mode=pipeline_error`` and a zeroed
confidence breakdown, and the failure is reported through ``note_failure`` with
``degraded=True`` so the epistemic contract (cap 0.35) applies.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

log = logging.getLogger("aeon")


@dataclass
class CoreOutputs:
    router_result: Dict[str, Any] = field(default_factory=dict)
    srv_rejected_all: bool = False
    srv_gap_info: Optional[Dict[str, Any]] = None
    answer: str = ""
    confidence: Any = 0.5
    doubt: Any = 0.5
    knowledge_status: str = "unknown"
    source_trace: List[Any] = field(default_factory=list)
    reasoning_path: List[Any] = field(default_factory=list)
    related_concepts: List[Any] = field(default_factory=list)
    uncertainties: List[Any] = field(default_factory=list)
    pipeline_trace: Any = None
    response_id: str = ""
    intent: str = "GENERAL"
    entities: List[Any] = field(default_factory=list)
    reasoning_status: str = "NOT_REQUIRED"
    num_activated: int = 0


class CognitiveCoreStage:
    """One router invocation, one normalised contract."""

    def __init__(self, note_failure: Callable[..., None]) -> None:
        self._note_failure = note_failure

    def run(
        self,
        *,
        cognitive_router: Any,
        q: str,
        embedding: Any,
        question_type: str,
        memory_items: List[Any],
        ctx: Any,
        engine: Any,
    ) -> CoreOutputs:
        out = CoreOutputs()
        try:
            router_result = cognitive_router.process(
                query=q,
                embedding=embedding,
                question_type=question_type,
                memory_items=memory_items,
                conversation_context=str(ctx) if ctx else None,
            )
            out.router_result = router_result
            srv_report = router_result.get("semantic_relevance_validation")
            out.srv_gap_info = router_result.get("knowledge_gap")
            if (
                srv_report
                and srv_report.get("accepted_count", 0) == 0
                and srv_report.get("rejected_count", 0) > 0
            ):
                out.srv_rejected_all = True
            out.answer = router_result["answer"]
            # ``dict.get(key, default)`` evaluates the default eagerly: the old
            # form indexed ``confidence_breakdown`` inside the default, so a
            # path that publishes confidence but no breakdown (domain
            # knowledge) raised here and was swallowed as a pipeline failure.
            # Read the fallback only when it is needed.
            confidence = router_result.get("confidence")
            if confidence is None:
                _cb = router_result.get("confidence_breakdown") or {}
                confidence = _cb.get("overall", _cb.get("source", 0.5))
            out.confidence = confidence
            out.doubt = router_result.get("doubt", 1.0 - confidence)
            out.knowledge_status = router_result["knowledge_status"]
            out.source_trace = router_result["source_trace"]
            out.reasoning_path = router_result["reasoning_path"]
            out.related_concepts = router_result["related_concepts"]
            out.uncertainties = router_result["uncertainties"]
            out.pipeline_trace = router_result["pipeline_trace"]
            out.response_id = router_result["response_id"]
            out.intent = router_result.get("intent", "GENERAL")
            out.entities = router_result.get("entities", [])
            out.reasoning_status = router_result.get("reasoning_status", "NOT_REQUIRED")
            out.num_activated = len(getattr(engine, "_last_activated_ids", []))
        except Exception as e:
            self._note_failure("cognitive_router", e, phase="pipeline", degraded=True)
            log.warning("CognitiveRouter failed, falling back: %s", e, exc_info=True)
            out.answer = "I'm unable to process this question at the moment."
            out.confidence = 0.1
            out.doubt = 0.9
            out.knowledge_status = "unknown"
            out.source_trace = []
            out.reasoning_path = []
            out.related_concepts = []
            out.uncertainties = []
            out.pipeline_trace = None
            out.response_id = ""
            out.intent = "GENERAL"
            out.entities = []
            out.num_activated = 0
            router_result = out.router_result
            if not isinstance(router_result, dict):
                router_result = {}
            router_result.update(
                {
                    "reasoning_status": "PIPELINE_FAILURE",
                    "pipeline_error": True,
                    "response_mode": "pipeline_error",
                    "response_mode_explanation": f"CognitiveRouter failed: {e}",
                    "confidence_breakdown": {
                        "overall": 0.0,
                        "source": 0.0,
                        "evidence": 0.0,
                        "coherence": 0.0,
                        "reasoning": 0.0,
                    },
                }
            )
            out.router_result = router_result
            out.reasoning_status = router_result["reasoning_status"]
        return out
