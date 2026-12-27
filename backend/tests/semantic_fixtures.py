"""Shared ontological fixtures for R6/R7 conflict-semantics tests.

The certified F1/F2/F4/conflict-lifecycle suites assert that a *genuine*
semantic contradiction is detected (a programming language is not an animal;
the Earth is not a satellite). Under the coarse legacy rule those assertions
passed for the wrong reason — mere string difference.

R6/R7 now requires a contradiction to be **semantically demonstrated**. These
helpers therefore build a real ``OntologyEngine`` that *declares* the
disjointness the scenario needs, so the conflict is proven rather than guessed.

Nothing here is a production taxonomy: it is test-scoped ground truth for
"these two classes are disjoint", expressed through the ontology's own
``properties["disjoint_with"]`` contract.
"""

from __future__ import annotations

from typing import Dict, Tuple

from core.ontology_engine import ConceptType, EntityType, OntologyEngine

__all__ = [
    "ontology_with_disjoint",
    "contradiction_ontology",
    "COMPATIBLE_ONTOLOGY",
]


def ontology_with_disjoint(
    *pairs: Tuple[str, str], **types: str
) -> OntologyEngine:
    """Build an ontology declaring each pair as mutually disjoint classes.

    ``pairs`` are symmetric: A is_a B and B is_a A conflict.
    ``types`` optionally maps a class name to an ``EntityType``/``ConceptType``
    value (defaults to ``EntityType.CUSTOM``).
    """
    engine = OntologyEngine()
    declared: Dict[str, set] = {}
    for left, right in pairs:
        declared.setdefault(left, set()).add(right)
        declared.setdefault(right, set()).add(left)
    for name, disjoint in declared.items():
        kind = types.get(name) or "custom"
        entity = kind in {e.value for e in EntityType}
        props: Dict = {"disjoint_with": sorted(disjoint)}
        if entity:
            engine.add_entity(name, EntityType(kind), properties=props)
        else:
            engine.add_concept(name, ConceptType(kind), properties=props)
    return engine


def contradiction_ontology() -> OntologyEngine:
    """Ground truth for the certified "real contradiction" fixtures.

    ``animale`` and ``linguaggio`` are disjoint classes: nothing can be both.
    ``satellite`` and ``pianeta`` are disjoint in the taxonomy these tests
    use (an orbiting body vs. a planet).
    """
    return ontology_with_disjoint(
        ("animale", "linguaggio"),
        ("satellite", "pianeta"),
    )


def lifecycle_ontology() -> OntologyEngine:
    """Ground truth for the F4 state-transition/conflict-lifecycle fixtures.

    The lifecycle suite submits a corrected type for a subject whose
    consolidated knowledge asserts a *different* class; declaring the two
    disjoint is what makes that correction a demonstrated contradiction
    instead of a guess.
    """
    return ontology_with_disjoint(
        ("linguaggio_v1", "linguaggio"),
        ("animale", "linguaggio"),
        ("satellite", "pianeta"),
        ("luna", "sole"),
        ("luna", "pianeta"),
    )


# An ontology that is populated but declares NO disjointness among the classes
# used by the "compatible / unknown" scenarios: used to assert that absent a
# disproof the detector yields COMPATIBLE or UNKNOWN rather than a manufactured
# conflict. The declared pair is deliberately unrelated to those scenarios.
COMPATIBLE_ONTOLOGY = ontology_with_disjoint(
    ("materia", "energia"),
)


def type_ontology(*names: str) -> OntologyEngine:
    """Ontology that knows the given class names but asserts no disjointness."""
    engine = OntologyEngine()
    for name in names:
        engine.add_entity(name, EntityType.CUSTOM)
    return engine
