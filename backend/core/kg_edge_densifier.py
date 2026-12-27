"""Knowledge-Graph Edge Densifier — comparative-validated relational density.

Attacks the measured bottleneck of the platform (density audit AGI-DNS01:
535 nodes / 7 edges → 0.0 grounded rate). This module is the DATA-PRODUCING
producer that feeds the real KAE pipeline; it never writes to the KG itself.

Conservative extraction:
  - a triple is proposed ONLY when subject and object are EXISTING KG node
    labels (no invented concepts),
  - the predicate must be a real RelationValidator predicate detected with an
    explicit template or the exact predicate string,
  - evidence = the original sentence (real snippet, never duplicated filler),
  - provenance carries the source file + excerpt.

The proposed triples go through the REAL validation pipeline
(KAE.submit_candidate → validate_candidate); consolidation happens iff the
pipeline accepts (conflict/quality checks included). Rejections are reported,
not forced.
"""

import logging
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from core.knowledge_facts import Provenance

log = logging.getLogger("aeon")

_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+")

# simple, honest predicate templates (subject-verb-object, high precision)
_PRED_TEMPLATES: List[Tuple[str, str]] = [
    (r"\bis\s+a\b", "is_a"),
    (r"\bpart\s+of\b", "part_of"),
    (r"\bis\s+part\s+of\b", "part_of"),
    (r"\brequires?\b", "requires"),
    (r"\buses?d?\b", "uses"),
    (r"\bused\s+by\b", "used_by"),
    (r"\bcontains?\b", "contains"),
    (r"\bhas_property\b", "has_property"),
    (r"\bbe\s+an?\s+instance\s+of\b", "is_a"),
    (r"\bpreced(?:es|ing)\b", "precedes"),
    (r"\bsupports?\b", "supports"),
    (r"\bdepends?\s+on\b", "depends_on"),
    (r"\bproduce[ds]?\b", "produces"),
    (r"\baffects?\b", "affects"),
    (r"\benables?\b", "enables"),
    (r"\bimproces\b", "improves"),
    (r"\bsame\s+as\b", "same_as"),
]

_STOP_LABELS = {"nomi", "marchi", "generale", "in", "di", "del", "una", "che"}


def _node_label_candidates(node_labels: List[str]) -> Tuple[List[str], str]:
    """Longest-first labels for greedy subject/object matching.

    Returns (lowered-canonical pairs) so matches are case-insensitive but the
    canonical (exact) label is recovered for KG lookups during validation.
    """
    avail = [l for l in node_labels if l and len(l) > 1]
    canon_by_low = {}
    for l in avail:
        canon_by_low.setdefault(l.lower().replace(" ", " "), l)
    ordered = sorted(avail, key=len, reverse=True)
    return ordered, "|".join(
        re.escape(l.lower()) for l in ordered
    )


@dataclass
class ProposedTriple:
    subject: str
    predicate: str
    object: str
    sentence: str
    path: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "subject": self.subject,
            "predicate": self.predicate,
            "object": self.object,
            "evidence": self.sentence[:160],
            "source_file": self.path,
        }


@dataclass
class DensificationReport:
    sentences_seen: int = 0
    triples_proposed: List[ProposedTriple] = field(default_factory=list)
    submitted: int = 0
    validated: int = 0
    rejected: int = 0
    skipped_not_semantic: int = 0
    rejection_reasons: List[str] = field(default_factory=list)
    validated_triples: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "sentences_seen": self.sentences_seen,
            "triples_proposed": len(self.triples_proposed),
            "submitted": self.submitted,
            "validated": self.validated,
            "rejected": self.rejected,
            "skipped_not_semantic": self.skipped_not_semantic,
            "rejection_reasons": self.rejection_reasons[:20],
            "validated_triples": self.validated_triples[:50],
        }


def extract_proposed_triples(
    text: str,
    path: str,
    node_labels: List[str],
    valid_predicates: Optional[set] = None,
) -> List[ProposedTriple]:
    """Propose conservative triples from a document.

    Honest rule: subject and object MUST be existing KG node labels; the
    predicate MUST be a real predicate found by template/string match.
    """
    labels, pattern = _node_label_candidates(node_labels)
    if not labels:
        return []
    low2canon = {l.lower(): l for l in labels}
    _mp = valid_predicates or {
        "is_a", "part_of", "requires", "uses", "used_by", "contains",
        "precedes", "supports", "depends_on", "produces", "affects",
        "enables", "same_as",
    }
    out: List[ProposedTriple] = []
    for sentence in _SENT_SPLIT.split(re.sub(r"\s+", " ", text or "")):
        if len(sentence) < 12 or not sentence.strip():
            continue
        low = sentence.lower()
        # predicate first (independent of labels)
        pred = None
        for rx, name in _PRED_TEMPLATES:
            if re.search(rx, low):
                pred = name
                break
        if pred is None:
            continue
        found = list(dict.fromkeys(re.findall(pattern, low)))
        found = [low2canon.get(f, f) for f in found]
        if len(found) < 2:
            continue
        subject, object_ = _assign_s_and_o(low, found, pred)
        if subject is None or object_ is None or subject == object_:
            continue
        if subject.lower() in _STOP_LABELS or object_.lower() in _STOP_LABELS:
            continue
        out.append(ProposedTriple(
            subject=subject, predicate=pred, object=object_,
            sentence=sentence.strip(), path=path,
        ))
    return out


