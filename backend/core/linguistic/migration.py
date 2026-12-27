"""What ALIE finds in the knowledge AEON already has. It reads; it changes nothing.

Nodes that are one thing under two names, names with several meanings, relations
their sentence does not say, says in full or says better. Every line is a proposal
for a person: no node is joined, no name is lost, no evidence is touched and no old
relation is validated again.
"""
from __future__ import annotations

import time
from collections import Counter
from typing import Any, Dict, List

from core.evidence_census import EXTRACTED, edge_evidence_class
from core.linguistic.control import READY
from core.linguistic.engine import ALIE
from core.linguistic.errors import CONFIRMED, INCOMPLETE, REFUTED
from core.linguistic.lexicon import CONTEXTUAL_SYNONYM, RELATION_TEXTS
from core.quality.taxonomy import CANONICAL, GENERIC_PREDICATES

#: What each group of the report proposes.
GROUPS = {
    "same_thing": "due nodi che il dizionario considera la stessa cosa: si collegano, non si uniscono da soli",
    "several_meanings": "un nome che può indicare cose diverse: va detto quale",
    "says_other": "la frase della fonte dice altro: da rivedere",
    "cut_terms": "la frase dice di più: la versione completa si può proporre come nuova candidata",
    "better_name": "la frase dice una relazione più precisa di quella registrata",
    "not_read": "ALIE non ritrova la relazione nella frase: da rivedere",
}


def report(alie: ALIE, graph: Any, keep: int = 200) -> Dict[str, Any]:
    """Counts of everything and the first ``keep`` items of every group."""
    started = time.time()
    nodes = dict(getattr(graph, "nodes", None) or {})
    found: Dict[str, List[Dict[str, Any]]] = {name: [] for name in GROUPS}
    by_sense: Dict[str, Dict[str, str]] = {}
    for n in nodes.values():
        label = str(n.label)
        meanings = alie.lexicon.find(label)
        if len(meanings) > 1:
            found["several_meanings"].append({"node": label, "meanings": [{"id": m.sense.id, "definition": m.sense.definition} for m in meanings]})
        elif meanings and meanings[0].kind != CONTEXTUAL_SYNONYM:
            by_sense.setdefault(meanings[0].sense.id, {})[label] = RELATION_TEXTS[meanings[0].kind]
    for sense, labels in by_sense.items():
        if len({label.casefold() for label in labels}) > 1:
            found["same_thing"].append({"nodes": sorted(labels), "meaning": sense, "definition": alie.lexicon.senses[sense].definition, "how": labels})
    verdicts: Counter = Counter()
    read = 0
    for e in list(getattr(graph, "edges", None) or ()):
        ends = nodes.get(e.source_id), nodes.get(e.target_id)
        sentence = str((getattr(e, "evidence", None) or [""])[0])
        if getattr(e, "obsolete", False) or None in ends or edge_evidence_class(e)[0] != EXTRACTED or sentence.startswith("[record:") or not sentence.strip():
            continue
        read += 1
        subject, obj = str(ends[0].label), str(ends[1].label)
        a = alie.process(sentence)
        v = alie.errors.check(subject, e.relation_type, obj, a)
        verdicts[v.verdict] += 1
        item = {"id": str(e.id), "relation": f"{subject} {e.relation_type} {obj}", "sentence": sentence, "source": str(getattr(e, "source", "")),
                "why": "; ".join(p["detail"] or p["error"] for p in v.problems)}
        r = v.reading
        if r is not None:
            item["reading"] = f"{r.subject} {r.predicate} {r.object}"
            item["ready"] = alie.decision(a, r)["decision"] == READY
        stored = CANONICAL.get(e.relation_type, ("", False))[0]
        if v.verdict == REFUTED:
            found["says_other"].append(item)
        elif v.verdict == INCOMPLETE:
            found["cut_terms"].append(item)
        elif v.verdict == CONFIRMED and r is not None and stored in GENERIC_PREDICATES and r.predicate not in GENERIC_PREDICATES:
            found["better_name"].append(item)
        elif v.verdict not in (CONFIRMED, INCOMPLETE, REFUTED):
            found["not_read"].append(item)
    return {
        "engine": alie.version, "at": time.time(), "seconds": round(time.time() - started, 1), "nodes": len(nodes), "relations_read": read, "verdicts": dict(verdicts),
        "groups": {name: {"meaning": GROUPS[name], "total": len(items), "items": items[:keep]} for name, items in found.items()},
        "applied": 0,
    }
