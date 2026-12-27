"""FASE B — DEV-only diagnosis: why does knowledge already in the KG not answer?

This instrument never reads the hidden split.  It takes an existing benchmark
artifact (produced by :mod:`tests.rc10_benchmark.run_node`) plus the edge list
it already carries, and for every **dev** question whose expectation is
``answer`` it reports:

  * correctness, computed with the same functions the scorer uses
    (``scoring.is_abstention`` / ``scoring._all_terms_present``);
  * the ground-truth fact the question is about, mapped provisionally:
    one endpoint loose-matches an ``expect_terms`` entry, the *other* endpoint
    is mentioned in the question, and the answer endpoint is not mentioned in
    the question itself;
  * whether that pair is already an edge of the graph (either direction);
  * the observed ``response_mode`` / ``processing_path``;
  * the domain the intent classifier extracts offline (pure function, no
    runtime mutation);
  * a cause class with the responsible file and whether that file is protected.

Cause classes (fixed vocabulary):

  ``extraction_gap``          the expected pair is not in the graph at all
  ``routing_no_domain``       pair in graph, classifier returns no domain, so
                              the router never enters the KG branch
  ``retrieval_miss``          domain resolved, KG branch entered, term absent
  ``wrong_abstention``        pair in graph but the answer is an abstention
  ``composition``             KG branch entered and non-abstaining, term absent
  ``conflict``                the answer declares a conflict

Usage::

    python -m tests.rc10_benchmark.dev_answer_analysis \
        --artifact <run>/artifact.json [--json <out>.json]

``--json`` writes the same table as data.  Nothing here touches the runtime.
"""
from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from . import benchmark as _b
from . import ontology as _onto
from . import scoring as _s

#: Responsible file per cause class.  ``True`` marks a path protected by
#: ``PROTECTED_FILES_BASELINE`` (a fix there needs an explicit GO).
RESPONSIBLE: Dict[str, Tuple[str, bool]] = {
    "extraction_gap": ("core/knowledge_extraction.py", False),
    "routing_no_domain": (
        "core/knowledge_intent_classifier.py + core/cognitive_router.py",
        False,
    ),
    "retrieval_miss": ("core/relevance/*.py", False),
    "domain_unresolved": ("core/cognitive_router.py", False),
    "wrong_abstention": ("core/knowledge_explanation.py", False),
    "composition": ("core/cognitive_router.py", False),
    "conflict": ("core/knowledge_explanation.py", False),
}

_ABSTAIN_TEXTS = (
    "non possiedo ancora conoscenza",
    "segnale semantico",
    "nessun documento supera",
)

#: Interrogative shape that the classifier already covers (for context only).
_WH = ("chi ", "cosa ", "che cos", "qual ", "quale", "quali", "dove ", "quando ",
       "come ", "perche ", "perché ", "quanto ")


def _fold(text: Any) -> str:
    return _s._fold(_s._norm(text))


def _loose(text: Any) -> str:
    """Loose normalisation that also splits elided articles (``dell'Italia``)."""
    raw = str(text or "")
    for ch in ("'", "\u2019", "-"):
        raw = raw.replace(ch, " ")
    return _onto.normalize_label_loose(raw)


def _mentions(haystack_norm: str, needle: str) -> bool:
    """Token-bounded containment on the loose-normalised text."""
    needle_norm = _loose(needle)
    if not needle_norm:
        return False
    hay = " " + _loose(haystack_norm) + " "
    return (" " + needle_norm + " ") in hay


def _edge_pairs(artifact: Mapping[str, Any]) -> List[Tuple[str, str, str]]:
    out: List[Tuple[str, str, str]] = []
    for edge in (artifact.get("kg") or {}).get("edge_list") or []:
        subject = _onto.normalize_label_loose(str(edge.get("subject") or ""))
        obj = _onto.normalize_label_loose(str(edge.get("object") or ""))
        pred = str(edge.get("predicate") or "")
        if subject and obj:
            out.append((subject, pred, obj))
    return out


