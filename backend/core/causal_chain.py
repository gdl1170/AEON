"""Answer "Perché X è Y?" by chaining relations really extracted from sources.

Walks the Knowledge Graph from the subject to a node that names the property,
using only edges the single census classifier calls extracted. Nothing is added:
every step is an existing edge with its own source sentence, and when no path
exists the answer says the chain is incomplete instead of guessing a link.

Read-only and deterministic: no model, no writes, no thresholds, and the visit
order is fixed by predicate and label, never by insertion order.
"""
from __future__ import annotations

import re
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from core.knowledge_explanation import ABSTENTION_LEAD
from core.knowledge_intent_classifier import (
    find_node_by_number_variant,
    same_word_or_number_variant,
)
from core.relation_verbalizer import (
    _relation_phrase,
    is_affirmed,
    is_yes_no_question,
    normalize_relation,
)

COMPLETE = "complete"
INCOMPLETE = "incomplete"

MAX_HOPS = 4
KNOWN_RELATIONS_SHOWN = 5

_WHY_COPULA = re.compile(
    r"^\s*(?:perch[eéè]'?|per\s+quale\s+motivo)\s+(?P<subject>.+?)\s+"
    r"(?:è|e'|sono|ha|hanno)\s+(?P<property>.+?)\s*[?!.]*\s*$",
    re.IGNORECASE,
)
_LEAD_ARTICLE = re.compile(
    r"^(?:il|lo|la|i|gli|le|un|uno|una|l['’]|un['’])\s*", re.IGNORECASE)
_WORD = re.compile(r"[0-9a-zà-ÿ]+")
_PROPERTY_FILLERS = frozenset({
    "il", "lo", "la", "i", "gli", "le", "l", "un", "uno", "una", "di", "del",
    "della", "dello", "dei", "degli", "delle", "così", "cosi", "molto", "tanto",
    "tanta", "tanti", "tante", "più", "piu", "poco", "troppo", "sempre", "spesso",
    "anche", "ancora", "proprio", "davvero",
})
# These only say that two things occur together. They explain nothing.
_NOT_EXPLANATORY = frozenset({"associated_with", "related", "co_occurring"})
# An edge pointing AT a node explains it only when it names what brings it about.
_REASON_WHEN_INCOMING = frozenset({"causes", "enables"})


@dataclass(frozen=True)
class ChainStep:
    subject: str
    phrase: str
    obj: str
    predicate: str
    evidence: str
    source: str
    confidence: float

    def sentence(self) -> str:
        return f"{self.subject} {self.phrase} {self.obj}"


@dataclass
class ChainResult:
    status: str
    subject: str
    property_text: str
    steps: List[ChainStep] = field(default_factory=list)

    @property
    def hops(self) -> int:
        return len(self.steps) if self.status == COMPLETE else 0

    def confidence(self) -> float:
        """A chain is as strong as its weakest step; never a new number."""
        return min((s.confidence for s in self.steps), default=0.0)

    def answer(self) -> str:
        return _complete_answer(self) if self.status == COMPLETE else _incomplete_answer(self)


def parse_why_question(query: str) -> Optional[Tuple[str, str]]:
    """``(subject, property)`` of "Perché X è/ha Y?", else None."""
    match = _WHY_COPULA.match(str(query or ""))
    if match is None:
        return None
    subject = _LEAD_ARTICLE.sub("", match.group("subject").strip()).strip()
    prop = match.group("property").strip()
    if not subject or not _property_words(prop):
        return None
    return subject, prop


def _property_words(text: str) -> List[str]:
    words = _WORD.findall(str(text or "").casefold().replace("’", "'"))
    return [w for w in words if w not in _PROPERTY_FILLERS]


def _label(node: Any) -> str:
    return str(getattr(node, "label", None) or getattr(node, "name", None) or "")


def _names_property(label: str, property_words: List[str]) -> bool:
    label_words = _WORD.findall(label.casefold())
    return all(
        any(same_word_or_number_variant(word, have) for have in label_words)
        for word in property_words
    )


def _same_words(label: str, property_words: List[str]) -> bool:
    """The label names exactly the asked concept, not a narrower one."""
    have = _property_words(label)
    return len(have) == len(property_words) and all(
        same_word_or_number_variant(a, b) for a, b in zip(have, property_words))


