"""Answer "Cosa succederebbe se X ...?" by following what X brings about in the graph.

A what-if is simulated, not imagined: from the concept the premise names, the
composer walks forward over edges the single census classifier calls extracted
(X causes / produces / enables / affects ... Y) and backward over dependencies
(Y requires / depends on / uses X). Every consequence is an existing edge with
its own source sentence. When the premise names no known concept, or the concept
has no such edge, the answer says so instead of guessing an outcome.

The memory simulator's result (``SimulationModule.simulate``) is reported next to
the graph walk as a second, independent reading; it never adds a consequence.

Read-only and deterministic: no model, no writes, no thresholds; the visit order
is fixed by predicate and label.
"""
from __future__ import annotations

import re
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from core.causal_chain import ChainStep, _is_extracted, _label, _step, _step_line
from core.knowledge_explanation import ABSTENTION_LEAD
from core.knowledge_intent_classifier import resolve_question_entity

COMPLETE = "complete"
INCOMPLETE = "incomplete"

ABSENCE = "absence"
PRESENCE = "presence"

MAX_HOPS = 3
MAX_CONSEQUENCES = 6

# X -[p]-> Y: a change in X reaches Y.
FORWARD_PREDICATES = frozenset({
    "causes", "produces", "enables", "affects", "improves", "protects",
    "controls", "supports", "creates", "generates", "provides", "leads_to",
})
# Y -[p]-> X: Y depends on X, so a change in X reaches Y.
DEPENDENCY_PREDICATES = frozenset({"requires", "depends_on", "uses", "based_on"})

_PREMISE = [
    re.compile(r"\bcosa\s+(?:succederebbe|accadrebbe|capiterebbe|succede|accade|"
               r"succederà|accadrà)\s+se\s+(?P<premise>.+?)\s*[?!.]*\s*$", re.IGNORECASE),
    re.compile(r"^\s*se\s+(?P<premise>.+?)\s*,?\s*cosa\s+(?:succederebbe|accadrebbe|"
               r"succede|accade)\b", re.IGNORECASE),
    re.compile(r"\bimmagina\s+che\s+(?P<premise>.+?)\s*[?!.]*\s*$", re.IGNORECASE),
    re.compile(r"\bwhat\s+(?:would\s+happen|happens|will\s+happen)\s+if\s+"
               r"(?P<premise>.+?)\s*[?!.]*\s*$", re.IGNORECASE),
    re.compile(r"\bwhat\s+if\s+(?P<premise>.+?)\s*[?!.]*\s*$", re.IGNORECASE),
]

_ABSENCE = re.compile(
    r"\b(?:mancass(?:e|ero)|non\s+ci\s+foss(?:e|ero)|non\s+esistess(?:e|ero)|"
    r"sparisse(?:ro)?|scomparisse(?:ro)?|venisse(?:ro)?\s+meno|smettess(?:e|ero)|"
    r"finisse(?:ro)?|si\s+esaurisse(?:ro)?|senza|eliminass\w*|togliess\w*|rimuovess\w*|"
    r"disappear\w*|vanish\w*|were\s+removed|was\s+removed|stopped|no\s+longer|without)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Consequence:
    target: str
    hops: int
    steps: Tuple[ChainStep, ...]

    def confidence(self) -> float:
        return min((s.confidence for s in self.steps), default=0.0)


@dataclass
class WhatIfResult:
    status: str
    premise: str
    subject: str
    polarity: str
    consequences: List[Consequence] = field(default_factory=list)
    simulation: Optional[Dict[str, Any]] = None

    @property
    def hops(self) -> int:
        return max((c.hops for c in self.consequences), default=0)

    def confidence(self) -> float:
        """As strong as the weakest step used; never a new number."""
        return min((c.confidence() for c in self.consequences), default=0.0)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "premise": self.premise,
            "subject": self.subject,
            "polarity": self.polarity,
            "hops": self.hops,
            "consequences": [
                {"target": c.target, "hops": c.hops,
                 "steps": [s.sentence() for s in c.steps],
                 "confidence": round(c.confidence(), 4)}
                for c in self.consequences
            ],
            "simulation": self.simulation,
        }

    def answer(self) -> str:
        return _complete_answer(self) if self.status == COMPLETE else _incomplete_answer(self)


def parse_what_if(query: str) -> Optional[str]:
    """The premise of a what-if question, else None."""
    text = str(query or "").strip()
    for pattern in _PREMISE:
        match = pattern.search(text)
        if match:
            premise = match.group("premise").strip(" ,;:")
            return premise or None
    return None


def premise_polarity(premise: str) -> str:
    return ABSENCE if _ABSENCE.search(str(premise or "")) else PRESENCE


def simulation_summary(result: Any) -> Optional[Dict[str, Any]]:
    """The memory simulator's own reading, as plain data."""
    if result is None:
        return None
    try:
        return {
            "predicted_outcome": str(getattr(result, "predicted_outcome", "")),
            "confidence": round(float(getattr(result, "confidence", 0.0)), 4),
            "risk_score": round(float(getattr(result, "risk_score", 0.0)), 4),
            "estimated_impact": round(float(getattr(result, "estimated_impact", 0.0)), 4),
        }
    except (TypeError, ValueError):
        return None


