from __future__ import annotations

import logging
from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, List, Optional

from core.cognitive.confidence_engine import ConfidenceBreakdown
from core.utils import safe_confidence

log = logging.getLogger("aeon")


class ResponseMode(str, Enum):
    HIGH_CONFIDENCE = "high_confidence"
    MEDIUM_CONFIDENCE = "medium_confidence"
    LOW_CONFIDENCE = "low_confidence"
    EXPLORATORY = "exploratory"
    NO_KNOWLEDGE = "no_knowledge"


@dataclass
class ResponseModeResult:
    mode: ResponseMode
    confidence_score: float
    threshold_used: float
    explanation: str
    characteristics: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "mode": self.mode.value,
            "confidence_score": round(self.confidence_score, 4),
            "threshold_used": round(self.threshold_used, 4),
            "explanation": self.explanation,
            "characteristics": self.characteristics,
        }


class ResponseModeSelector:
    """Determines the appropriate response mode based on confidence breakdown.

    Uses graduated thresholds instead of binary cutoffs:
    - HIGH:   overall >= 0.70 AND memory_items exist
    - MEDIUM: overall >= 0.40 OR has reasoning output
    - LOW:    overall >= 0.15 OR has some memory items
    - EXPLORATORY: overall < 0.15 BUT some partial signals exist
    - NO_KNOWLEDGE: everything is zero
    """

    MODE_CHARACTERISTICS = {
        ResponseMode.HIGH_CONFIDENCE: {
            "label": "Direct answer with sources",
            "show_evidence": True,
            "show_reasoning": True,
            "show_confidence": True,
            "include_caveats": False,
            "verbosity": "standard",
        },
        ResponseMode.MEDIUM_CONFIDENCE: {
            "label": "Answer with explanation of certainty level",
            "show_evidence": True,
            "show_reasoning": True,
            "show_confidence": True,
            "include_caveats": True,
            "verbosity": "detailed",
        },
        ResponseMode.LOW_CONFIDENCE: {
            "label": "Exploratory answer acknowledging uncertainty",
            "show_evidence": True,
            "show_reasoning": True,
            "show_confidence": True,
            "include_caveats": True,
            "verbosity": "very_detailed",
        },
        ResponseMode.EXPLORATORY: {
            "label": "Hypothesis based on partial signals",
            "show_evidence": True,
            "show_reasoning": False,
            "show_confidence": True,
            "include_caveats": True,
            "verbosity": "minimal",
        },
        ResponseMode.NO_KNOWLEDGE: {
            "label": "Transparent admission of knowledge gap",
            "show_evidence": False,
            "show_reasoning": False,
            "show_confidence": True,
            "include_caveats": True,
            "verbosity": "minimal",
        },
    }

    def __init__(
        self,
        high_threshold: float = 0.70,
        medium_threshold: float = 0.40,
        low_threshold: float = 0.15,
    ):
        self._high = high_threshold
        self._medium = medium_threshold
        self._low = low_threshold

    def select(
        self,
        breakdown: ConfidenceBreakdown,
        memory_items: Optional[List[Any]] = None,
        reasoning_output: Optional[Any] = None,
        has_knowledge: bool = False,
    ) -> ResponseModeResult:
        overall = breakdown.overall
        has_items = bool(memory_items and len(memory_items) > 0)
        has_reasoning = reasoning_output is not None
        n_items = len(memory_items) if memory_items else 0

        is_all_zero = (
            breakdown.semantic_similarity < 0.01
            and breakdown.retrieval_quality < 0.01
            and breakdown.source_count < 0.01
            and breakdown.source_quality < 0.01
        )

        if is_all_zero and not has_items:
            mode = ResponseMode.NO_KNOWLEDGE
            threshold = 0.0
            explanation = "Nessuna conoscenza trovata per questa domanda."
        elif overall >= self._high and has_items:
            mode = ResponseMode.HIGH_CONFIDENCE
            threshold = self._high
            explanation = (
                f"Alta confidenza: similarita semantica {breakdown.semantic_similarity:.0%}, "
                f"{n_items} fonti, accordo neurale {breakdown.neuron_agreement:.0%}."
            )
        elif overall >= self._medium or (has_reasoning and has_items):
            mode = ResponseMode.MEDIUM_CONFIDENCE
            threshold = self._medium
            explanation = (
                f"Risposta con livello di certezza intermedio. "
                f"Confidenza complessiva: {overall:.0%}."
            )
        elif overall >= self._low or has_items:
            mode = ResponseMode.LOW_CONFIDENCE
            threshold = self._low
            explanation = (
                f"Risposta esplorativa: confidenza bassa ({overall:.0%}), "
                f"ma informazioni parziali disponibili."
            )
        elif overall > 0.01 or has_reasoning:
            mode = ResponseMode.EXPLORATORY
            threshold = self._low
            explanation = (
                f"Segnali parziali rilevati ({overall:.0%}). "
                f"Risposta ipotetica basata su elementi limitati."
            )
        else:
            mode = ResponseMode.NO_KNOWLEDGE
            threshold = 0.0
            explanation = "Informazioni insufficienti per generare una risposta."

        characteristics = dict(self.MODE_CHARACTERISTICS[mode])
        characteristics["overall_confidence"] = round(overall, 4)
        characteristics["n_sources"] = n_items
        characteristics["has_reasoning"] = has_reasoning

        return ResponseModeResult(
            mode=mode,
            confidence_score=overall,
            threshold_used=threshold,
            explanation=explanation,
            characteristics=characteristics,
        )