def _first_text(values: Any) -> str:
    for value in values or []:
        text = str(value or "").strip()
        if text:
            return text
    return ""


def _is_extracted(edge: Any) -> bool:
    from core import evidence_census
    return evidence_census.edge_evidence_class(edge)[0] == evidence_census.EXTRACTED


def _adjacency(kg: Any) -> Dict[str, List[Tuple[str, str, Any]]]:
    """``node id -> [(sort key, next node id, edge), ...]``, extracted edges only."""
    adjacency: Dict[str, List[Tuple[str, str, Any]]] = {}
    nodes = getattr(kg, "nodes", None) or {}
    for edge in getattr(kg, "edges", None) or []:
        predicate = str(getattr(edge, "relation_type", "") or "").lower()
        if predicate in _NOT_EXPLANATORY or not _is_extracted(edge):
            continue
        source_id, target_id = getattr(edge, "source_id", ""), getattr(edge, "target_id", "")
        source_node, target_node = nodes.get(source_id), nodes.get(target_id)
        if source_node is None or target_node is None or source_id == target_id:
            continue
        adjacency.setdefault(source_id, []).append(
            (f"{predicate}|{_label(target_node).casefold()}", target_id, edge))
        if predicate in _REASON_WHEN_INCOMING:
            adjacency.setdefault(target_id, []).append(
                (f"{predicate}|{_label(source_node).casefold()}", source_id, edge))
    for neighbours in adjacency.values():
        neighbours.sort(key=lambda item: (item[0], item[1]))
    return adjacency


def _step(kg: Any, edge: Any) -> Optional[ChainStep]:
    """One edge as a step, or None when its own sentence does not support it."""
    source_label = _label(kg.nodes.get(edge.source_id))
    target_label = _label(kg.nodes.get(edge.target_id))
    evidence = _first_text(getattr(edge, "evidence", None))
    relation = {
        "relation_type": edge.relation_type,
        "direction": "out",
        "target": target_label,
        "evidence": evidence,
        "evidences": list(getattr(edge, "evidence", None) or []),
    }
    relation = normalize_relation(relation, source_label)
    if not is_affirmed(relation, source_label):
        return None
    phrase = _relation_phrase(relation, source_label)
    return ChainStep(
        subject=source_label,
        phrase=phrase,
        obj=target_label,
        predicate=str(edge.relation_type),
        evidence=evidence,
        source=str(getattr(edge, "source", "") or ""),
        confidence=float(getattr(edge, "confidence", 0.0) or 0.0),
    )


def _shortest_path(kg: Any, start_id: str, property_words: List[str],
                   adjacency: Dict[str, List[Tuple[str, str, Any]]],
                   predicate: str = "", exact: bool = False) -> List[Any]:
    found = _same_words if exact else _names_property
    queue = deque([(start_id, [])])
    seen = {start_id}
    while queue:
        node_id, path = queue.popleft()
        if len(path) >= MAX_HOPS:
            continue
        for _key, next_id, edge in adjacency.get(node_id, []):
            if next_id in seen or _step(kg, edge) is None:
                continue
            if predicate and str(edge.relation_type).lower() != predicate:
                continue
            next_path = path + [edge]
            if found(_label(kg.nodes.get(next_id)), property_words):
                return next_path
            seen.add(next_id)
            queue.append((next_id, next_path))
    return []


def build_causal_chain(query: str, kg: Any) -> Optional[ChainResult]:
    """The chain answering ``query``; None when this composer does not apply.

    It applies only to a "Perché X è Y?" whose subject is a node with at least one
    relation extracted from a source. Every other question keeps its own path.
    """
    parsed = parse_why_question(query)
    if parsed is None or kg is None or not callable(getattr(kg, "find_node", None)):
        return None
    subject, prop = parsed
    node = kg.find_node(subject)
    if node is None:
        node = find_node_by_number_variant(kg, _WORD.findall(subject.casefold()))
    if node is None:
        return None
    property_words = _property_words(prop)
    adjacency = _adjacency(kg)
    node_id = getattr(node, "id", "")
    known = [
        step for step in (_step(kg, edge) for _key, _next, edge in adjacency.get(node_id, []))
        if step is not None
    ]
    if not known:
        return None
    path = _shortest_path(kg, node_id, property_words, adjacency)
    if path:
        return ChainResult(COMPLETE, _label(node), prop, [_step(kg, edge) for edge in path])
    return ChainResult(INCOMPLETE, _label(node), prop, known[:KNOWN_RELATIONS_SHOWN])