def _consequence_adjacency(kg: Any) -> Dict[str, List[Tuple[str, str, Any]]]:
    adjacency: Dict[str, List[Tuple[str, str, Any]]] = {}
    nodes = getattr(kg, "nodes", None) or {}
    for edge in getattr(kg, "edges", None) or []:
        if getattr(edge, "obsolete", False):
            continue
        predicate = str(getattr(edge, "relation_type", "") or "").lower()
        if predicate not in FORWARD_PREDICATES and predicate not in DEPENDENCY_PREDICATES:
            continue
        if not _is_extracted(edge):
            continue
        source_id, target_id = getattr(edge, "source_id", ""), getattr(edge, "target_id", "")
        if source_id == target_id or source_id not in nodes or target_id not in nodes:
            continue
        if predicate in FORWARD_PREDICATES:
            origin, reached = source_id, target_id
        else:
            origin, reached = target_id, source_id
        adjacency.setdefault(origin, []).append(
            (f"{predicate}|{_label(nodes[reached]).casefold()}", reached, edge))
    for neighbours in adjacency.values():
        neighbours.sort(key=lambda item: (item[0], item[1]))
    return adjacency


def _walk(kg: Any, start_id: str, adjacency: Dict[str, List[Tuple[str, str, Any]]]) -> List[Consequence]:
    out: List[Consequence] = []
    queue = deque([(start_id, [])])
    seen = {start_id}
    while queue and len(out) < MAX_CONSEQUENCES:
        node_id, path = queue.popleft()
        if len(path) >= MAX_HOPS:
            continue
        for _key, next_id, edge in adjacency.get(node_id, []):
            if next_id in seen:
                continue
            step = _step(kg, edge)
            if step is None:
                continue
            seen.add(next_id)
            next_path = path + [step]
            out.append(Consequence(_label(kg.nodes.get(next_id)), len(next_path), tuple(next_path)))
            if len(out) >= MAX_CONSEQUENCES:
                break
            queue.append((next_id, next_path))
    return out


def build_what_if(query: str, kg: Any, simulation_result: Any = None) -> Optional[WhatIfResult]:
    """The simulated answer to ``query``; None when this composer does not apply.

    It applies only to a what-if whose premise names a known concept with content.
    """
    premise = parse_what_if(query)
    if premise is None or kg is None or not getattr(kg, "nodes", None):
        return None
    label = resolve_question_entity(premise + "?", kg)
    if not label:
        return None
    node = kg.find_node(label) if callable(getattr(kg, "find_node", None)) else None
    if node is None:
        return None
    consequences = _walk(kg, getattr(node, "id", ""), _consequence_adjacency(kg))
    status = COMPLETE if consequences else INCOMPLETE
    return WhatIfResult(status, premise, _label(node), premise_polarity(premise),
                        consequences, simulation_summary(simulation_result))


def _targets(result: WhatIfResult) -> str:
    names = [c.target for c in result.consequences]
    return ", ".join(names[:-1]) + (" e " if len(names) > 1 else "") + names[-1]


def _complete_answer(result: WhatIfResult) -> str:
    if result.polarity == ABSENCE:
        lead = (f"Se {result.premise}, secondo il grafo ne risentirebbe ciò che dipende da "
                f"{result.subject}: {_targets(result)}.")
    else:
        lead = (f"Se {result.premise}, secondo il grafo l'effetto passerebbe da "
                f"{result.subject} a: {_targets(result)}.")
    lines = [lead, "", "Simulazione (relazioni con evidenza estratta, in ordine di distanza):"]
    for i, consequence in enumerate(result.consequences, start=1):
        chain = " → ".join(step.sentence() for step in consequence.steps)
        last = consequence.steps[-1]
        lines.append(_step_line(i, last).replace(last.sentence(), chain, 1))
    if result.simulation:
        sim = result.simulation
        lines += ["", f"Verifica in memoria: fiducia {sim['confidence']:.2f}, rischio "
                      f"{sim['risk_score']:.2f} ({sim['predicted_outcome']})."]
    lines += ["", "È una simulazione sulle relazioni note: non prevede l'entità né i tempi "
                  "degli effetti, e non aggiunge conseguenze che le fonti non riportano."]
    return "\n".join(lines)


def _incomplete_answer(result: WhatIfResult) -> str:
    lines = [
        ABSTENTION_LEAD,
        "",
        f"Simulazione non possibile: conosco {result.subject}, ma nel grafo non ha relazioni "
        "causali o di dipendenza con evidenza estratta, quindi non posso dire cosa "
        f"succederebbe se {result.premise}.",
    ]
    if result.simulation:
        sim = result.simulation
        lines += ["", f"Verifica in memoria: fiducia {sim['confidence']:.2f} "
                      f"({sim['predicted_outcome']})."]
    return "\n".join(lines)