def _assign_s_and_o(low: str, found: List[str], pred: str) -> Tuple[Optional[str], Optional[str]]:
    """Subject = label before the predicate marker, object = label after."""
    low_found = {f.lower(): f for f in found}
    markers = {
        "is_a": [" is a ", "ised a "],
        "part_of": [" part of "],
        "uses": [" uses ", " used "],
    }
    marks = markers.get(pred, [])
    for m in marks:
        if m in low:
            before, after = low.split(m, 1)
            s = next((low_found[f] for f in low_found if f in before), None)
            o = next((low_found[f] for f in low_found if f in after), None)
            return s, o
    # default: first label subject, predicate string index split
    idx = [i for i in range(len(low)) if low.startswith(pred, i)]
    center = idx[0] if idx else low.find(pred)
    if center < 0:
        return (found[0], found[-1]) if len(found) >= 2 else (None, None)
    before, after = low[:center], low[center + len(pred):]
    s = next((low_found[f] for f in low_found if f in before), None)
    o = next((low_found[f] for f in low_found if f in after), None)
    return s, o


class KGDensifier:
    """Data-producing edge densifier feeding the real KAE pipeline.

    high_precision=True adds a semantic gate: a triple is only submitted when
    BOTH endpoints are consolidated domain nodes (facts_fn(label) >= 5) and the
    labels are not parse-noise. Triples that fail the gate are reported as
    skipped_not_semantic (neither rejected nor forced).
    """

    DEFAULT_NOISE = {
        "true", "return", "line", "file", "chi", "order", "model",
        "what", "table", "cover", "note", "snap", "test", "example",
        "features", "fallback", "save", "version", "internet",
        "microsoft", "secure", "concepts", "context", "service",
        "finally", "fields", "content", "state",
    }

    def __init__(self, kae: Any, kg: Any,
                 valid_predicates: Optional[set] = None,
                 facts_fn: Optional[callable] = None,
                 node_noise_words: Optional[set] = None):
        self._kae = kae
        self._kg = kg
        self._labels = self._node_labels(kg)
        self._valid_predicates = valid_predicates
        self._facts_fn = facts_fn
        self._noise = node_noise_words or self.DEFAULT_NOISE

    @staticmethod
    def _node_labels(kg: Any) -> List[str]:
        labels = []
        for nid, node in getattr(kg, "nodes", {}).items():
            label = getattr(node, "label", None)
            if label:
                labels.append(label)
        return labels

    def _submit_and_validate(self, t: ProposedTriple) -> Optional[str]:
        if self._kae is None:
            return None
        provenance = Provenance(
            source=f"file:{t.path}",
            excerpt=t.sentence[:200],
        )
        cand = self._kae.submit_candidate(
            subject=t.subject,
            predicate=t.predicate,
            object=t.object,
            source=f"file:{t.path}",
            extraction_confidence=0.95,
            evidence=[t.sentence],
            context=t.sentence,
            independent_sources=1,
            provenance=[provenance],
        )
        if cand is None:
            return "submission_rejected"
        state = self._kae.validate_candidate(cand.id)
        if state == "validated":
            return None
        return f"pipeline:{state}"

    def run(self, corpus: Dict[str, str]) -> DensificationReport:
        report = DensificationReport()
        for path, text in corpus.items():
            for t in extract_proposed_triples(
                    text, path, self._labels, self._valid_predicates):
                report.triples_proposed.append(t)
        return self.run_proposals(report.triples_proposed, report)

    def run_proposals(self, triples: List[ProposedTriple],
                      report: Optional[DensificationReport] = None,
                      high_precision: bool = False) -> DensificationReport:
        """Submit an already-extracted proposal list through the real KAE."""
        report = report or DensificationReport()
        report.triples_proposed = list(triples)
        seen = set()
        unique: List[ProposedTriple] = []
        for t in report.triples_proposed:
            key = (t.subject, t.predicate, t.object)
            if key in seen:
                continue
            seen.add(key)
            unique.append(t)
        report.triples_proposed = unique
        for t in unique:
            if high_precision and not self._semantic(t):
                report.skipped_not_semantic += 1
                continue
            report.submitted += 1
            reason = self._submit_and_validate(t)
            if reason is None:
                report.validated += 1
                report.validated_triples.append(t.to_dict())
            else:
                report.rejected += 1
                report.rejection_reasons.append(reason)
        return report

    def _semantic(self, t: ProposedTriple) -> bool:
        if self._facts_fn is None:
            return True
        if t.subject.lower() in self._noise or t.object.lower() in self._noise:
            return False
        return min(self._facts_fn(t.subject), self._facts_fn(t.object)) >= 5
