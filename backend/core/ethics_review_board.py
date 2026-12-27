from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from core.error_handling import log_silent_error

log = logging.getLogger("aeon.ethics.review")


@dataclass
class ReviewCase:
    case_id: str
    description: str
    context: Dict[str, Any]
    confidence: float
    created_at: float = field(default_factory=time.time)
    reviewed: bool = False
    resolution: Optional[str] = None
    reviewer_notes: str = ""


class EthicsReviewBoard:
    def __init__(self, value_system: Any = None) -> None:
        self._value_system = value_system
        self._pending_cases: List[ReviewCase] = []
        self._resolved_cases: List[ReviewCase] = []
        self._max_pending = 50
        self._confidence_threshold_low = 0.4
        self._confidence_threshold_high = 0.6

    def submit_for_review(
        self,
        description: str,
        context: Dict[str, Any],
        confidence: float,
    ) -> Optional[str]:
        if confidence >= self._confidence_threshold_high:
            return None

        case_id = f"review_{int(time.time() * 1000) % 100000}_{len(self._pending_cases)}"
        case = ReviewCase(
            case_id=case_id,
            description=description,
            context=context,
            confidence=confidence,
        )
        self._pending_cases.append(case)

        if len(self._pending_cases) > self._max_pending:
            self._resolved_cases.extend(self._pending_cases[:10])
            self._pending_cases = self._pending_cases[10:]

        return case_id

    def auto_review(self, case: ReviewCase) -> str:
        context = case.context
        value_scores = context.get("value_scores", {})

        if value_scores:
            if self._value_system:
                try:
                    eval_result = self._value_system.evaluate(value_scores)
                    overall = eval_result.get("overall", 0.5)
                    if overall >= 0.5:
                        return "approved_auto"
                    elif overall < 0.3:
                        return "blocked_auto"
                except Exception as exc:
                    log_silent_error("ethics_review_board", "internal", exc=exc)

        if case.confidence < self._confidence_threshold_low:
            return "escalate_human"

        return "approved_default"

    def resolve_case(self, case_id: str, resolution: str, notes: str = "") -> bool:
        for case in self._pending_cases:
            if case.case_id == case_id:
                case.reviewed = True
                case.resolution = resolution
                case.reviewer_notes = notes
                self._resolved_cases.append(case)
                self._pending_cases.remove(case)
                return True
        return False

    def get_pending(self) -> List[Dict]:
        return [
            {
                "case_id": c.case_id,
                "description": c.description,
                "confidence": c.confidence,
                "created_at": c.created_at,
                "context_keys": list(c.context.keys()),
            }
            for c in self._pending_cases
        ]

    def get_stats(self) -> Dict:
        return {
            "pending": len(self._pending_cases),
            "resolved": len(self._resolved_cases),
            "total": len(self._pending_cases) + len(self._resolved_cases),
        }
