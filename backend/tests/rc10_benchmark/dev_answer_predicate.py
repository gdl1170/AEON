"""DEV-only diagnostic: does an answer state the relation it relies on?

Kept outside ``scoring.py`` on purpose: the frozen scorer only checks that the
expected term occurs. This reads an existing ``artifact.json`` and reports how
many answers verbalise a graph edge to the expected term with that edge's own
predicate phrase, and how many still use the generic phrase. It never touches
the runtime and never reads a hidden answer (a DEV run has none).

Usage: python tests/rc10_benchmark/dev_answer_predicate.py <artifact.json>
"""
from __future__ import annotations

import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(os.path.dirname(_HERE))]

from core.relation_verbalizer import GENERIC_PHRASE, verbalises_relation  # noqa: E402


def measure(artifact: dict, questions: dict) -> dict:
    edges = artifact["kg"]["edge_list"]
    rows = []
    for ans in artifact["answers"]:
        if ans.get("expect") != "answer":
            continue
        text = ans.get("answer") or ""
        terms = questions[ans["qid"]].get("expect_terms") or []
        stated = False
        for edge in edges:
            for direction, target in (("out", edge["object"]), ("in", edge["subject"])):
                if any(t.lower() in target.lower() for t in terms) and verbalises_relation(
                        text, edge["predicate"], direction, target):
                    stated = True
        rows.append({"qid": ans["qid"], "states_predicate": stated,
                     "generic": GENERIC_PHRASE in text})
    return {
        "answers": len(rows),
        "states_predicate": sum(r["states_predicate"] for r in rows),
        "generic_phrase": sum(r["generic"] for r in rows),
        "missing": [r["qid"] for r in rows if not r["states_predicate"]],
    }


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as fh:
        art = json.load(fh)
    with open(os.path.join(_HERE, "questions.jsonl"), encoding="utf-8") as fh:
        qs = {q["id"]: q for q in map(json.loads, fh)}
    print(json.dumps(measure(art, qs), indent=2))
