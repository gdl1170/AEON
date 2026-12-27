"""Where a piece of knowledge comes from, and what that proves.

Eight different things used to be called "source" or "evidence". They are kept
apart here, because only two of them can support a statement: the sentence (or
the table row) that states a relation, and the sentence that says what a node
is. The stamp of who let a node in, the name of an internal producer, the
document alone, and above all a description written by AEON itself, prove
nothing.

Read-only. The classes of evidence come from ``core.evidence_census``, the only
place that decides them; this module adds what surrounds a sentence: its kind of
source, its position, the fingerprint of its document, how it was read.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass
from functools import lru_cache
from typing import Any, Dict, List, Mapping, Optional, Tuple

from core.evidence_census import GENERATED, classify_evidence, record_marker

# ── the kinds of source ──────────────────────────────────────────────────────
FILE, DOCUMENT, WEB, DATABASE, EXPERIMENT, SYSTEM, TECHNICAL, NO_SOURCE = (
    "file", "document", "web", "database", "experiment", "system", "technical", "none")
_KIND_OF_PREFIX = {
    "file": FILE, "document": DOCUMENT, "doc": DOCUMENT, "pdf": DOCUMENT, "scan": DOCUMENT, "email": DOCUMENT,
    "web": WEB, "url": WEB, "http": WEB, "https": WEB, "database": DATABASE, "db": DATABASE, "sql": DATABASE,
    "experiment": EXPERIMENT, "test": EXPERIMENT, "system": SYSTEM, "aeon": SYSTEM, "technical": TECHNICAL,
}
#: Kinds whose text can be opened and read again.
DOCUMENTARY = frozenset((FILE, DOCUMENT, WEB, DATABASE))

# ── what a piece of evidence is evidence of ──────────────────────────────────
ADMISSION = "admission"                  # who let the node into the graph
PRODUCER = "technical_producer"          # which part of AEON wrote it
DOCUMENT_ONLY = "document"               # the document, without a sentence
NODE = "node_evidence"                   # a sentence about the node itself
RELATION = "relation_evidence"           # the sentence that states the relation
DERIVED = "derived_evidence"             # worked out from other knowledge
GENERATED_TEXT = "generated_description"  # written by AEON
CORROBORATION = "independent_corroboration"
ADMISSIBLE = frozenset((NODE, RELATION, CORROBORATION))

# ── how a sentence compares with its document ────────────────────────────────
EXACT, NORMALIZED, NOT_FOUND, UNVERIFIABLE = "exact", "normalized", "not_found", "unverifiable"

# ── the same statement seen again ────────────────────────────────────────────
SAME_SOURCE = "SAME_SOURCE_REOBSERVATION"
INDEPENDENT = "INDEPENDENT_SOURCE_CORROBORATION"
DERIVED_SOURCE = "DERIVED_SOURCE"
DUPLICATE_CONTENT = "DUPLICATE_CONTENT"
CONFLICTING = "CONFLICTING_EVIDENCE"
OBSERVATIONS = (SAME_SOURCE, INDEPENDENT, DERIVED_SOURCE, DUPLICATE_CONTENT, CONFLICTING)


@dataclass(frozen=True)
class SourceRef:
    label: str
    kind: str
    origin: str

    @property
    def documentary(self) -> bool:
        return self.kind in DOCUMENTARY


def classify_source(label: Any) -> SourceRef:
    """``file:book.pdf`` is a document; ``concept_learning_engine`` is a part of AEON."""
    text = str(label or "").strip()
    if not text or text in ("default", "derived", "unknown"):
        return SourceRef(text, NO_SOURCE, "")
    prefix, _, rest = text.partition(":")
    kind = _KIND_OF_PREFIX.get(prefix.lower()) if rest else None
    if kind:
        return SourceRef(text, kind, text if kind == WEB and prefix.lower().startswith("http") else rest.strip())
    return SourceRef(text, TECHNICAL, text)


@dataclass(frozen=True)
class EvidenceRecord:
    evidence_id: str
    role: str
    text: str
    """The words as they were stored, never rewritten."""
    excerpt: str
    source: str
    source_kind: str
    position: Optional[Tuple[int, int]]
    """First and last character in the retained document."""
    acquired_at: Optional[float]
    content_sha256: str
    extraction_method: str
    parser_version: str
    normalization: str
    transformation: str
    verification: str
    admissible: bool

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def evidence_id(source: Any, text: Any) -> str:
    """The same words in the same document always get the same id."""
    return "ev_" + hashlib.sha256(f"{source}\x1f{text}".encode()).hexdigest()[:16]


def _get(obj: Any, name: str, default: Any = None) -> Any:
    return obj.get(name, default) if isinstance(obj, Mapping) else getattr(obj, name, default)


def _flat(text: str) -> str:
    return " ".join(str(text).split()).casefold()


class EvidenceManager:
    """Evidence of nodes, relations and candidates, with its place in the text.

    ``texts`` maps an origin (the file name) to the retained text.
    """

    def __init__(self, texts: Optional[Mapping[str, str]] = None) -> None:
        self._texts = {str(k).lower(): v for k, v in (texts or {}).items()}
        self._hashes: Dict[str, str] = {}

    def text_of(self, source: Any) -> Optional[str]:
        return self._texts.get(classify_source(source).origin.lower())

    def content_hash(self, source: Any) -> str:
        origin = classify_source(source).origin.lower()
        if origin in self._texts and origin not in self._hashes:
            self._hashes[origin] = hashlib.sha256(self._texts[origin].encode()).hexdigest()
        return self._hashes.get(origin, "")

    def locate(self, sentence: str, source: Any) -> Tuple[str, Optional[Tuple[int, int]]]:
        """How the sentence compares with its document, and where it is."""
        text = self.text_of(source)
        if text is None:
            return UNVERIFIABLE, None
        at = text.find(sentence)
        if at >= 0:
            return EXACT, (at, at + len(sentence))
        words = sentence.split()
        if not words:
            return NOT_FOUND, None
        # A word may be split at the end of a line of the page.
        words[-1] = words[-1].rstrip(".;:,") or words[-1]
        found = re.search(r"\s+".join(r"(?:[-\xad]\s+)?".join(map(re.escape, w)) for w in words), text, re.IGNORECASE)
        return (NORMALIZED, found.span()) if found else (NOT_FOUND, None)

    def record(self, text: Any, source: Any, role: str, *, acquired_at: Optional[float] = None,
               method: str = "", parser_version: str = "", transformation: str = "") -> EvidenceRecord:
        words, ref = str(text or ""), classify_source(source)
        row = record_marker(text)
        generated = bool(words) and classify_evidence([text])[0] == GENERATED
        if generated:
            role = GENERATED_TEXT
        if row is not None:
            status, position = EXACT, None
        elif words and role in ADMISSIBLE:
            status, position = self.locate(words, source)
        else:
            status, position = UNVERIFIABLE, None
        return EvidenceRecord(
            evidence_id=evidence_id(ref.label, words), role=role, text=words, excerpt=" ".join(words.split())[:240],
            source=ref.label, source_kind=ref.kind, position=position, acquired_at=acquired_at,
            content_sha256=self.content_hash(source),
            extraction_method=method or ("structured row" if row is not None else "sentence reading"),
            parser_version=parser_version, normalization="spaces, letter case, words split at the end of a line" if status == NORMALIZED else "none",
            transformation=transformation or ("written by AEON" if generated else "none"),
            verification=status, admissible=role in ADMISSIBLE and bool(words))

    # one record per thing that is known about the item ---------------------------------

    def of_relation(self, edge: Any, candidate: Any = None) -> List[EvidenceRecord]:
        source = str(_get(edge, "source", "") or "")
        provenance = list(_get(candidate, "provenance", None) or []) or list(_get(edge, "sources", None) or [])
        first = provenance[0] if provenance else {}
        version = str(_get(first, "document_version", "") or "") if not isinstance(first, str) else ""
        out = [self.record(text, source, RELATION, acquired_at=_get(edge, "created_at"), parser_version=version)
               for text in (_get(edge, "evidence", None) or [])]
        for item in provenance[1:]:
            other = str(_get(item, "source", "") or "") if not isinstance(item, str) else item
            words = str(_get(item, "excerpt", "") or "") if not isinstance(item, str) else ""
            if other and other != source and words:
                kind = classify_observation(source, out[0].text if out else "", other, words)
                out.append(self.record(words, other, CORROBORATION if kind == INDEPENDENT else DERIVED,
                                       acquired_at=_get(item, "learned_at")))
        return out

    def of_node(self, node: Any, definition: Optional[Tuple[str, str]] = None) -> List[EvidenceRecord]:
        """What is recorded about the node itself; its relations are not here.

        A list of document names says where the node was met, not what it is, so
        those records are never admissible. ``definition`` is (sentence, source).
        """
        out: List[EvidenceRecord] = []
        stamp = str(_get(node, "source", "") or "")
        if stamp:
            out.append(self.record("", stamp, ADMISSION, acquired_at=_get(node, "created_at"),
                                   method="admission stamp"))
        for source in _get(node, "sources", None) or []:
            ref = classify_source(source)
            out.append(self.record("", ref.label, DOCUMENT_ONLY if ref.documentary else PRODUCER,
                                   acquired_at=_get(node, "updated_at"), method="source list of the node"))
        for fact in _get(node, "facts", None) or []:
            for source in _get(fact, "sources", None) or []:
                out.append(self.record(_get(fact, "content", ""), str(source), NODE, method="recorded fact"))
        if definition:
            out.append(self.record(definition[0], definition[1], NODE, method="defining sentence"))
        return out


# ── confirmations ────────────────────────────────────────────────────────────

def classify_observation(source_a: Any, text_a: str, source_b: Any, text_b: str,
                         groups: Optional[Mapping[str, str]] = None, conflicting: bool = False) -> str:
    """What a second encounter with the same statement is worth.

    Only another document, saying it in its own words, confirms anything.
    ``groups`` puts together documents that share their text (``source_groups``).
    """
    if conflicting:
        return CONFLICTING
    a, b = classify_source(source_a), classify_source(source_b)
    if a.origin == b.origin:
        return SAME_SOURCE
    if groups and groups.get(a.origin) and groups.get(a.origin) == groups.get(b.origin):
        return DUPLICATE_CONTENT
    if not (a.documentary and b.documentary):
        return DERIVED_SOURCE
    if not text_a or not text_b:
        return DERIVED_SOURCE  # nothing to read: independence cannot be shown
    left, right = _flat(text_a), _flat(text_b)
    if left == right or (min(len(left), len(right)) > 40 and (left in right or right in left)):
        return DERIVED_SOURCE  # the same words were copied from somewhere
    return INDEPENDENT


@lru_cache(maxsize=64)
def _sentence_set(text: str) -> frozenset:
    return frozenset(hash(s) for s in (_flat(p) for p in re.split(r"[.!?]\s", text)) if len(s) > 40)


def source_groups(texts: Mapping[str, str], shared: float = 0.5) -> Dict[str, str]:
    """origin -> the first document it shares most of its text with (or itself).

    The same book uploaded under two names is one source, not two.
    """
    names, group = sorted(texts), {}
    for i, name in enumerate(names):
        group[name] = name
        mine = _sentence_set(texts[name])
        for other in names[:i]:
            theirs = _sentence_set(texts[other])
            smaller = min(len(mine), len(theirs))
            if texts[name] == texts[other] or (smaller and len(mine & theirs) / smaller >= shared):
                group[name] = group[other]
                break
    return group


def register_observation(store: Any, candidate: Any, provenance: Any, sentence: str) -> str:
    """Count a repeated statement for what it is, keeping its history.

    Every re-reading used to raise ``independent_sources``, even of the same
    page: the counter is now raised only by a document that says it in its own
    words, and that document is recorded next to the first one.
    """
    first = str(_get(candidate, "source", "") or "")
    known = [str(_get(p, "source", "") or "") for p in (_get(candidate, "provenance", None) or [])]
    source = str(_get(provenance, "source", "") or "")
    earlier = " ".join(str(e) for e in (_get(candidate, "evidence", None) or [])[:1])
    kind = SAME_SOURCE if source in known else classify_observation(first, earlier, source, sentence)
    store.touch(candidate.id, source_hit=True)
    if kind != SAME_SOURCE and source and len(known) < 20:
        candidate.provenance.append(provenance)
    if kind == INDEPENDENT:
        store.confirm_source(candidate.id)
    return kind
