"""What AEON knows about a concept, by kind of knowledge. Knowing what a thing is does not mean knowing how to use it."""
from __future__ import annotations

from typing import Any, Dict, List, Mapping, Sequence

CONCEPTUAL, THEORETICAL, STRUCTURAL, PROCEDURAL, OPERATIONAL, APPLICATIVE, EXPERIENTIAL = (
    "concettuale", "teorica", "strutturale", "procedurale", "operativa", "applicativa", "esperienziale")

#: predicate of the graph -> the kind of knowledge it is. A predicate not listed counts as theory.
KIND = {**dict.fromkeys(("is_a", "tipo_di", "same_as", "has_property", "has_execution_model", "disjoint_with"), CONCEPTUAL),
        **dict.fromkeys(("part_of", "contains", "composed_of", "has", "located_in", "implemented_in", "written_in", "based_on"), STRUCTURAL),
        **dict.fromkeys(("used_for", "used_to_program", "supports", "uses", "requires", "enables", "produces", "protects"), APPLICATIVE)}
MISSING = {
    CONCEPTUAL: "nessuna definizione sostenuta da una fonte", THEORETICAL: "nessun principio o fatto generale sostenuto da una fonte",
    STRUCTURAL: "le fonti non dicono da quali parti è fatto", APPLICATIVE: "le fonti non dicono a cosa serve",
    PROCEDURAL: "AEON non conserva istruzioni passo per passo su questo argomento",
    OPERATIONAL: "non dimostrata: AEON non ha mai eseguito né usato questa cosa", EXPERIENTIAL: "AEON non ha esperienza diretta: ha solo letto"}


def dimensions(relations: Sequence[Mapping[str, Any]], definitions: int = 0) -> Dict[str, Any]:
    """``relations``: those of the concept whose own sentence says them. ``definitions``: sentences that define it."""
    found: Dict[str, List[str]] = {k: [] for k in MISSING}
    for r in relations:
        found[KIND.get(str(r["predicate"]).lower(), THEORETICAL)].append(f"{r['subject']} {r.get('phrase') or r['predicate']} {r['object']}")
    out = {}
    for kind, texts in found.items():
        count = len(texts) + (definitions if kind == CONCEPTUAL else 0)
        out[kind] = {"known": count > 0, "count": count, "examples": texts[:3], "missing": "" if count else MISSING[kind]}
    return out
