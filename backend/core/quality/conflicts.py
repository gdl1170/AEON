"""ConflictDetectionEngine: statements of the graph that cannot both hold.

Sharing a subject is no conflict: Python is a language and runs on Linux. The
verdicts come from ``core.conflict_semantics``; this module compares the
relations already in the graph with each other, adds kinds, definitions,
numbers and dates, and gives every conflict a state with its history. No
version of a statement is ever removed.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from core.conflict_semantics import Proposition, assess_pair, assess_role_pair, is_unique_holder_predicate
from core.quality.taxonomy import NODE_TYPES, class_of_phrase, disjoint, is_kind_of
from core.relation_verbalizer import RELATION_PHRASES

CONFLICT_VERSION = "conflicts/1"

DETECTED, UNDER_REVIEW, RESOLVED, UNRESOLVED, SUPERSEDED = (
    "DETECTED", "UNDER_REVIEW", "RESOLVED", "UNRESOLVED", "SUPERSEDED")
CONFLICT_STATES = (DETECTED, UNDER_REVIEW, RESOLVED, UNRESOLVED, SUPERSEDED)
#: Still weigh on the relations involved.
OPEN = frozenset((DETECTED, UNDER_REVIEW, UNRESOLVED))
#: Where each state may go. A resolved conflict that shows up again reopens.
ALLOWED: Dict[str, frozenset] = {
    DETECTED: frozenset((UNDER_REVIEW, RESOLVED, UNRESOLVED, SUPERSEDED)),
    UNDER_REVIEW: frozenset((RESOLVED, UNRESOLVED, SUPERSEDED)),
    UNRESOLVED: frozenset((UNDER_REVIEW, RESOLVED, SUPERSEDED)),
    RESOLVED: frozenset((UNDER_REVIEW, SUPERSEDED)),
    SUPERSEDED: frozenset((DETECTED,)),
}

INCOMPATIBLE_RELATIONS, DIVERGENT_DEFINITIONS, CONTRADICTORY_CLASSES = (
    "incompatible_relations", "divergent_definitions", "contradictory_classifications")
INCOMPATIBLE_VALUES, OUTDATED = "incompatible_attributes", "outdated_information"
KINDS = {
    INCOMPATIBLE_RELATIONS: "relazioni incompatibili",
    DIVERGENT_DEFINITIONS: "definizioni divergenti",
    CONTRADICTORY_CLASSES: "classificazioni contraddittorie",
    INCOMPATIBLE_VALUES: "valori diversi per la stessa proprietà",
    OUTDATED: "informazione legata a un momento",
}

_NUMBER = re.compile(r"\b\d+(?:[.,]\d+)*\b")
#: "la versione corrente è la 5": true when the book was written.
_DATED = re.compile(
    r"\b(?:attualmente|al\s+momento|ad\s+oggi|oggigiorno|a\s+tutt'oggi|versione\s+(?:attuale|corrente|più\s+recente)|"
    r"currently|at\s+present|as\s+of\s+(?:today|\d{4})|at\s+the\s+time\s+of\s+writing|(?:current|latest)\s+version)\b",
    re.IGNORECASE)
_YEAR = re.compile(r"\b(?:19|20)\d\d\b")


@dataclass(frozen=True)
class Statement:
    """One relation of the graph, as the detector reads it."""

    id: str
    subject: str
    predicate: str
    object: str
    source: str = ""
    evidence: str = ""
    group: str = ""
    """The document, or the first of its copies."""


@dataclass(frozen=True)
class Conflict:
    id: str
    kind: str
    items: Tuple[str, ...]
    subject: str
    reason: str
    sources: Tuple[str, ...]
    claims: Tuple[str, ...]

    @property
    def between_sources(self) -> bool:
        return len(set(self.sources)) > 1

    def to_dict(self) -> Dict[str, Any]:
        return {"id": self.id, "kind": self.kind, "kind_label": KINDS[self.kind], "items": list(self.items),
                "subject": self.subject, "reason": self.reason, "sources": list(self.sources),
                "claims": list(self.claims), "between_sources": self.between_sources,
                "rules_version": CONFLICT_VERSION}


def _norm(text: str) -> str:
    return " ".join(str(text).split()).casefold()


def statement_text(subject: str, predicate: str, obj: str) -> str:
    """A relation in the words AEON uses in its answers."""
    return f"{subject} {RELATION_PHRASES.get(predicate, (predicate.replace('_', ' '),))[0]} {obj}"


def _conflict(kind: str, subject: str, reason: str, statements: Sequence[Statement]) -> Conflict:
    ordered = sorted(statements, key=lambda s: s.id)
    items = tuple(s.id for s in ordered)
    digest = hashlib.sha256("\x1f".join((kind, *items)).encode()).hexdigest()[:12]
    return Conflict(f"cf_{digest}", kind, items, subject, reason, tuple(s.group or s.source for s in ordered),
                    tuple(statement_text(s.subject, s.predicate, s.object) for s in ordered))


class ConflictDetectionEngine:
    """Compares statements two by two, only where they can meet."""

    def __init__(self, ontology: Any = None) -> None:
        self._ontology = ontology

    def detect(self, statements: Sequence[Statement]) -> List[Conflict]:
        found: Dict[str, Conflict] = {}
        by_subject: Dict[str, List[Statement]] = {}
        by_role: Dict[Tuple[str, str], List[Statement]] = {}
        for s in statements:
            by_subject.setdefault(_norm(s.subject), []).append(s)
            if is_unique_holder_predicate(s.predicate):
                by_role.setdefault((s.predicate, _norm(s.object)), []).append(s)

        def add(conflict: Optional[Conflict]) -> None:
            if conflict is not None:
                found.setdefault(conflict.id, conflict)

        for group in by_subject.values():
            for i, a in enumerate(group):
                for b in group[i + 1:]:
                    add(self._pair(a, b))
        for holders in by_role.values():
            for i, a in enumerate(holders):
                for b in holders[i + 1:]:
                    if _norm(a.subject) != _norm(b.subject):
                        add(self._role(a, b))
        for a in statements:
            for b in by_subject.get(_norm(a.object), ()):
                if a.id < b.id and _norm(b.object) == _norm(a.subject):
                    add(self._both_ways(a, b))
            if _DATED.search(a.evidence.replace("’", "'")):
                year = _YEAR.search(a.evidence)
                add(_conflict(OUTDATED, a.subject, "la frase vale per quando è stata scritta"
                              + (f" ({year.group(0)})" if year else ""), (a,)))
        return sorted(found.values(), key=lambda c: (c.kind, c.subject.casefold(), c.id))

    def _pair(self, a: Statement, b: Statement) -> Optional[Conflict]:
        if {a.predicate, b.predicate} == {"is_a", "disjoint_with"} and _norm(a.object) == _norm(b.object):
            return _conflict(INCOMPATIBLE_RELATIONS, a.subject,
                             f"«{a.subject}» è detto sia un «{a.object}» sia estraneo a «{a.object}»", (a, b))
        if a.predicate != b.predicate or _norm(a.object) == _norm(b.object):
            return None
        verdict = assess_pair(
            a.subject, a.predicate,
            Proposition(subject=a.subject, predicate=a.predicate, object=a.object, label=a.object),
            Proposition(subject=b.subject, predicate=b.predicate, object=b.object, label=b.object),
            ontology=self._ontology)
        if verdict.conflicting:
            return _conflict(INCOMPATIBLE_RELATIONS, a.subject, verdict.reason, (a, b))
        if a.predicate == "is_a":
            return self._classes(a, b)
        numbers = _NUMBER.findall(a.object), _NUMBER.findall(b.object)
        if (numbers[0] and numbers[1] and numbers[0] != numbers[1]
                and _norm(_NUMBER.sub("#", a.object)) == _norm(_NUMBER.sub("#", b.object))):
            return _conflict(INCOMPATIBLE_VALUES, a.subject,
                             f"la stessa proprietà vale «{a.object}» e «{b.object}»", (a, b))
        return None

    @staticmethod
    def _classes(a: Statement, b: Statement) -> Optional[Conflict]:
        first, second = class_of_phrase(a.object)[0], class_of_phrase(b.object)[0]
        if not first or not second or first == second:
            return None
        names = NODE_TYPES[first][1], NODE_TYPES[second][1]
        if disjoint(first, second):
            return _conflict(CONTRADICTORY_CLASSES, a.subject,
                             f"«{a.subject}» non può essere sia {names[0]} sia {names[1]}", (a, b))
        if (a.group or a.source) != (b.group or b.source) and not (
                is_kind_of(first, second) or is_kind_of(second, first)):
            return _conflict(DIVERGENT_DEFINITIONS, a.subject,
                             f"due fonti lo descrivono in modo diverso: {names[0]} e {names[1]}", (a, b))
        return None

    def _role(self, a: Statement, b: Statement) -> Optional[Conflict]:
        verdict = assess_role_pair(
            a.object, a.predicate,
            Proposition(subject=a.subject, predicate=a.predicate, object=a.object, label=a.subject),
            Proposition(subject=b.subject, predicate=b.predicate, object=b.object, label=b.subject),
            ontology=self._ontology)
        return _conflict(INCOMPATIBLE_RELATIONS, a.object, verdict.reason, (a, b)) if verdict.conflicting else None

    @staticmethod
    def _both_ways(a: Statement, b: Statement) -> Optional[Conflict]:
        """"A is a B" and "B is a A": one of the two is read backwards."""
        if a.predicate != b.predicate or a.predicate not in _ONE_WAY or _norm(a.subject) == _norm(a.object):
            return None
        return _conflict(INCOMPATIBLE_RELATIONS, a.subject, "la relazione è affermata in entrambe le direzioni", (a, b))


#: Relations that cannot hold in both directions.
_ONE_WAY = frozenset("is_a part_of contains composed_of derived_from created capital_of located_in causes "
                     "written_in implemented_in precedes subset_of superset_of born_in died_in".split())


def next_state(current: str, wanted: str) -> str:
    """Raises ``ValueError`` when a conflict cannot go from one state to the other."""
    if wanted not in CONFLICT_STATES:
        raise ValueError(f"unknown conflict state: {wanted}")
    if wanted not in ALLOWED.get(current, frozenset()):
        raise ValueError(f"a conflict cannot go from {current} to {wanted}")
    return wanted


def by_state(conflicts: Sequence[Mapping[str, Any]]) -> Dict[str, int]:
    return {s: sum(1 for c in conflicts if c.get("state") == s) for s in CONFLICT_STATES}
