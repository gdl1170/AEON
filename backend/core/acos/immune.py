"""Cognitive Immune System.

Protects memory, world model and acquired knowledge. It checks for
contradictory information, contaminated web content, self-confirmation
loops and unverified data before knowledge is written.
"""

from __future__ import annotations

import logging
import time
from typing import Any, Dict, List, Optional

log = logging.getLogger(__name__)

_WEB_RISK_MARKERS = (
    "click here", "buy now", "subscribe", "advertisement", "sponsored",
    "amazing deal", "free gift", "limited time", "guaranteed results",
)

_CONTRADICTION_MARKERS = ("but", "however", "in contrast", "instead",
                          "tuttavia", "però", "invece", "al contrario")


class CognitiveImmuneSystem:
    def __init__(self, retrieval_fn=None, verify_fn=None):
        self.retrieval_fn = retrieval_fn
        self.verify_fn = verify_fn
        self.assessments: List[dict] = []
        self.max_assessments = 100
        self.contradiction_threshold = 0.75

    def assess(self, content: str, source: str = "user",
               embedding: Any = None) -> Dict[str, Any]:
        contradictions = self.check_contradictions(content, embedding)
        web_risk = self.web_content_risk(content, source)
        unverified = self.unverified_data(content, source)
        self_confirmation = self.self_confirmation_risk(content, source)
        threat_level = (
            1.0 if contradictions else
            0.7 if (web_risk or (unverified and source == "web")) else
            0.4 if (unverified or self_confirmation) else
            0.0
        )
        assessment = {
            "time": time.time(),
            "content": content[:200],
            "source": source,
            "contradictions": contradictions,
            "web_risk": web_risk,
            "unverified": unverified,
            "self_confirmation": self_confirmation,
            "threat_level": threat_level,
            "verdict": "block" if threat_level >= 1.0 else
                       "quarantine" if threat_level >= 0.7 else
                       "review" if threat_level >= 0.4 else "ok",
        }
        self.assessments.append(assessment)
        if len(self.assessments) > self.max_assessments:
            self.assessments = self.assessments[-self.max_assessments:]
        return assessment

    def check_contradictions(self, content: str, embedding: Any) -> List[dict]:
        if self.retrieval_fn is None or not content:
            return []
        try:
            items = self.retrieval_fn(embedding, top_k=3) if embedding is not None \
                else self.retrieval_fn(content, top_k=3)
        except Exception:
            log.exception("immune contradiction check failed")
            return []
        contradictions = []
        for item in items:
            existing = getattr(item, "content", "") or ""
            if not existing:
                continue
            if getattr(item, "verified", False) and self._looks_contradictory(
                content, existing
            ):
                contradictions.append(
                    {
                        "item_id": getattr(item, "id", ""),
                        "existing": existing[:120],
                        "incoming": content[:120],
                    }
                )
        return contradictions

    def _looks_contradictory(self, incoming: str, existing: str) -> bool:
        in_lower = incoming.lower()
        ex_lower = existing.lower()
        if not (in_lower or ex_lower):
            return False
        in_markers = sum(1 for m in _CONTRADICTION_MARKERS if m in in_lower)
        ex_markers = sum(1 for m in _CONTRADICTION_MARKERS if m in ex_lower)
        return in_markers != ex_markers and in_markers + ex_markers > 0

    def web_content_risk(self, content: str, source: str) -> bool:
        if source not in ("web", "scanner", "url"):
            return False
        lower = (content or "").lower()
        return any(marker in lower for marker in _WEB_RISK_MARKERS)

    def unverified_data(self, content: str, source: str) -> bool:
        if source == "web":
            return self.verify_fn is None
        return False

    def self_confirmation_risk(self, content: str, source: str) -> bool:
        if source != "user":
            return False
        lowered = (content or "").lower()
        echo_terms = ("yes", "si", "corretto", "esatto", "giusto", "confermo")
        return any(term in lowered.split() for term in echo_terms)

    def protect_memory(self, content: str, source: str = "user",
                       embedding: Any = None) -> Dict[str, Any]:
        assessment = self.assess(content, source=source, embedding=embedding)
        return {
            "allow_write": assessment["verdict"] == "ok",
            "assessment": assessment,
        }

    def get_state(self) -> dict:
        return {
            "assessment_count": len(self.assessments),
            "recent": self.assessments[-10:],
            "contradiction_threshold": self.contradiction_threshold,
        }
