"""The states a piece of knowledge goes through, and what each one requires.

A state is worked out from facts, never from a score and never from a word
being in the graph. Passing every automatic check makes a relation ACQUIRED:
measured by hand on 50 relations never seen before, only half of those that
pass are right (2026-12-25), so CONSOLIDATED also needs a second independent
source or the confirmation of a person.

Read-only: ``core.quality.ledger`` keeps the history.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

LIFECYCLE_VERSION = "lifecycle/1"

OBSERVED, EXTRACTED, CONTEXTUALIZED, EVIDENCE_VERIFIED, SEMANTICALLY_VALIDATED = (
    "OBSERVED", "EXTRACTED", "CONTEXTUALIZED", "EVIDENCE_VERIFIED", "SEMANTICALLY_VALIDATED")
INDEPENDENTLY_CORROBORATED, ACQUIRED, CONSOLIDATED, DISPUTED, DEPRECATED = (
    "INDEPENDENTLY_CORROBORATED", "ACQUIRED", "CONSOLIDATED", "DISPUTED", "DEPRECATED")
STATES = (OBSERVED, EXTRACTED, CONTEXTUALIZED, EVIDENCE_VERIFIED, SEMANTICALLY_VALIDATED,
          INDEPENDENTLY_CORROBORATED, ACQUIRED, CONSOLIDATED, DISPUTED, DEPRECATED)

#: In words, for the people who read the panel.
MEANING = {
    OBSERVED: "nessuna frase della fonte a sostegno",
    EXTRACTED: "letto in una frase di una fonte",
    CONTEXTUALIZED: "la frase lo afferma davvero (relazioni) o si sa di che cosa si tratta (concetti)",
    EVIDENCE_VERIFIED: "la frase è stata ritrovata nel documento",
    SEMANTICALLY_VALIDATED: "il significato regge a tutti i controlli",
    INDEPENDENTLY_CORROBORATED: "un secondo documento lo dice con parole sue",
    ACQUIRED: "disponibile per il ragionamento, con una sola fonte",
    CONSOLIDATED: "regge ai controlli, con la conferma di una seconda fonte o di una persona",
    DISPUTED: "in conflitto con altro, o la sua stessa fonte sembra dire altro",
    DEPRECATED: "non più in uso, conservato nella cronologia",
}


@dataclass(frozen=True)
class Transition:
    previous: Optional[str]
    state: str
    at: float
    reason: str
    module: str
    evidence: str
    source: str
    rules_version: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class Facts:
    """What is known about one relation or one concept when it is judged."""

    created_at: float = 0.0
    evidence: str = ""
    source: str = ""
    sentence: bool = False
    """A sentence (or table row) of a source, not a generated description."""
    in_context: bool = False
    """Relation: the sentence asserts it. Concept: its kind is known."""
    verified: bool = False
    """The sentence is really in the retained document."""
    meaning_ok: bool = False
    """Relation: no check failed. Concept: a checked sentence defines it."""
    independent_sources: int = 0
    acquirable: bool = True
    confirmed: bool = False
    """A person read it and confirmed it."""
    conflicts: Tuple[str, ...] = ()
    contradicted_by_source: str = ""
    """Why its own sentence does not say it, if so."""
    retired: str = ""
    """Why it was retired: superseded, or rejected by a person."""
    why_not: str = ""
    """What stopped it, in words."""


_Rule = Tuple[str, bool, Callable[[Facts], bool], str, str]
#: state, needed to go further, when it holds, why it holds, responsible module.
RULES: Sequence[_Rule] = (
    (EXTRACTED, True, lambda f: f.sentence, "una frase della fonte la riporta", "extraction"),
    (CONTEXTUALIZED, True, lambda f: f.in_context, "il contesto è chiaro", "context check"),
    (EVIDENCE_VERIFIED, True, lambda f: f.verified, "la frase è nel documento conservato", "evidence check"),
    (SEMANTICALLY_VALIDATED, True, lambda f: f.meaning_ok or f.confirmed,
     "nessuno dei controlli sul significato è fallito", "relation checks"),
    (INDEPENDENTLY_CORROBORATED, False, lambda f: f.independent_sources >= 2,
     "un secondo documento indipendente la conferma", "corroboration check"),
    (ACQUIRED, True, lambda f: f.acquirable, "è nel grafo e può essere usata", "knowledge graph"),
    (CONSOLIDATED, True, lambda f: f.independent_sources >= 2 or f.confirmed,
     "confermata da una seconda fonte indipendente o da una persona", "consolidation rule"),
)


def path(facts: Facts, at: float) -> List[Transition]:
    """Every step from the first encounter to the current state."""
    steps: List[Transition] = []

    def go(state: str, reason: str, module: str, when: float) -> None:
        steps.append(Transition(steps[-1].state if steps else None, state, when, reason, module,
                                facts.evidence, facts.source, LIFECYCLE_VERSION))

    go(OBSERVED, "registrata nel grafo", "knowledge graph", facts.created_at)
    for state, needed, holds, reason, module in RULES:
        if holds(facts):
            go(state, reason, module, facts.created_at if state == EXTRACTED else at)
        elif needed:
            break
    if facts.retired:
        go(DEPRECATED, facts.retired, "review", at)
    elif facts.contradicted_by_source and not facts.confirmed:
        go(DISPUTED, facts.contradicted_by_source, "relation checks", at)
    elif facts.conflicts:
        go(DISPUTED, "conflitto aperto: " + ", ".join(facts.conflicts[:3]), "conflict detection", at)
    return steps
