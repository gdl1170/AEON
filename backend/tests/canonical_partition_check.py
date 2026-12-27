#!/usr/bin/env python3
"""Standalone READ-ONLY partition check on the real canonical (G2).

NOT collected by pytest (filename does not match ``test_*.py``): the ordinary
suite must never depend on ``backend/state.json``, which is unknown to Git and
re-drifts under a live server. Run it explicitly, at stack standstill, and it
never writes anything:

    backend/.venv/bin/python tests/canonical_partition_check.py [state.json]

It recomputes the ``signal`` / ``acquired`` / ``consolidated`` partition of the
serialized Knowledge Graph using the SAME contract as
``knowledge_query_service._node_has_provenance`` (adapted to the on-disk dict
shape) and asserts:

    S ∩ A = S ∩ C = A ∩ C = ∅        (disjoint)
    S ∪ A ∪ C = K                    (complete)
    |S| + |A| + |C| = |K|
    level = |C| / (|A| + |C|) in [0, 1], 0.0 on a NULL denominator

Exit code 0 = OK, 1 = the canonical violates the partition contract.
"""

import json
import os
import sys

_REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DEFAULT_STATE = os.path.join(_REPO, "backend", "state.json")


def _dict_has_provenance(d):
    """Mirror of _node_has_provenance on the serialized node dict shape."""
    if d.get("sources"):
        return True
    try:
        if int(d.get("access_count", 0) or 0) > 0:
            return True
    except (TypeError, ValueError):
        pass
    if d.get("evidence_ids"):
        return True
    for fact in d.get("facts") or []:
        if isinstance(fact, dict) and fact.get("sources"):
            return True
    return False


def classify(nodes):
    S, A, C = set(), set(), set()
    for n in nodes:
        nid = n.get("id")
        if n.get("verified"):
            C.add(nid)
        elif _dict_has_provenance(n):
            A.add(nid)
        else:
            S.add(nid)
    return S, A, C


def main(argv):
    path = argv[1] if len(argv) > 1 else DEFAULT_STATE
    if not os.path.exists(path):
        print(f"canonical not found: {path}", file=sys.stderr)
        return 1
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    kg = data.get("knowledge_graph") or {}
    nodes = kg.get("nodes") or []
    if not isinstance(nodes, list):
        print("knowledge_graph.nodes is not a list", file=sys.stderr)
        return 1

    S, A, C = classify(nodes)
    all_ids = [n.get("id") for n in nodes]
    K = set(all_ids)

    ok = True
    if S & A or S & C or A & C:
        print("FAIL: buckets are not disjoint", file=sys.stderr)
        ok = False
    if (S | A | C) != K:
        print("FAIL: buckets do not cover the node set", file=sys.stderr)
        ok = False
    if len(S) + len(A) + len(C) != len(nodes):
        print("FAIL: bucket sizes do not sum to node count", file=sys.stderr)
        ok = False
    if len(set(all_ids)) != len(all_ids):
        print("FAIL: duplicate node ids in the canonical", file=sys.stderr)
        ok = False

    denom = len(A) + len(C)
    level = round(len(C) / denom, 6) if denom else 0.0
    if not (0.0 <= level <= 1.0):
        print("FAIL: consolidation_level out of [0,1]", file=sys.stderr)
        ok = False

    print(json.dumps({
        "state": path,
        "nodes_total": len(nodes),
        "signal": len(S),
        "acquired": len(A),
        "consolidated": len(C),
        "sum": len(S) + len(A) + len(C),
        "disjoint": not (S & A or S & C or A & C),
        "complete": (S | A | C) == K,
        "consolidation_level": level,
        "ok": ok,
    }, indent=2, sort_keys=True))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
