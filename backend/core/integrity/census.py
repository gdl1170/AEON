"""A read-only look at what AEON already keeps: documents, references left open, relations built on noise.

It adds to the anomalies of ``core.quality`` and to the report of ALIE what they do not look at. Every
entry is a proposal for a person: nothing is corrected, joined or deleted.
"""
from __future__ import annotations

import hashlib
from collections import Counter
from typing import Any, Dict, List

from core.integrity import context as ctx
from core.integrity import noise
from core.integrity.claims import Library, source_id

SEVERITY = {"NOISE_EVIDENCE": "alta", "EXERCISE_EVIDENCE": "alta", "UNRESOLVED_REFERENCE": "media", "CONTEXT_AVAILABLE": "bassa"}


def census(graph: Any, index: Any, limit: int = 500) -> Dict[str, Any]:
    library = Library(getattr(index, "texts", {}) or {})
    documents, kinds = [], Counter()
    for name, text in library.texts.items():
        found = noise.document(text)
        kinds.update(found["by_kind"])
        documents.append({"source_id": source_id(name, text), "name": name, **found})
    out: List[Dict[str, Any]] = []
    checked = read = 0
    for edge in getattr(graph, "edges", None) or ():
        if getattr(edge, "obsolete", False):
            continue
        checked += 1
        evidence = next((str(e) for e in getattr(edge, "evidence", None) or () if str(e).strip()), "")
        a, b = graph.nodes.get(edge.source_id), graph.nodes.get(edge.target_id)
        if not evidence or a is None or b is None:
            continue
        read += 1
        source, relation = str(getattr(edge, "source", "") or ""), f"{a.label} {edge.relation_type} {b.label}"

        def report(category: str, problem: str, proposal: str) -> None:
            out.append({"id": "an_" + hashlib.sha1(f"{category}|{edge.id}".encode()).hexdigest()[:12], "category": category, "severity": SEVERITY[category], "source": source,
                        "evidence": evidence, "relation": relation, "relation_id": str(edge.id), "problem": problem, "proposal": proposal, "review_state": "da revisionare"})

        kind, reason = noise.judge(evidence)
        if kind == noise.EXERCISE or index.is_exercise(evidence):
            report("EXERCISE_EVIDENCE", "la prova è un esercizio: " + reason, "non usarla come premessa finché una persona non la conferma")
            continue
        if kind in (noise.POTENTIAL_NOISE, noise.TABLE_CONTENT, noise.CODE_BLOCK, noise.PAGE_NUMBER):
            report("NOISE_EVIDENCE", reason, "rileggere la frase nel documento e correggere la prova")
            continue
        open_ = ctx.references(evidence, ())
        if open_:
            _, place = library.find(evidence, [source])
            solved = [r for r in ctx.references(evidence, place.before if place else ()) if r.kind == ctx.CONTEXTUAL_EVIDENCE]
            if solved:
                report("CONTEXT_AVAILABLE", f"«{solved[0].expression}» indica {' e '.join(solved[0].stands_for)}", "mostrare il contesto accanto alla frase")
            else:
                report("UNRESOLVED_REFERENCE", f"«{open_[0].expression}» rimanda a qualcosa che la frase non dice", "tenere la relazione come da verificare")
    order = {"alta": 0, "media": 1, "bassa": 2}
    out.sort(key=lambda x: (order[x["severity"]], x["category"], x["relation"]))
    return {"documents": documents, "noise": dict(kinds), "relations_checked": checked, "relations_with_sentence": read, "by_category": dict(Counter(x["category"] for x in out)),
            "total": len(out), "anomalies": out[:limit]}
