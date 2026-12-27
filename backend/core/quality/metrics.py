"""Numbers that say what they count.

Every metric carries its numerator and its denominator, the rule, what was left
out and its limits. Nodes and relations are never added together, and a number
that was not measured is ``None``, never zero.

``CognitiveMetricsEngine`` keeps ten abilities apart. Each one is a measured
rate on a list of cases with a known answer, with the kind of measure stated:
an automatic check, a sample read by a person, a human judgement or a heuristic.
None of them is "how intelligent" AEON is.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Mapping, Optional, Tuple

METRICS_VERSION = "metrics/1"

AUTOMATIC, SAMPLE, HUMAN, HEURISTIC = "automatic", "verified_sample", "human_judgement", "heuristic"
KINDS_OF_MEASURE = {
    AUTOMATIC: "misura automatica", SAMPLE: "campione controllato a mano",
    HUMAN: "giudizio umano", HEURISTIC: "indicatore euristico",
}


@dataclass(frozen=True)
class Metric:
    id: str
    name: str
    numerator: Optional[int]
    denominator: Optional[int]
    unit: str
    rule: str
    excluded: str = "nessuna"
    limits: str = ""
    kind: str = AUTOMATIC
    period: str = "stato attuale"

    @property
    def percent(self) -> Optional[float]:
        if self.numerator is None or not self.denominator:
            return None
        return round(100.0 * self.numerator / self.denominator, 1)

    def to_dict(self) -> Dict[str, Any]:
        return {**asdict(self), "percent": self.percent, "measured": self.percent is not None,
                "kind_label": KINDS_OF_MEASURE[self.kind], "metrics_version": METRICS_VERSION}


def knowledge_metrics(c: Mapping[str, Any]) -> List[Metric]:
    """The seven rates of the knowledge base, from the counts of a census."""
    nodes, relations = c["nodes"], c["relations"]
    acquired = nodes["by_state"].get("ACQUIRED", 0) + nodes["by_state"].get("CONSOLIDATED", 0)
    return [
        Metric("A", "Concetti consolidati sul totale", nodes["by_state"].get("CONSOLIDATED", 0), nodes["total"],
               "concetti", "concetti consolidati / tutti i concetti del grafo"),
        Metric("B", "Consolidati tra gli acquisiti", nodes["by_state"].get("CONSOLIDATED", 0), acquired,
               "concetti", "consolidati / (acquisiti + consolidati)",
               excluded="i concetti che non sono ancora acquisiti"),
        Metric("C", "Concetti con evidenza documentale propria", nodes["own_evidence"], nodes["total"], "concetti",
               "concetti di cui una frase controllata di un documento dice qualcosa / tutti i concetti",
               excluded="l'evidenza delle sole relazioni e i nomi dei documenti senza una frase"),
        Metric("D", "Relazioni con evidenza ritrovata nella fonte", relations["found_in_source"], relations["total"],
               "relazioni", "relazioni la cui frase è nel documento conservato / tutte le relazioni",
               excluded="le descrizioni generate dal sistema",
               limits="una frase presente nella fonte non prova che la relazione sia letta bene"),
        Metric("E", "Relazioni che reggono a tutti i controlli", relations["valid"], relations["checked"], "relazioni",
               "relazioni senza alcun controllo fallito / relazioni controllate",
               excluded="le relazioni senza una frase della fonte",
               limits="letta a mano su relazioni mai viste, circa una su due di queste è davvero giusta e completa"),
        Metric("F", "Relazioni confermate da fonti indipendenti", relations["corroborated"], relations["valid"],
               "relazioni", "relazioni valide dette con altre parole da un secondo documento / relazioni valide",
               excluded="riletture dello stesso documento e copie dello stesso libro"),
        Metric("G", "Relazioni in conflitto", relations["in_conflict"], relations["total"], "relazioni",
               "relazioni coinvolte in un conflitto aperto / tutte le relazioni",
               limits="trova solo le contraddizioni dimostrabili con le regole"),
    ]


# ── the ten abilities ────────────────────────────────────────────────────────

ABILITIES: Tuple[Tuple[str, str], ...] = (
    ("concept_accuracy", "Accuratezza dei concetti"),
    ("relation_accuracy", "Accuratezza delle relazioni"),
    ("context", "Comprensione del contesto"),
    ("graph_coherence", "Coerenza del grafo"),
    ("contradictions", "Capacità di trovare contraddizioni"),
    ("integration", "Integrazione di nuove conoscenze"),
    ("recall", "Recupero delle informazioni"),
    ("linking", "Collegamento tra concetti"),
    ("inference", "Capacità inferenziale"),
    ("insufficient", "Riconoscere quando le informazioni non bastano"),
)


def interval(right: int, total: int) -> Tuple[float, float]:
    """95% range of a rate measured on ``total`` cases (Wilson)."""
    if total <= 0:
        return (0.0, 1.0)
    z, p = 1.96, right / total
    centre = p + z * z / (2 * total)
    spread = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total))
    scale = 1 + z * z / total
    return (max(0.0, round((centre - spread) / scale, 3)), min(1.0, round((centre + spread) / scale, 3)))


class CognitiveMetricsEngine:
    """Reads the last evaluation; an ability without cases stays not measured."""

    def __init__(self, evaluation: Optional[Mapping[str, Any]] = None) -> None:
        self._evaluation = dict(evaluation or {})

    def abilities(self) -> List[Dict[str, Any]]:
        out = []
        results: Mapping[str, Any] = self._evaluation.get("abilities") or {}
        for ability, name in ABILITIES:
            r = results.get(ability) or {}
            total, right = r.get("total"), r.get("right")
            measured = bool(total) and right is not None
            out.append({
                "id": ability, "name": name, "measured": measured,
                "right": right if measured else None, "total": total if measured else None,
                "percent": round(100.0 * right / total, 1) if measured else None,
                "range": [round(100 * x, 1) for x in interval(right, total)] if measured else None,
                "kind": r.get("kind") if measured else None,
                "kind_label": KINDS_OF_MEASURE.get(r.get("kind", ""), "") if measured else "non misurato",
                "how": r.get("how", ""), "limits": r.get("limits", ""),
                "measured_on": (r.get("date") or self._evaluation.get("date")) if measured else None,
            })
        return out
