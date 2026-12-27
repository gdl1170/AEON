"""LinguisticConfidenceEngine: how often each step is right, as measured.

A confidence here is a share counted on the reference sentences annotated by hand
(``data/calibration.json``, written by ``tests/linguistic_reference/evaluate.py``):
"words read this way were right 97 times in 100". No number is made up: a way of
reading met fewer than ``ENOUGH`` times has no value and says so. The steps are
kept apart, because a sure language says nothing of an unsure reference.
"""
from __future__ import annotations

import json
import math
import os
from functools import lru_cache
from typing import Any, Dict, Optional, Tuple

from core.linguistic.contracts import CLEAR, LOW_CONFIDENCE, Token
from core.linguistic.morphology import DATA

LANGUAGE, LEMMA, GRAMMAR, MEANING = "language", "lemma", "grammar", "disambiguation"
SYNONYMY, ENTITY, PREDICATE, REFERENCE = "synonymy", "entity", "predicate", "reference"
COMPONENTS = {
    LANGUAGE: "riconoscimento della lingua", LEMMA: "forma base delle parole", GRAMMAR: "categoria grammaticale", MEANING: "scelta del significato",
    SYNONYMY: "sinonimi", ENTITY: "tipo delle entità", PREDICATE: "relazione normalizzata", REFERENCE: "riferimenti",
}
#: Fewer cases than this say nothing about a way of reading.
ENOUGH = 5


@lru_cache(maxsize=1)
def _measured() -> Dict[str, Any]:
    try:
        with open(os.path.join(DATA, "calibration.json"), encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return {"measured_on": "", "components": {}}


def language_way(share: float) -> str:
    return "netta" if share >= 0.9 else "chiara" if share >= 0.75 else "incerta"


def lemma_way(t: Token) -> str:
    return {"closed": "parola grammaticale", "lexicon": "lessico", "paradigm": "paradigma", "prefix": "prefisso"}.get(t.source, "ipotesi")


def grammar_way(t: Token) -> str:
    """How the class of a word was found: listed or guessed, alone or against another reading."""
    if t.pos == "PROPN" and t.source == "guess":
        return "nome riconosciuto dalla maiuscola"
    known = "nota" if t.source in ("closed", "lexicon", "paradigm") else "ignota"
    return f"{known}, " + ("una lettura" if not t.alternatives else "lettura netta" if t.confidence >= 2.0 else "letture vicine")


class LinguisticConfidenceEngine:
    def __init__(self, data: Optional[Dict[str, Any]] = None) -> None:
        self.data = data or _measured()

    def value(self, component: str, way: str) -> Tuple[Optional[float], int]:
        """(share right, cases). ``None`` when too few cases were measured."""
        also = self.data.get("also", {}).get(component, {}).get(way)      # measured elsewhere: the reference sentences hold too few of these
        right, cases = (also["right"], also["cases"]) if also else self.data["components"].get(component, {}).get("ways", {}).get(way, (0, 0))
        return (round(right / cases, 3) if cases >= ENOUGH else None), cases

    def average(self, component: str) -> Tuple[Optional[float], int]:
        right, cases = self.data["components"].get(component, {}).get("all", (0, 0))
        return (round(right / cases, 3) if cases >= ENOUGH else None), cases

    def state(self, component: str, way: str) -> str:
        """Low when this step is right less often, beyond chance, than the relations it leads to: it is then the weak link."""
        value, cases = self.value(component, way)
        relations, _ = self.average(PREDICATE)
        if value is None or relations is None:
            return CLEAR
        return LOW_CONFIDENCE if value + math.sqrt(max(value * (1 - value), 0.01) / cases) < relations else CLEAR

    def describe(self, component: str, way: str) -> Dict[str, Any]:
        value, cases = self.value(component, way)
        return {"component": component, "component_text": COMPONENTS[component], "way": way, "value": value, "cases": cases,
                "state": self.state(component, way), "text": f"giusta {round(value * 100)} volte su 100 ({cases} casi)" if value is not None else
                "non misurata: troppi pochi casi" if cases else "non misurata"}
