"""DECLARED predicate inventory for the RC-10 benchmark.

Why a separate module
---------------------
The epic must prove that the system answers *from its own rules*.  A benchmark
that scores "the extractor emits the string I expected" measures the string,
not the meaning.  So the scoring is done in **declared semantic classes**:

- every ground-truth predicate (Italian lemma) belongs to exactly one class;
- every predicate the *system* can emit (``core.enhanced_knowledge_graph.
  RELATION_TAXONOMY``) is mapped into the same classes;
- a fact is matched at **L2** when the (subject, object) pair is right *and*
  the system predicate falls in the same class as the ground-truth predicate;
- a fact is matched at **L1** when only the (subject, object) pair is right.

This is declared BEFORE any measurement and is part of the frozen manifest.
It is deliberately not derived from what the extractor happens to output: the
classes below are the semantics of the relations, and a class that the system
cannot currently express is an *unreachable* fact (an honest zero, which is
exactly what K2 must be able to move).

Nothing here reads the runtime.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Dict, FrozenSet, Iterable, List, Sequence, Tuple

# --------------------------------------------------------------------------
# 1. Semantic classes (the "relation vocabulary" of the benchmark)
# --------------------------------------------------------------------------
IDENTITY = "identity"
MERONYMY = "meronymy"           # whole <-> part
LOCATION = "location"           # geographic position / attribution of place
ORIGIN = "origin"               # birth / foundation / death-place / provenance
CREATION = "creation"           # who produced what (author/artist/inventor)
ASSOCIATION = "association"     # a is linked to b (usage, support, membership)
COMPOSITION = "composition"     # a is made of b (substances, components)
PROPERTY = "property"           # a has the quality b
TEMPORAL = "temporal"           # a precedes b
CAUSAL = "causal"               # a produces/enables/requires/improves b
OPERATION = "operation"         # a does b (generic agent->object action)
QUANTITY = "quantity"           # a measures/equals b

# --------------------------------------------------------------------------
# 2. Ground-truth predicate -> class (Italian lemmas used in corpus.py)
# --------------------------------------------------------------------------
GT_PREDICATE_CLASS: Dict[str, str] = {
    # identity
    "is_a": IDENTITY,
    "same_as": IDENTITY,
    # meronymy
    "part_of": MERONYMY,
    "has_part": MERONYMY,
    "contains": MERONYMY,
    # location
    "located_in": LOCATION,
    "crosses": LOCATION,
    "borders": LOCATION,
    "hosts": LOCATION,
    "plays_in": LOCATION,
    "produced_in": LOCATION,
    "traveled_to": LOCATION,
    "written_in": LOCATION,
    "held_in": LOCATION,
    "works_at": LOCATION,
    "capital_of": LOCATION,
    # origin
    "born_in": ORIGIN,
    "died_in": ORIGIN,
    "founded_in": ORIGIN,
    "originated_in": ORIGIN,
    "derived_from": ORIGIN,
    # creation
    "created": CREATION,
    "wrote": CREATION,
    "painted": CREATION,
    "sculpted": CREATION,
    "composed": CREATION,
    "invented": CREATION,
    "produces": CREATION,
    "won": CREATION,
    "produced_by": CREATION,
    "created_by": CREATION,
    "signed": CREATION,
    "founded": ORIGIN,
    "discovered": OPERATION,
    "conquered": OPERATION,
    "defeated": OPERATION,
    "transports": OPERATION,
    "flows_into": LOCATION,
    "functions": OPERATION,
    "hosted_by": LOCATION,
    # association
    "uses": ASSOCIATION,
    "supports": ASSOCIATION,
    "related": ASSOCIATION,
    "association": ASSOCIATION,
    "coordinates": ASSOCIATION,
    "precedes": TEMPORAL,
    "follows": TEMPORAL,
    # composition
    "composed_of": COMPOSITION,
    # property
    "has_property": PROPERTY,
    # causal
    "causes": CAUSAL,
    "enables": CAUSAL,
    "improves": CAUSAL,
    "requires": CAUSAL,
    "depends_on": CAUSAL,
    "affects": CAUSAL,
    "slows": CAUSAL,
    "based_on": CAUSAL,
    "implemented_in": LOCATION,
    "reduces": CAUSAL,
    "protects": CAUSAL,
    "accelerates": CAUSAL,
    "frees": CAUSAL,
    # operation (agent -> object generic actions)
    "orbits": OPERATION,
    "pumps": OPERATION,
    "controls": OPERATION,
    "manages": OPERATION,
    "extracts": OPERATION,
    "writes": OPERATION,
    "reads": OPERATION,
    "collects": OPERATION,
    "acquires": OPERATION,
    "tracks": OPERATION,
    "signs": OPERATION,
    "recognises": OPERATION,
    "compares": OPERATION,
    "encrypts": OPERATION,
    "filters": OPERATION,
    "resolves": OPERATION,
    "distributes": OPERATION,
    "reports": OPERATION,
    "measures": OPERATION,
    "solves": OPERATION,
    "stores": OPERATION,
    "copies": OPERATION,
    "duplicates": OPERATION,
    "groups": OPERATION,
    "records": OPERATION,
    "observes": OPERATION,
    "represents": OPERATION,
    "delegates": OPERATION,
    "proves": OPERATION,
    "emulates": OPERATION,
    "provides": OPERATION,
    "joins": OPERATION,
    "verifies": OPERATION,
    "runs_in": OPERATION,
    "releases": OPERATION,
    "restores": OPERATION,
    "describes": OPERATION,
    "defines": OPERATION,
    "exposes": OPERATION,
    "encapsulates": OPERATION,
    "connects": OPERATION,
    "explains": OPERATION,
    "clarifies": OPERATION,
    "translates": OPERATION,
    "guarantees": OPERATION,
    "starts": OPERATION,
    "orchestrates": OPERATION,
    "queries": OPERATION,
    "extends": OPERATION,
    "answers": OPERATION,
    "sends": OPERATION,
    # quantity
    "equals": QUANTITY,
}

# --------------------------------------------------------------------------
# 3. System predicate (RELATION_TAXONOMY) -> class
# --------------------------------------------------------------------------
SYSTEM_PREDICATE_CLASS: Dict[str, str] = {
    "is_a": IDENTITY,
    "specializes": IDENTITY,
    "part_of": MERONYMY,
    "contains": MERONYMY,
    "superset_of": MERONYMY,
    "subset_of": MERONYMY,
    "causes": CAUSAL,
    "caused_by": CAUSAL,
    "affects": CAUSAL,
    "depends_on": CAUSAL,
    "requires": CAUSAL,
    "improves": CAUSAL,
    "improved_by": CAUSAL,
    "enables": CAUSAL,
    "enabled_by": CAUSAL,
    "based_on": CAUSAL,
    "basis_for": CAUSAL,
    "derived_from": ORIGIN,
    "derives": ORIGIN,
    "precedes": TEMPORAL,
    "follows": TEMPORAL,
    "same_as": IDENTITY,
    "opposes": CAUSAL,
    "contradicts": CAUSAL,
    "has_property": PROPERTY,
    "has": PROPERTY,
    "associated_with": ASSOCIATION,
    "related": ASSOCIATION,
    "supports": ASSOCIATION,
    "supported_by": ASSOCIATION,
    "uses": ASSOCIATION,
    "used_by": ASSOCIATION,
    "co_occurring": ASSOCIATION,
    "evidence_for": ASSOCIATION,
    "evidence_against": CAUSAL,
    "produces": CREATION,
    "produced_by": CREATION,
    "written_in": LOCATION,
    "written_with": LOCATION,
    "implemented_in": LOCATION,
    "implemented_with": LOCATION,
}

# --------------------------------------------------------------------------
# 4. Label normalisation (declared, strict)
# --------------------------------------------------------------------------
_ARTICLES = (
    "il", "lo", "la", "i", "gli", "le", "l", "un", "uno", "una", "un'",
    "the", "a", "an",
    "del", "dello", "della", "dei", "degli", "delle", "di",
)


def normalize_label(text: str) -> str:
    """Casefold, NFKC, collapse whitespace, drop surrounding punctuation.

    Leading articles are NOT removed: ``il Po`` and ``Po`` are different
    surface forms and the benchmark does not silently equate them.  A caller
    that wants the article-insensitive comparison uses
    :func:`normalize_label_loose`.
    """
    s = unicodedata.normalize("NFKC", str(text or ""))
    s = s.replace("\u2019", "'").replace("\u2018", "'")
    s = s.replace("\u201c", '"').replace("\u201d", '"')
    s = re.sub(r"\s+", " ", s).strip()
    s = s.strip(" \t\n.,;:!?\"'()[]{}")
    return s.casefold()


def normalize_label_loose(text: str) -> str:
    """As :func:`normalize_label`, plus leading-article removal."""
    s = normalize_label(text)
    parts = s.split(" ")
    while parts and parts[0] in _ARTICLES:
        parts = parts[1:]
    return " ".join(parts)


def predicate_class(system_predicate: str) -> str:
    """Class of a predicate emitted by the system (``UNKNOWN`` if unmapped)."""
    return SYSTEM_PREDICATE_CLASS.get(
        normalize_label(system_predicate).replace(" ", "_"), "UNKNOWN"
    )


def gt_class(gt_predicate: str) -> str:
    """Declared class of a ground-truth predicate (``UNKNOWN`` if unmapped)."""
    return GT_PREDICATE_CLASS.get(
        normalize_label(gt_predicate).replace(" ", "_"), "UNKNOWN"
    )


def pair_key(subject: str, obj: str) -> Tuple[str, str]:
    return (normalize_label_loose(subject), normalize_label_loose(obj))


def fact_key(subject: str, gt_predicate: str, obj: str) -> Tuple[str, str, str]:
    """(pair, class) key used for L2 matching."""
    s, o = pair_key(subject, obj)
    return (s, o, gt_class(gt_predicate))


def all_gt_predicates() -> FrozenSet[str]:
    return frozenset(GT_PREDICATE_CLASS)


def undeclared_gt_predicates(used: Iterable[str]) -> List[str]:
    """Return the ground-truth predicates used by the corpus without a class."""
    return sorted({p for p in used if p not in GT_PREDICATE_CLASS})


def class_distribution(predicates: Sequence[str]) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for p in predicates:
        c = gt_class(p)
        out[c] = out.get(c, 0) + 1
    return dict(sorted(out.items()))
