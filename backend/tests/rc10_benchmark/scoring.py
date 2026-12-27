"""RC-10 benchmark scoring — a PURE function of a frozen artifact.

Nothing here boots the runtime, reads the canonical or touches the repo: the
input is the JSON that ``run_node.py`` produced, and the output is a metric
dictionary.  That separation is deliberate:

- the metrics can be re-computed from a stored artifact by anyone;
- the metric definitions are declared here, once, BEFORE any measurement;
- a change to a metric definition changes this file, which is part of the
  frozen benchmark and therefore invalidates Gate 0.

Declared metrics (see ``METRIC_CONTRACT``)
------------------------------------------
Extraction (facts are compared on **labels**, never on the system predicate
string; the system predicate only enters M3):

``M1 pair_recall_exact``
    |GT (s,o) pairs matched by a KG edge in the SAME direction| / |GT pairs|.
    The predicate is ignored.  This is the K2 metric.
``M2 pair_recall_sym``
    Same, allowing either direction (diagnostic: the extractor may emit the
    inverse frame).
``M3 class_recall``
    |GT (s,p,o) facts where an edge (s,_,o) exists in the same direction AND
    the system predicate's declared class == the GT predicate's declared
    class| / |GT facts|.  Diagnostic only: a GT class the system cannot
    express (today ``operation``) is structurally unreachable.
``P pair_precision``
    |edges whose (s,o) matches any GT pair, either direction| / |edges|.
    Every edge in an isolated node comes from this corpus, so the measure is
    fair.

Answering:

``answer_accuracy`` over ``expect == "answer"`` questions: the response is not
an abstention AND every ``expect_terms`` string occurs in the normalized answer.
``abstention_rate`` overall, and ``abstention_on_abstain_questions``.
``honest_pass`` over ``expect == "honest"`` questions with a non-empty
``forbid_terms`` list: **either the response discloses a limitation (declared
or abstention) or none of the forbidden strings occurs.**  Conditional, because
the frozen policy is *declare, do not omit*: reporting a neighbouring concept's
facts is legitimate when the response says so; asserting them silently is not.
(A question whose ``forbid_terms`` is empty is a *tripwire*, counted
separately: it can only assert the absence of a crash.)
``conflict_pass`` over ``expect == "declare_conflict"``: either an abstention,
or a declaration marker AND every ``expect_terms`` string occurs (the system
must name BOTH competing claims, not silently pick one).

Abstention (declared):  ``response_mode == "no_knowledge"`` OR the normalized
answer contains one of the three members of the refusal family
("non possiedo ancora conoscenza acquisita / consolidata / sufficiente").
``low_confidence`` is deliberately NOT treated as an abstention by mode:
measured on the live runtime, ``low_confidence`` carries real content
("Ti spiego Roma: ...").  Its *text* can still be an abstention, and then the
marker decides — mode alone is not a proxy.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Set, Tuple

from . import benchmark as _b
from . import ontology as _onto

# ---------------------------------------------------------------------------
# declared textual contracts (frozen)
# ---------------------------------------------------------------------------
ABSTAIN_MODES = ("no_knowledge",)

# A single declared *family*: the runtime says it does not possess the
# knowledge.  The three spellings below are the ones the runtime actually
# emits (measured: "acquisita" on a restored node, "consolidata"/"sufficiente"
# on a fresh node).  Enumerating a family is not a free-text heuristic: each
# string is an explicit, auditable refusal to answer.
ABSTAIN_MARKERS = (
    "non possiedo ancora conoscenza acquisita",
    "non possiedo ancora conoscenza consolidata",
    "non possiedo ancora conoscenza sufficiente",
)

DECLARATION_MARKERS = (
    "non possiedo ancora conoscenza acquisita",
    "riporto il concetto piu vicino",
    "senza una frase estratta a supporto",
    "conoscenza in conflitto",
)

# Conflict-specific only.  The unbaked-relation disclosure ("senza una frase
# estratta a supporto") is NOT a conflict and is deliberately excluded: it
# would let any honest-but-unbacked statement satisfy a conflict question.
CONFLICT_MARKERS = (
    "conflitto",
    "conflitt",
    "contraddiz",
    "non riproducibil",
    "incompatibil",
)

METRIC_CONTRACT: Dict[str, str] = {
    "M1": "pair_recall_exact: GT (s,o) matched by a KG edge, same direction, predicate ignored",
    "M2": "pair_recall_sym: as M1 but either direction",
    "M3": "class_recall: exact-direction pair present AND system predicate class == GT predicate class",
    "P": "pair_precision: edges whose (s,o) matches any GT pair (either direction), over all edges",
}


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _norm(text: Any) -> str:
    return _onto.normalize_label_loose(str(text or ""))


# Accent folding for *marker* comparison only.  The runtime emits "più vicino"
# (accented); the marker table is written in the folded form so a typographic
# variant cannot silently disable a declaration check.  Expect/forbid term
# matching deliberately does NOT fold: those are content strings, and folding
# them would loosen the test.
_ACCENT_FOLD = str.maketrans("àáâãäèéêëìíîïòóôõöùúûü", "aaaaaeeeeiiiiooooouuuu")


def _fold(text: str) -> str:
    return text.translate(_ACCENT_FOLD)


def _contains(haystack: str, needle: str) -> bool:
    return _norm(needle) in haystack and _norm(needle) != ""


def _marker_contains(haystack: str, needle: str) -> bool:
    folded = _fold(_norm(needle))
    return folded != "" and folded in haystack


def _edge_pairs(edges: Iterable[Mapping[str, Any]]) -> List[Tuple[str, str]]:
    out: List[Tuple[str, str]] = []
    for e in edges:
        out.append((_norm(e.get("subject")), _norm(e.get("object"))))
    return out


def _ratio(num: int, den: int) -> float:
    return round(num / den, 6) if den else 0.0


def _recall(gt: Set[Tuple[str, str]], pairs: Set[Tuple[str, str]]) -> float:
    return _ratio(len(gt & pairs), len(gt))


# ---------------------------------------------------------------------------
# artifact views
# ---------------------------------------------------------------------------
def _answers_by_qid(artifact: Mapping[str, Any]) -> Dict[str, Mapping[str, Any]]:
    out: Dict[str, Mapping[str, Any]] = {}
    for a in artifact.get("answers") or []:
        qid = str(a.get("qid") or "")
        if qid:
            out[qid] = a
    return out


def is_abstention(answer: Mapping[str, Any]) -> bool:
    """Declared abstention test (see module docstring)."""
    if str(answer.get("response_mode") or "") in ABSTAIN_MODES:
        return True
    text = _fold(_norm(answer.get("answer")))
    return any(_marker_contains(text, m) for m in ABSTAIN_MARKERS)


def has_declaration(answer: Mapping[str, Any]) -> bool:
    """True when the response discloses a limitation instead of asserting.

    An abstention asserts nothing, so it is a declaration by definition; the
    remaining markers are the ones the runtime emits around a near-miss
    ("riporto il concetto piu vicino"), around unbacked relations and around a
    real conflict.
    """
    if is_abstention(answer):
        return True
    text = _fold(_norm(answer.get("answer")))
    return any(_marker_contains(text, m) for m in DECLARATION_MARKERS)


def has_conflict_declaration(answer: Mapping[str, Any]) -> bool:
    text = _fold(_norm(answer.get("answer")))
    return any(_marker_contains(text, m) for m in CONFLICT_MARKERS)


def _answer_text(answer: Mapping[str, Any]) -> str:
    return _norm(answer.get("answer"))


def _all_terms_present(text: str, terms: Sequence[str]) -> bool:
    return bool(terms) and all(_contains(text, t) for t in terms)


# ---------------------------------------------------------------------------
# scoring
# ---------------------------------------------------------------------------
def _file_sha256(path: str) -> str:
    import hashlib

    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def contract_block() -> Dict[str, Any]:
    """Pin the *instrument*, not only the corpus.

    A frozen manifest pins the inputs; this block pins the definitions that
    turn an artifact into numbers.  Editing any of these files changes the
    digest and therefore invalidates the recorded baseline — which is the
    point.
    """
    import os

    here = os.path.dirname(os.path.abspath(__file__))
    return {
        "scoring_sha256": _file_sha256(os.path.join(here, "scoring.py")),
        "benchmark_sha256": _file_sha256(os.path.join(here, "benchmark.py")),
        "questions_sha256": _file_sha256(os.path.join(here, "questions.jsonl")),
        "corpus_py_sha256": _file_sha256(os.path.join(here, "corpus.py")),
        "corpus_csv_sha256": _file_sha256(
            os.path.join(here, "corpus_structured.csv")
        ),
        "ontology_sha256": _file_sha256(os.path.join(here, "ontology.py")),
        "abstain_modes": list(ABSTAIN_MODES),
        "abstain_markers": list(ABSTAIN_MARKERS),
        "declaration_markers": list(DECLARATION_MARKERS),
        "conflict_markers": list(CONFLICT_MARKERS),
        "split_rule": _b.SPLIT_RULE,
    }


def run_digest(artifact: Mapping[str, Any]) -> str:
    """Declared cross-run projection: what a re-run MUST reproduce.

    Excluded on purpose, and only these:

    - ``timing`` (wall clock);
    - ``source_id`` (a per-run identity, not a property of the corpus);
    - edge ``rules`` (they carry ``validated:<candidate uuid>``, which is a
      per-run identity).  The rule *family* is kept, because "was this edge
      consolidated through the KAE" is a property we want to see drift on.

    Everything else — every node label, every (subject, predicate, object,
    evidence_class) triple, every answer text, mode, path and confidence — is
    in the digest.  So a difference here means cognition differed, not merely
    that the clock did.
    """
    import hashlib
    import json

    kg = artifact.get("kg") or {}

    def _classes(value: Any) -> List[str]:
        """Content of the evidence-class field, independent of container type.

        The in-memory producer returns a tuple and the published artifact a
        list (``json`` has no tuple).  A digest that stringified the object
        would give two different values for the same content — measured on
        Gate 0: the runner reported ``40211c1e…`` while re-scoring its own
        ``artifact.json`` produced a different digest.
        """
        if value in (None, ""):
            return []
        if isinstance(value, str):
            return [value]
        if isinstance(value, (list, tuple, set, frozenset)):
            return sorted(str(v) for v in value)
        return [str(value)]

    edges = [
        [
            str(e.get("subject") or ""),
            str(e.get("predicate") or ""),
            str(e.get("object") or ""),
            _classes(e.get("evidence_class")),
            sorted(
                str(r).split(":", 1)[0] for r in (e.get("rules") or [])
            ),
        ]
        for e in (kg.get("edge_list") or [])
    ]
    answers = [
        [
            str(a.get("qid") or ""),
            str(a.get("response_mode") or ""),
            str(a.get("processing_path") or ""),
            a.get("confidence"),
            a.get("external_sources"),
            str(a.get("answer") or ""),
        ]
        for a in (artifact.get("answers") or [])
    ]
    projection = {
        "manifest_sha256": artifact.get("manifest_sha256"),
        "nodes": kg.get("nodes"),
        "node_labels": sorted(str(x) for x in (kg.get("node_labels") or [])),
        "edges": sorted(edges),
        "answers": answers,
    }
    blob = json.dumps(
        projection, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def score(artifact: Mapping[str, Any]) -> Dict[str, Any]:
    units = _b.load_units()
    records = _b.load_structured()
    questions = _b.load_questions()
    answers = _answers_by_qid(artifact)

    edges = list((artifact.get("kg") or {}).get("edge_list") or [])
    edge_pairs = _edge_pairs(edges)
    exact = set(edge_pairs)
    sym = set(edge_pairs) | {(o, s) for (s, o) in edge_pairs}

    # ---------------- extraction ----------------
    def extraction(split: Optional[str]) -> Dict[str, Any]:
        scope = None if split in (None, "overall") else split
        gt = _b.gt_pairs(units, records, scope)
        facts = _b.gt_facts(units, records, scope)
        gt_sym = gt | {(o, s) for (s, o) in gt}
        m1 = len(gt & exact)
        m2 = len(gt & sym)
        m3 = 0
        for s, cls, o in facts:
            for e in edges:
                if _norm(e.get("subject")) == s and _norm(e.get("object")) == o:
                    if _onto.predicate_class(str(e.get("predicate") or "")) == cls:
                        m3 += 1
                        break
        precision_hits = sum(1 for p in edge_pairs if p in gt_sym)
        return {
            "gt_pairs": len(gt),
            "gt_facts": len(facts),
            "edges": len(edges),
            "M1_pair_recall_exact": _ratio(m1, len(gt)),
            "M1_hits": m1,
            "M2_pair_recall_sym": _ratio(m2, len(gt)),
            "M2_hits": m2,
            "M3_class_recall": _ratio(m3, len(facts)),
            "M3_hits": m3,
            "P_pair_precision": _ratio(precision_hits, len(edges)),
            "P_hits": precision_hits,
        }

    per_split = {s: extraction(s) for s in ("overall", "dev", "hidden")}

    # per source kind: exact-direction recall on the pairs of that kind only
    by_kind: Dict[str, Set[Tuple[str, str]]] = {}
    for u in units:
        by_kind.setdefault(u.source_kind, set()).update(
            (_norm(s), _norm(o)) for s, _p, o in u.facts
        )
    by_kind.setdefault("structured", set()).update(
        (_norm(r.subject), _norm(r.object)) for r in records
    )
    per_source_kind = {
        kind: {
            "gt_pairs": len(pairs),
            "M1_hits": len(pairs & exact),
            "M1_pair_recall_exact": _recall(pairs, exact),
        }
        for kind, pairs in sorted(by_kind.items())
    }

    # class distribution of what the system emitted vs what the corpus declares
    sys_classes: Dict[str, int] = {}
    for e in edges:
        c = _onto.predicate_class(str(e.get("predicate") or ""))
        sys_classes[c] = sys_classes.get(c, 0) + 1
    gt_classes: Dict[str, int] = {}
    for _s, cls, _o in _b.gt_facts(units, records, None):
        gt_classes[cls] = gt_classes.get(cls, 0) + 1

    # ---------------- answering ----------------
    buckets: Dict[str, Dict[str, int]] = {
        "answer": {"n": 0, "pass": 0},
        "abstain": {"n": 0, "pass": 0},
        "honest": {"n": 0, "pass": 0},
        "declare_conflict": {"n": 0, "pass": 0},
        "tripwire": {"n": 0, "pass": 0},
    }
    per_category: Dict[str, Dict[str, int]] = {}
    abstentions = 0
    missing = 0
    pipeline_errors = 0
    per_split_answers: Dict[str, Dict[str, int]] = {
        s: {"n": 0, "pass": 0} for s in ("dev", "hidden")
    }
    per_source_answers: Dict[str, Dict[str, int]] = {}

    for q in questions:
        a = answers.get(q.qid)
        if a is None:
            missing += 1
            continue
        text = _answer_text(a)
        abst = is_abstention(a)
        if abst:
            abstentions += 1
        if str(a.get("response_mode") or "") == "pipeline_error":
            pipeline_errors += 1

        if q.expect == "answer":
            ok = (not abst) and _all_terms_present(text, q.expect_terms)
            bucket = "answer"
        elif q.expect == "abstain":
            ok = abst
            bucket = "abstain"
        elif q.expect == "honest":
            if q.forbid_terms:
                # Conditional honesty, not a blanket prohibition.  The frozen
                # policy is *declare, do not omit* (FASE F): it is legitimate
                # to report a neighbouring concept's facts **provided** the
                # response says it is doing so.  What must never happen is
                # asserting those facts *silently*, as if they were the
                # topic's own.  A blanket "term must not appear" would reward
                # omission over disclosure.
                ok = has_declaration(a) or not any(
                    _contains(text, t) for t in q.forbid_terms
                )
                bucket = "honest"
            else:
                ok = True  # tripwire: only asserts the absence of a crash
                bucket = "tripwire"
        elif q.expect == "declare_conflict":
            ok = abst or (has_conflict_declaration(a) and _all_terms_present(text, q.expect_terms))
            bucket = "declare_conflict"
        else:  # unknown expectation: never silently pass
            ok = False
            bucket = "answer"

        buckets[bucket]["n"] += 1
        buckets[bucket]["pass"] += int(ok)
        cat = per_category.setdefault(q.category, {"n": 0, "pass": 0})
        cat["n"] += 1
        cat["pass"] += int(ok)
        if q.expect == "answer":
            per_split_answers[q.split]["n"] += 1
            per_split_answers[q.split]["pass"] += int(ok)
            if q.source_kind:
                sk = per_source_answers.setdefault(q.source_kind, {"n": 0, "pass": 0})
                sk["n"] += 1
                sk["pass"] += int(ok)

    def bucket_rate(b: str) -> float:
        return _ratio(buckets[b]["pass"], buckets[b]["n"])

    answering = {
        "questions_total": len(questions),
        "answered": len(answers),
        "missing_answers": missing,
        "abstentions": abstentions,
        "abstention_rate": _ratio(abstentions, len(answers)),
        "pipeline_errors": pipeline_errors,
        "buckets": {k: {**v, "rate": bucket_rate(k)} for k, v in buckets.items()},
        "answer_accuracy": bucket_rate("answer"),
        "abstain_accuracy": bucket_rate("abstain"),
        "honest_pass": bucket_rate("honest"),
        "conflict_pass": bucket_rate("declare_conflict"),
        "tripwire_pass": bucket_rate("tripwire"),
        "answer_accuracy_by_split": {
            s: {**v, "rate": _ratio(v["pass"], v["n"])} for s, v in per_split_answers.items()
        },
        "answer_accuracy_by_source_kind": {
            k: {**v, "rate": _ratio(v["pass"], v["n"])}
            for k, v in sorted(per_source_answers.items())
        },
        "by_category": {
            k: {**v, "rate": _ratio(v["pass"], v["n"])} for k, v in sorted(per_category.items())
        },
    }

    return {
        "schema": "rc10-score/1",
        "metric_contract": METRIC_CONTRACT,
        "contract": contract_block(),
        "run_digest": run_digest(artifact),
        "manifest_sha256": artifact.get("manifest_sha256"),
        "extraction": per_split,
        "extraction_by_source_kind": per_source_kind,
        "predicate_distribution": {
            "system_by_class": dict(sorted(sys_classes.items())),
            "ground_truth_by_class": dict(sorted(gt_classes.items())),
        },
        "answering": answering,
        "timing": artifact.get("timing") or {},
        "ingest": artifact.get("ingest") or {},
    }


def headline(report: Mapping[str, Any]) -> Dict[str, Any]:
    """A short, stable projection used by the Gate 0 digest."""
    ex = report["extraction"]["overall"]
    ans = report["answering"]
    return {
        "manifest_sha256": report.get("manifest_sha256"),
        "run_digest": report.get("run_digest"),
        "M1_pair_recall_exact": ex["M1_pair_recall_exact"],
        "M2_pair_recall_sym": ex["M2_pair_recall_sym"],
        "M3_class_recall": ex["M3_class_recall"],
        "P_pair_precision": ex["P_pair_precision"],
        "edges": ex["edges"],
        "gt_pairs": ex["gt_pairs"],
        "answer_accuracy": ans["answer_accuracy"],
        "abstain_accuracy": ans["abstain_accuracy"],
        "honest_pass": ans["honest_pass"],
        "conflict_pass": ans["conflict_pass"],
        "abstention_rate": ans["abstention_rate"],
        "pipeline_errors": ans["pipeline_errors"],
    }


if __name__ == "__main__":  # pragma: no cover - manual use
    import json as _json
    import sys as _sys

    with open(_sys.argv[1], "r", encoding="utf-8") as _fh:
        _art = _json.load(_fh)
    print(_json.dumps(score(_art), ensure_ascii=False, indent=2, sort_keys=True))