def _step_line(index: int, step: ChainStep) -> str:
    if "[record:" in step.evidence:
        origin = f"record strutturato, {step.source}" if step.source else "record strutturato"
        return f"{index}. {step.sentence()}. Fonte: {origin}"
    parts = [p for p in (step.source, f"«{step.evidence}»" if step.evidence else "") if p]
    return f"{index}. {step.sentence()}. Fonte: {', '.join(parts)}" if parts else f"{index}. {step.sentence()}."


def _complete_answer(chain: ChainResult) -> str:
    count = len(chain.steps)
    noun = "relazione" if count == 1 else "relazioni"
    joined = ", e ".join(step.sentence() for step in chain.steps)
    lines = [f"Perché {joined}.", "", f"Ragionamento ({count} {noun} con evidenza estratta):"]
    lines += [_step_line(i, step) for i, step in enumerate(chain.steps, start=1)]
    lines += ["", "Riporto solo relazioni presenti nelle fonti: il grafo non aggiunge altri passaggi."]
    return "\n".join(lines)


def _incomplete_answer(chain: ChainResult) -> str:
    lines = [
        ABSTENTION_LEAD,
        "",
        f"Catena incompleta: conosco {chain.subject}, ma nessuna relazione con evidenza "
        f"estratta lo collega a «{chain.property_text}». Non possiedo ancora conoscenza "
        "consolidata su questo collegamento.",
        "",
        f"Relazioni note su {chain.subject}:",
    ]
    lines += [_step_line(i, step) for i, step in enumerate(chain.steps, start=1)]
    return "\n".join(lines)


# "X è Y?" / "X fa parte di Y?": the two transitive predicates a yes/no answer may
# chain. Each chain uses one predicate only, so is_a and part_of never mix.
_POLAR = re.compile(
    r"^\s*(?P<subject>.+?)\s+(?:(?P<copula>è|e'|sono)|(?P<has>ha|hanno)|(?:fa|fanno)\s+parte\s+"
    r"(?:di|del|dello|della|dei|degli|delle|dell['’]))\s*(?P<object>.+?)\s*\?\s*$",
    re.IGNORECASE,
)
CONTRADICTION_LEAD = "Le premesse sono in contraddizione"


def _isa_paths(kg: Any, start_id: str,
               adjacency: Dict[str, List[Tuple[str, str, Any]]]) -> Dict[str, List[Any]]:
    """``node id -> shortest is_a path`` from start (the start itself at depth 0)."""
    paths: Dict[str, List[Any]] = {start_id: []}
    queue = deque([start_id])
    while queue:
        node_id = queue.popleft()
        if len(paths[node_id]) >= MAX_HOPS:
            continue
        for _key, next_id, edge in adjacency.get(node_id, []):
            if (next_id in paths or str(edge.relation_type).lower() != "is_a"
                    or _step(kg, edge) is None):
                continue
            paths[next_id] = paths[node_id] + [edge]
            queue.append(next_id)
    return paths


def _disjoint_step(kg: Any, edge: Any) -> ChainStep:
    """"nessun pesce è mammifero": the quantifier is the one the source used."""
    evidence = _first_text(getattr(edge, "evidence", None))
    words = evidence.split()
    quantifier = words[0].lower() if words and words[0].lower().startswith("nessun") else "nessun"
    return ChainStep(
        subject=f"{quantifier} {_label(kg.nodes.get(edge.source_id))}",
        phrase="è",
        obj=_label(kg.nodes.get(edge.target_id)),
        predicate="disjoint_with",
        evidence=evidence,
        source=str(getattr(edge, "source", "") or ""),
        confidence=float(getattr(edge, "confidence", 0.0) or 0.0),
    )