def _expected_facts(
    question: "_b.Question", facts: Sequence[Tuple[str, str, str]]
) -> List[Dict[str, str]]:
    """GT facts this question is about, by the provisional mapping rule.

    Strict pass: one endpoint contains an ``expect_terms`` entry, the *other*
    endpoint is mentioned in the question, and the answer endpoint is not
    (otherwise the answer would be given away by the question).

    Relaxed pass (only when strict finds nothing): same, but the answer
    endpoint may appear in the question — that is the shape of a yes/no
    verification ("Il Sole è una stella?") or of a relational question where
    the expected term is named in the prompt.  ``mapping`` records which pass
    produced the fact so a reader can discount the relaxed ones.
    """
    q_norm = _onto.normalize_label_loose(question.question)
    strict: List[Dict[str, str]] = []
    relaxed: List[Dict[str, str]] = []
    seen = set()
    for subject, klass, obj in facts:
        s = _onto.normalize_label_loose(subject)
        o = _onto.normalize_label_loose(obj)
        for term in question.expect_terms:
            t = _onto.normalize_label_loose(term)
            if not t:
                continue
            # answer = object, anchor = subject
            if (t in o or o in t) and _mentions(q_norm, s):
                key = (s, klass, o)
                if key not in seen:
                    seen.add(key)
                    row = {"subject": s, "class": klass, "object": o,
                           "anchor": s, "answer": o}
                    if not _mentions(q_norm, o):
                        strict.append(dict(row, mapping="strict"))
                    else:
                        relaxed.append(dict(row, mapping="relaxed"))
                break
            # answer = subject, anchor = object (passive GT rows)
            if (t in s or s in t) and _mentions(q_norm, o):
                key = (s, klass, o)
                if key not in seen:
                    seen.add(key)
                    row = {"subject": s, "class": klass, "object": o,
                           "anchor": o, "answer": s}
                    if not _mentions(q_norm, s):
                        strict.append(dict(row, mapping="strict"))
                    else:
                        relaxed.append(dict(row, mapping="relaxed"))
                break
    return strict or relaxed


def _classifier_domain(question: str) -> Tuple[str, str, float]:
    """Offline call of the production classifier (pure, no mutation)."""
    try:
        from core.knowledge_intent_classifier import KnowledgeIntentClassifier

        intent = KnowledgeIntentClassifier().classify(question)
        return (
            str(getattr(intent, "domain", "") or ""),
            str(getattr(intent, "category", "") or ""),
            float(getattr(intent, "confidence", 0.0) or 0.0),
        )
    except Exception as exc:  # pragma: no cover - diagnosis must not crash
        return ("", f"classifier_error:{type(exc).__name__}", 0.0)


def _cause(
    *,
    answer: Mapping[str, Any],
    pair_in_kg: bool,
    domain: str,
    node_found: bool,
) -> str:
    """First failing link of the chain, in causal order.

    The abstention text is *not* its own cause when the router never entered
    the knowledge branch: it is a downstream consequence of the routing miss.
    """
    mode = str(answer.get("response_mode") or "")
    if not pair_in_kg:
        return "extraction_gap"
    if mode == "conflict" or _s.has_conflict_declaration(answer):
        return "conflict"
    if not domain:
        return "routing_no_domain"
    if not node_found:
        return "domain_unresolved"
    if mode == "domain_knowledge":
        return "composition"
    return "retrieval_miss"


def _graph_nodes(artifact: Mapping[str, Any]) -> Dict[str, int]:
    """Loose label -> number of incident edges (both directions).

    The artifact publishes ``node_labels`` (labels only, no aliases).  An alias
    resolution is therefore reported as ``domain_unresolved`` even when the
    runtime would resolve it: the artifact is the only evidence here, and it is
    conservative by construction.
    """
    kg = artifact.get("kg") or {}
    degree: Dict[str, int] = {}
    for label in kg.get("node_labels") or []:
        key = _loose(label)
        if key:
            degree.setdefault(key, 0)
    for edge in kg.get("edge_list") or []:
        for endpoint in ("subject", "object"):
            key = _loose(edge.get(endpoint))
            if key in degree:
                degree[key] += 1
    return degree


