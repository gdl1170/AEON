"""Observability stage for the /ask pipeline.

Extracted from ``api.routes.ask._ask_sync`` (migration table blocks 16, 17 and
the MCRL part of block 32). Owns ONE responsibility: record what really
happened — SRV validation metrics, the cognitive-cycle step and the MCRL
observation — without ever affecting the answer.

Every method is fail-open: an observability failure is reported through the
injected ``note_failure`` callback and never propagates into the request.
"""

from __future__ import annotations

import logging
from typing import Any, Callable, Dict, Optional

log = logging.getLogger("aeon")


class ObservabilityStage:
    """Fail-open observability hooks. Counters and state, never content."""

    def __init__(self, note_failure: Callable[..., None]) -> None:
        self._note_failure = note_failure

    def record_srv_metrics(
        self,
        observatory: Any,
        srv_report: Optional[Dict[str, Any]],
        srv_gap_info: Optional[Dict[str, Any]],
    ) -> None:
        try:
            if srv_report:
                domain_matched = True
                if srv_gap_info:
                    retrieved = srv_gap_info.get("retrieved_domains", [])
                    expected = srv_gap_info.get("expected_domain", "")
                    domain_matched = expected in retrieved if retrieved and expected else True
                accepted = srv_report.get("accepted_count", 0)
                rejected = srv_report.get("rejected_count", 0)
                avg_score = srv_report.get("average_score", 0.0)
                event_type = "validated" if accepted > 0 else ("rejected" if rejected > 0 else "validation")
                observatory.record_event(
                    component="semantic_relevance",
                    event_type=event_type,
                    impact_score=avg_score,
                    metadata={
                        "score": avg_score,
                        "accepted_count": accepted,
                        "rejected_count": rejected,
                        "domain_matched": bool(domain_matched),
                        "was_retry": False,
                    },
                )
        except Exception as exc:
            self._note_failure("observatory_metrics", exc)

    def step_cognitive_cycle(
        self,
        cycle: Any,
        q: str,
        confidence: float,
        ctx: Any,
    ) -> None:
        try:
            if cycle is not None:
                cycle_context = str(ctx) if ctx else ""
                cycle.step(
                    text=q,
                    source="user",
                    confidence=confidence,
                    language="it",
                    context=cycle_context,
                    external=True,
                )
        except Exception as exc:
            self._note_failure("cognitive_cycle", exc)

    def observe_mcrl(
        self,
        sm: Any,
        router_result: Dict[str, Any],
        result: Dict[str, Any],
        evaluator_output: Any,
    ) -> None:
        try:
            mcrl = getattr(sm, "mcrl", None)
            if mcrl is not None:
                status_info = router_result.get("knowledge_status_info") or {}
                comp = result.get("composition") or {}
                mcrl.observe(
                    confidence=float(router_result.get("confidence", 0.0) or 0.0),
                    real_state=str(status_info.get("state", "absent")),
                    claim_state=str(router_result.get("response_mode", "") or "unknown"),
                    evaluator_consistency=(float(evaluator_output.consistency) if evaluator_output is not None else None),
                    evaluator_doubt=(float(evaluator_output.doubt) if evaluator_output is not None else None),
                    blocked=bool(comp.get("validation", {}).get("valid") is False),
                    sources=int(status_info.get("sources", 0) or 0),
                )
                sm.observatory.update_trajectory("mcrl", mcrl.policy_summary())
        except Exception as e:
            self._note_failure("mcrl_observation", e, phase="composizione", degraded=False)
            log.warning("MCRL observation failed", exc_info=True)