def _disjoint_proof(kg: Any, subject_id: str, target_id: str,
                    adjacency: Dict[str, List[Tuple[str, str, Any]]]) -> List[ChainStep]:
    """Steps proving that the subject is NOT the target, or [] when none exists."""
    ups = _isa_paths(kg, subject_id, adjacency)
    target_ups = _isa_paths(kg, target_id, adjacency)
    best: List[ChainStep] = []
    for edge in getattr(kg, "edges", None) or []:
        if str(getattr(edge, "relation_type", "")).lower() != "disjoint_with" or not _is_extracted(edge):
            continue
        for a, b in ((edge.source_id, edge.target_id), (edge.target_id, edge.source_id)):
            if a in ups and b in target_ups:
                steps = ([_step(kg, e) for e in ups[a]] + [_disjoint_step(kg, edge)]
                         + [_step(kg, e) for e in target_ups[b]])
                if not best or len(steps) < len(best):
                    best = steps
    return best


def _inherited_property(kg: Any, subject_id: str, property_words: List[str],
                        adjacency: Dict[str, List[Tuple[str, str, Any]]]) -> List[ChainStep]:
    """is_a chain to a class that "has" the asked property; the shortest one."""
    best: List[ChainStep] = []
    for node_id, path in _isa_paths(kg, subject_id, adjacency).items():
        for _key, next_id, edge in adjacency.get(node_id, []):
            if (str(edge.relation_type).lower() == "has"
                    and _same_words(_label(kg.nodes.get(next_id)), property_words)
                    and _step(kg, edge) is not None):
                steps = [_step(kg, e) for e in path] + [_step(kg, edge)]
                if not best or len(steps) < len(best):
                    best = steps
    return best


def _premises(steps: List[ChainStep]) -> str:
    return "; ".join(
        f"«{s.evidence}» ({s.source})" if s.source else f"«{s.evidence}»"
        for s in steps if s.evidence)


def _deduced(lead: str, steps: List[ChainStep]) -> str:
    text = lead + ", e ".join(s.sentence() for s in steps) + "."
    premises = _premises(steps)
    return f"{text} Premesse: {premises}." if premises else text


def deduction_lead(query: str, kg: Any) -> str:
    """Answer lead for a yes/no question the graph decides by deduction; else "".

    "Sì, per deduzione: ..." when extracted edges chain the subject to the asked
    class or property in two or more steps (a direct edge is the direct
    answer's job). "No, per deduzione: ..." only when a stated disjointness
    ("Nessun pesce è un mammifero") excludes it. Both at once are declared as
    contradictory premises, never resolved. Every step cites its own sentence;
    an absent chain returns "": it is never read as a "no".
    """
    text = str(query or "")
    if not is_yes_no_question(text):
        return ""
    match = _POLAR.match(text)
    if match is None or kg is None or not callable(getattr(kg, "find_node", None)):
        return ""
    subject = _LEAD_ARTICLE.sub("", match.group("subject").strip()).strip()
    property_words = _property_words(match.group("object"))
    node = kg.find_node(subject) if subject else None
    if node is None or not property_words:
        return ""
    node_id = getattr(node, "id", "")
    adjacency = _adjacency(kg)
    if match.group("has"):
        steps = _inherited_property(kg, node_id, property_words, adjacency)
        return _deduced("Sì, per deduzione: ", steps) if len(steps) >= 2 else ""
    predicate = "is_a" if match.group("copula") else "part_of"
    path = _shortest_path(kg, node_id, property_words, adjacency,
                          predicate=predicate, exact=True)
    yes = [_step(kg, edge) for edge in path]
    no: List[ChainStep] = []
    if predicate == "is_a":
        target = kg.find_node(_LEAD_ARTICLE.sub("", match.group("object").strip()).strip())
        if target is not None:
            no = _disjoint_proof(kg, node_id, getattr(target, "id", ""), adjacency)
    if yes and no:
        return (f"{CONTRADICTION_LEAD}: " + ", e ".join(s.sentence() for s in yes)
                + "; ma " + ", e ".join(s.sentence() for s in no)
                + f". Premesse: {_premises(yes + no)}.")
    if len(yes) >= 2:
        return _deduced("Sì, per deduzione: ", yes)
    if no:
        return _deduced("No, per deduzione: " if len(no) >= 2 else "No: ", no)
    return ""
