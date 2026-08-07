from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from models.lil_models import AirProposition, SupportStatus, UncertaintyCategory

log = logging.getLogger("aeon.uncertainty")

_THRESHOLDS: List[tuple] = [
    (0.9, UncertaintyCategory.CERTAIN),
    (0.75, UncertaintyCategory.CONFIDENT),
    (0.6, UncertaintyCategory.PROBABLE),
    (0.4, UncertaintyCategory.UNCERTAIN),
    (0.2, UncertaintyCategory.DOUBTFUL),
]


class UncertaintyRealizer:
    """Translates AIR confidence/uncertainty into calibrated natural
    language. Never asserts beyond what the cognitive state supports."""

    _PHRASES = {
        "it": {
            UncertaintyCategory.CERTAIN: [
                "Sono certo che {s}.",
                "È certo che {s}.",
            ],
            UncertaintyCategory.CONFIDENT: [
                "Sono ragionevolmente sicuro che {s}.",
                "Ritengo che {s}.",
            ],
            UncertaintyCategory.PROBABLE: [
                "Probabilmente {s}.",
                "È probabile che {s}.",
            ],
            UncertaintyCategory.UNCERTAIN: [
                "Potrebbe essere che {s}.",
                "Forse {s}.",
            ],
            UncertaintyCategory.DOUBTFUL: [
                "Ho dubbi su questo: {s}.",
                "Non è chiaro se {s}.",
            ],
            UncertaintyCategory.IGNORANT: [
                "Non ho ancora informazioni sufficienti per dire qualcosa su {s}.",
                "Al momento non posso esprimermi in modo affidabile su {s}.",
            ],
        },
        "en": {
            UncertaintyCategory.CERTAIN: [
                "I am certain that {s}.",
                "It is certain that {s}.",
            ],
            UncertaintyCategory.CONFIDENT: [
                "I am fairly confident that {s}.",
                "I believe that {s}.",
            ],
            UncertaintyCategory.PROBABLE: [
                "Probably {s}.",
                "It is likely that {s}.",
            ],
            UncertaintyCategory.UNCERTAIN: [
                "It might be that {s}.",
                "Perhaps {s}.",
            ],
            UncertaintyCategory.DOUBTFUL: [
                "I have doubts about this: {s}.",
                "It is unclear whether {s}.",
            ],
            UncertaintyCategory.IGNORANT: [
                "I do not yet have enough information to say anything about {s}.",
                "I cannot yet express myself reliably about {s}.",
            ],
        },
    }

    _STATUS_FRAMING = {
        "it": {
            SupportStatus.SUPPORTED: "confermato",
            SupportStatus.HYPOTHESIS: "si tratta di un'ipotesi non ancora confermata",
            SupportStatus.CONFLICT: "questo dato è in contrasto con altre informazioni che ho",
            SupportStatus.UNKNOWN: "non ho informazioni sufficienti",
        },
        "en": {
            SupportStatus.SUPPORTED: "confirmed",
            SupportStatus.HYPOTHESIS: "this is a hypothesis that has not been confirmed yet",
            SupportStatus.CONFLICT: "this conflicts with other information I have",
            SupportStatus.UNKNOWN: "I do not have sufficient information",
        },
    }

    _CONFLICT_PRESENTATION = {
        "it": "Ho informazioni contrastanti: alcuni dati dicono che {a}, altri che {b}.",
        "en": "I have conflicting information: some data says {a}, other data says {b}.",
    }

    def __init__(self) -> None:
        self._generations = 0

    def categorize(self, confidence: float) -> UncertaintyCategory:
        confidence = max(0.0, min(1.0, confidence))
        for threshold, category in _THRESHOLDS:
            if confidence >= threshold:
                return category
        return UncertaintyCategory.IGNORANT

    def realize(
        self,
        confidence: float,
        language: str = "it",
        status: Optional[SupportStatus] = None,
        doubt_reasons: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        category = self.categorize(confidence)
        if status == SupportStatus.UNKNOWN:
            category = UncertaintyCategory.IGNORANT
        phrases = self._PHRASES.get(language, self._PHRASES["it"]).get(
            category, self._PHRASES["it"][UncertaintyCategory.UNCERTAIN]
        )
        template = phrases[self._generations % len(phrases)]
        self._generations += 1
        framing = self._STATUS_FRAMING.get(language, self._STATUS_FRAMING["it"]).get(
            status, ""
        ) if status else ""
        return {
            "category": category.value,
            "phrase": template,
            "certainty": round(float(confidence), 4),
            "status": status.value if status else None,
            "status_framing": framing,
            "doubt_reasons": (doubt_reasons or [])[:5],
        }

    def realize_proposition(
        self,
        proposition: AirProposition,
        language: str = "it",
    ) -> Dict[str, Any]:
        sentence = f"{proposition.subject} {proposition.predicate} {proposition.obj}".strip()
        status = proposition.status or SupportStatus.UNKNOWN
        realized = self.realize(proposition.confidence, language, status=status)
        phrase = realized["phrase"]
        if status == SupportStatus.UNKNOWN:
            subject = f"{proposition.subject} {proposition.obj}".strip()
            full = phrase.format(s=subject)
        elif status == SupportStatus.CONFLICT:
            alt = f"{proposition.subject} {proposition.obj}".strip()
            template = self._CONFLICT_PRESENTATION.get(language, self._CONFLICT_PRESENTATION["it"])
            full = template.format(a=alt, b="i dati precedenti")
        else:
            full = phrase.format(s=sentence)
        return {
            "proposition": proposition.to_dict(),
            "sentence": full,
            "uncertainty": realized,
        }

    def frame_status(self, status: SupportStatus, language: str = "it") -> str:
        return self._STATUS_FRAMING.get(language, self._STATUS_FRAMING["it"]).get(
            status, ""
        )

    def get_state(self) -> Dict[str, Any]:
        return {
            "generations": self._generations,
            "languages": list(self._PHRASES.keys()),
        }
