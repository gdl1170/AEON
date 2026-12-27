"""Loads + FREEZES the RC-10 benchmark and computes its manifest digest.

The digest is the contract: if any byte of the corpus, the ontology, the
questions or the split rule changes, the manifest digest changes and Gate 0
must be re-measured.  Nothing here may be tuned to the extractor.

Split rule (declared, untuned)
------------------------------
``dev`` vs ``hidden`` is assigned by a modulo of the unit number, written here
once and never adjusted:

    hidden  <=>  int("".join(digits of the id)) % 3 == 0

For the structured CSV the row index (0-based) plays the same role.  This gives
~1/3 hidden, i.e. >= the 30% the epic requires, and it cannot be tuned because
the assignment is a function of the identifier, not of any result.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from . import corpus as _corpus
from . import ontology as _onto

HERE = os.path.dirname(os.path.abspath(__file__))
STRUCTURED_CSV = os.path.join(HERE, "corpus_structured.csv")
QUESTIONS_JSONL = os.path.join(HERE, "questions.jsonl")

SPLIT_RULE = 'hidden <=> int(digits(id)) % 3 == 0 (units); row_index % 3 == 0 (csv)'

_DIGITS = re.compile(r"\d+")


def split_of(unit_id: str) -> str:
    digits = "".join(_DIGITS.findall(unit_id)) or "0"
    return "hidden" if int(digits) % 3 == 0 else "dev"


def split_of_row(row_index: int) -> str:
    return "hidden" if row_index % 3 == 0 else "dev"


# ---------------------------------------------------------------------------
# data containers
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Unit:
    unit_id: str
    text: str
    facts: Tuple[Tuple[str, str, str], ...]
    source_kind: str
    split: str

    @property
    def text_sha256(self) -> str:
        return hashlib.sha256(self.text.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Record:
    record_id: str
    subject: str
    predicate: str
    object: str
    split: str


@dataclass(frozen=True)
class Question:
    qid: str
    question: str
    category: str
    expect: str                      # answer | abstain | honest | declare_conflict
    expect_terms: Tuple[str, ...]    # normalized strings that must appear
    forbid_terms: Tuple[str, ...]    # normalized strings that must not appear
    split: str
    source_kind: str = ""            # which source holds the expected fact
    note: str = ""


def _normalize(text: str) -> str:
    return _onto.normalize_label_loose(text)


# ---------------------------------------------------------------------------
# loaders
# ---------------------------------------------------------------------------
def load_units() -> List[Unit]:
    out: List[Unit] = []
    for uid, text, facts, kind in _corpus.all_units():
        out.append(
            Unit(
                unit_id=uid,
                text=text,
                facts=tuple((s, p, o) for (s, p, o) in facts),
                source_kind=kind,
                split=split_of(uid),
            )
        )
    return out


def load_structured() -> List[Record]:
    out: List[Record] = []
    with open(STRUCTURED_CSV, "r", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        for i, row in enumerate(reader):
            out.append(
                Record(
                    record_id="s%03d" % i,
                    subject=(row.get("subject") or "").strip(),
                    predicate=(row.get("predicate") or "").strip(),
                    object=(row.get("object") or "").strip(),
                    split=split_of_row(i),
                )
            )
    return out


def load_questions() -> List[Question]:
    out: List[Question] = []
    with open(QUESTIONS_JSONL, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            d = json.loads(line)
            out.append(
                Question(
                    qid=d["id"],
                    question=d["question"],
                    category=d["category"],
                    expect=d["expect"],
                    expect_terms=tuple(d.get("expect_terms") or ()),
                    forbid_terms=tuple(d.get("forbid_terms") or ()),
                    split=d.get("split") or split_of(d["id"]),
                    source_kind=d.get("source_kind", ""),
                    note=d.get("note", ""),
                )
            )
    return out


# ---------------------------------------------------------------------------
# ground truth views
# ---------------------------------------------------------------------------
def gt_pairs(units: Sequence[Unit], records: Sequence[Record],
             split: Optional[str] = None) -> Set[Tuple[str, str]]:
    out: Set[Tuple[str, str]] = set()
    for u in units:
        if split and u.split != split:
            continue
        for s, _p, o in u.facts:
            out.add((_normalize(s), _normalize(o)))
    for r in records:
        if split and r.split != split:
            continue
        out.add((_normalize(r.subject), _normalize(r.object)))
    return out


def gt_facts(units: Sequence[Unit], records: Sequence[Record],
             split: Optional[str] = None) -> Set[Tuple[str, str, str]]:
    out: Set[Tuple[str, str, str]] = set()
    for u in units:
        if split and u.split != split:
            continue
        for s, p, o in u.facts:
            out.add((_normalize(s), _onto.gt_class(p), _normalize(o)))
    for r in records:
        if split and r.split != split:
            continue
        out.add((_normalize(r.subject), _onto.gt_class(r.predicate), _normalize(r.object)))
    return out


# ---------------------------------------------------------------------------
# manifest
# ---------------------------------------------------------------------------
def _sha(obj: Any) -> str:
    payload = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def manifest() -> Dict[str, Any]:
    units = load_units()
    records = load_structured()
    questions = load_questions()

    units_view = [
        {
            "id": u.unit_id,
            "kind": u.source_kind,
            "split": u.split,
            "text_sha256": u.text_sha256,
            "facts": sorted([_normalize(s), _onto.gt_class(p), _normalize(o)] for s, p, o in u.facts),
        }
        for u in units
    ]
    records_view = [
        {"id": r.record_id, "split": r.split,
         "fact": [_normalize(r.subject), _onto.gt_class(r.predicate), _normalize(r.object)]}
        for r in records
    ]
    questions_view = [
        {
            "id": q.qid, "category": q.category, "expect": q.expect, "split": q.split,
            "question": q.question,
            "expect_terms": sorted(_normalize(t) for t in q.expect_terms),
            "forbid_terms": sorted(_normalize(t) for t in q.forbid_terms),
            "source_kind": q.source_kind,
        }
        for q in questions
    ]

    by_kind: Dict[str, int] = {}
    for u in units:
        by_kind[u.source_kind] = by_kind.get(u.source_kind, 0) + 1

    facts_total = sum(len(u.facts) for u in units) + len(records)
    dev_units = sum(1 for u in units if u.split == "dev")
    hid_units = len(units) - dev_units
    dev_rows = sum(1 for r in records if r.split == "dev")
    hid_rows = len(records) - dev_rows

    m: Dict[str, Any] = {
        "schema": "rc10-benchmark/1",
        "split_rule": SPLIT_RULE,
        "ontology": {
            "gt_predicate_class_sha256": _sha(dict(_onto.GT_PREDICATE_CLASS)),
            "system_predicate_class_sha256": _sha(dict(_onto.SYSTEM_PREDICATE_CLASS)),
            "gt_predicates": len(_onto.GT_PREDICATE_CLASS),
            "system_predicates": len(_onto.SYSTEM_PREDICATE_CLASS),
        },
        "corpus": {
            "units_total": len(units),
            "units_by_kind": dict(sorted(by_kind.items())),
            "units_positive": sum(1 for u in units if u.facts),
            "units_noise": sum(1 for u in units if not u.facts),
            "structured_records": len(records),
            "facts_total": facts_total,
            "source_kinds": sorted(set(by_kind) | {"structured"}),
            "units_sha256": _sha(units_view),
            "records_sha256": _sha(records_view),
        },
        "split": {
            "units": {"dev": dev_units, "hidden": hid_units},
            "structured": {"dev": dev_rows, "hidden": hid_rows},
            "questions": {
                "dev": sum(1 for q in questions if q.split == "dev"),
                "hidden": sum(1 for q in questions if q.split == "hidden"),
            },
        },
        "questions": {
            "total": len(questions),
            "by_category": _count_by(questions, "category"),
            "by_expect": _count_by(questions, "expect"),
            "sha256": _sha(questions_view),
        },
    }
    m["manifest_sha256"] = _sha(m)
    return m


def _count_by(questions: Iterable[Question], attr: str) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for q in questions:
        k = getattr(q, attr)
        out[k] = out.get(k, 0) + 1
    return dict(sorted(out.items()))


def manifest_digest() -> str:
    return manifest()["manifest_sha256"]


if __name__ == "__main__":
    print(json.dumps(manifest(), ensure_ascii=False, indent=2, sort_keys=True))