def analyse(artifact: Mapping[str, Any]) -> Dict[str, Any]:
    units = _b.load_units()
    records = _b.load_structured()
    questions = [q for q in _b.load_questions() if q.split == "dev"]
    facts = _b.gt_facts(units, records, "dev")
    pairs = _edge_pairs(artifact)
    pair_set = {(s, o) for (s, _p, o) in pairs}
    answers = {str(a.get("qid")): a for a in (artifact.get("answers") or [])}
    nodes = _graph_nodes(artifact)

    rows: List[Dict[str, Any]] = []
    for q in questions:
        if q.expect != "answer":
            continue
        answer = answers.get(q.qid) or {}
        text = _s._answer_text(answer)
        abst = _s.is_abstention(answer)
        ok = (not abst) and _s._all_terms_present(text, q.expect_terms)
        expected = _expected_facts(q, facts)
        hit = None
        for fact in expected:
            if (fact["anchor"], fact["answer"]) in pair_set or (
                fact["answer"], fact["anchor"]
            ) in pair_set:
                hit = fact
                break
        domain, category, conf = _classifier_domain(q.question)
        node_found = bool(domain) and _loose(domain) in nodes
        cause = None if ok else _cause(
            answer=answer, pair_in_kg=hit is not None, domain=domain,
            node_found=node_found,
        )
        owner, protected = RESPONSIBLE.get(cause or "", ("", False))
        rows.append(
            {
                "qid": q.qid,
                "question": q.question,
                "category": q.category,
                "source_kind": q.source_kind,
                "expect_terms": list(q.expect_terms),
                "correct": bool(ok),
                "expected_facts": expected,
                "pair_in_kg": hit is not None,
                "matched_fact": hit,
                "response_mode": answer.get("response_mode"),
                "processing_path": (answer.get("transparency") or {}).get(
                    "processing_path"
                ),
                "confidence": answer.get("confidence"),
                "knowledge_status": answer.get("knowledge_status"),
                "classifier_domain": domain,
                "domain_node_found": node_found,
                "classifier_category": category,
                "classifier_confidence": conf,
                "cause": cause,
                "responsible": owner,
                "protected": protected,
                "answer_excerpt": (answer.get("answer") or "")[:220],
            }
        )

    wrong = [r for r in rows if not r["correct"]]
    counts: Dict[str, int] = {}
    for row in wrong:
        counts[str(row["cause"])] = counts.get(str(row["cause"]), 0) + 1
    return {
        "split": "dev",
        "questions": len(rows),
        "correct": len(rows) - len(wrong),
        "wrong": len(wrong),
        "accuracy": round((len(rows) - len(wrong)) / len(rows), 6) if rows else 0.0,
        "in_kg_wrong": sum(1 for r in wrong if r["pair_in_kg"]),
        "not_in_kg_wrong": sum(1 for r in wrong if not r["pair_in_kg"]),
        "cause_counts": counts,
        "rows": rows,
    }


def render(report: Mapping[str, Any]) -> str:
    lines = [
        "=" * 100,
        "FASE B — DEV answer diagnosis (hidden never read)",
        "=" * 100,
        "answer questions: {q}  correct: {c}  wrong: {w}  accuracy: {a}".format(
            q=report["questions"], c=report["correct"], w=report["wrong"],
            a=report["accuracy"],
        ),
        "wrong whose expected pair IS in the graph: {i}   NOT in graph: {n}".format(
            i=report["in_kg_wrong"], n=report["not_in_kg_wrong"]
        ),
        "-" * 100,
    ]
    for row in report["rows"]:
        if row["correct"]:
            continue
        fact = row["matched_fact"] or (row["expected_facts"] or [{}])[0]
        lines.append(
            "{qid} | {q} | kind: {k} | terms: {t}".format(
                qid=row["qid"], q=row["question"], k=row["source_kind"],
                t=row["expect_terms"],
            )
        )
        lines.append(
            "  observed: mode={m} path={p} conf={c} status={s}".format(
                m=row["response_mode"], p=row["processing_path"],
                c=row["confidence"], s=row["knowledge_status"],
            )
        )
        lines.append(
            "  classifier: domain={d!r} node_found={nf} category={cat!r} conf={cc}".format(
                d=row["classifier_domain"], nf=row["domain_node_found"],
                cat=row["classifier_category"], cc=row["classifier_confidence"],
            )
        )
        lines.append(
            "  expected fact: {s} --[{k}]--> {o} | pair in KG: {inkg} | mapping: {m}".format(
                s=fact.get("subject"), k=fact.get("class"),
                o=fact.get("object"), inkg=row["pair_in_kg"],
                m=fact.get("mapping"),
            )
        )
        lines.append(
            "  cause: {c} | responsible: {r} | protected: {pr}".format(
                c=row["cause"], r=row["responsible"], pr=row["protected"],
            )
        )
        lines.append("  answer: {a}".format(a=row["answer_excerpt"]))
        lines.append("-" * 100)
    lines.append("CAUSE COUNTS: " + json.dumps(report["cause_counts"], sort_keys=True))
    lines.append("=" * 100)
    return "\n".join(lines)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifact", required=True, help="run artifact.json")
    parser.add_argument("--json", default="", help="write the table as JSON here")
    args = parser.parse_args(argv)

    with open(args.artifact, "r", encoding="utf-8") as fh:
        artifact = json.load(fh)
    report = analyse(artifact)
    print(render(report))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(report, fh, ensure_ascii=False, indent=2, sort_keys=True)
            fh.write("\n")
        print("wrote", args.json)
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
