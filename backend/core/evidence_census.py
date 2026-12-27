"""Evidence census — the SINGLE read-only classifier of knowledge evidence.

RC-8 / FASE 1. Every surface that reports "how much of the graph is backed by
real evidence" (the ``COSA HO APPRESO`` renderer, ``/api/v1/knowledge/what-i-
learned``, the report and the tests) reads ITS numbers from here. No other
module is allowed to classify evidence, and this module never writes anything:
it does not touch the KG, the CandidateStore, a sidecar or the canonical.

Why a single function
---------------------
Before RC-8 every surface computed its own counts, so they diverged: the panel
said "Relazioni consolidate: 189" while the producer audit said 36 of those
edges were backed by an extracted sentence and 153 by a system-generated one.
A count that two surfaces can disagree about is not a measurement. The census
is the only producer of the evidence/provenance numbers; consumers only format.

Two LEVELS, never merged
------------------------
* **edge evidence** — the ``evidence`` strings recorded on a KG edge. That is
  what a relation was validated with.
* **node evidence** — the node's OWN provenance (``sources`` / ``access_count``
  / ``evidence_ids`` / fact-level source). An edge incident to a node is
  reported as a SEPARATE, clearly named level (``via_extracted_edge`` /
  ``via_generated_edge``) and is **never** copied onto the node: propagating
  edge evidence to nodes would fabricate provenance that no source recorded.

Classification rules (declared per item)
----------------------------------------
Every edge carries ``classifier_rule``, so a reader can tell HOW the class was
decided:

* ``isinstance:GeneratedText`` — the live object is a
  :class:`core.knowledge_extraction.GeneratedText`. Structural, authoritative.
* ``template:DescriptionGenerator.<variant>`` — a PERSISTED string matches one
  of the two :class:`~core.knowledge_extraction.DescriptionGenerator` templates
  (the constants are imported from the generator itself, never duplicated).
* ``source_comparison:verbatim`` — the string occurs EXACTLY in the source
  text, when a resolver supplies that text.
* ``source_comparison:normalized`` — the string occurs in the source text after
  a DECLARED normalization (whitespace collapsed, case folded). Reported
  separately from the exact match so a reader can tell the two apart.
* ``source_record:row_reference`` — the evidence is
  ``[record:<origin>#row:<n>#sha256:<16hex>]``: a reference to a structured
  source RECORD (a CSV row) rather than to extracted prose. It stays in the
  ``extracted`` class — the relation is backed by its record — but the rule is
  distinct, so a record reference is never conflated with a document sentence.
* ``no_generated_template`` — no generated template matched. This is NOT proof
  that the sentence was extracted: see the limitation below.

Honest limitation
-----------------
``DescriptionGenerator.describe`` also has a quote-derived branch that emits
``"<label> è <complement>."``, which is indistinguishable, once persisted, from
a real extracted sentence. When the caller supplies a ``source_resolver`` that
returns the retained text of an origin, the census can POSITIVELY verify an
evidence string (``source_comparison:verbatim``) or, after the DECLARED
normalization, report it as ``source_comparison:normalized``; when no text is
retained the class stays ``no_generated_template`` and the limitation is
published, never hidden. Consumers must therefore render ``extracted`` as "no
generated template trace" unless the run also reports
``extracted_verified_exact`` / ``extracted_verified_normalized`` for it.
Nothing here is ever used to ADMIT knowledge: validity is decided by the
validation pipeline, and this module is read-only.

RC-8 / FASE B — source text retention
-------------------------------------
The canonical DOES retain the full text of documents uploaded through the
``FileParser`` (``state.file_parser.files[*].content``). The census does not
reach into the state itself: :func:`resolver_from_file_parser` builds an
explicit, read-only resolver that call sites inject. A resolver built from a
*provider* (a zero-arg callable) stays correct when the parser object is
replaced by a restore/reset, which is why the injected form is a provider and
not a snapshot of ``file_parser.files``.
"""

from __future__ import annotations

import os
import re
from functools import lru_cache
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from core.error_handling import log_silent_error

SCHEMA = "evidence-census/v1"

# ── edge evidence classes ────────────────────────────────────────────────────
EXTRACTED = "extracted"          # no generated template matched
GENERATED = "generated"          # positively identified system-generated prose
ABSENT = "absent"                # consolidated edge with no evidence string
NO_RULE = "no_rule"              # edge carries no validated:<id> rule at all

EDGE_CLASSES = (EXTRACTED, GENERATED, ABSENT, NO_RULE)

#: Sentinel used ONLY by read paths when a classification could not be computed.
#: It is deliberately NOT in ``EDGE_CLASSES``: it never enters a census count.
#: A consumer must treat it as "not proven extracted", so a classifier failure
#: can never be mistaken for extracted evidence (conservative fail-safe).
UNCLASSIFIED = "unclassified"

# ── node evidence levels (disjoint from the edge classes) ────────────────────
LEVEL_OWN = "own"
LEVEL_VIA_EXTRACTED_EDGE = "via_extracted_edge"
LEVEL_VIA_GENERATED_EDGE = "via_generated_edge"
LEVEL_NONE = "none"

NODE_LEVELS = (LEVEL_OWN, LEVEL_VIA_EXTRACTED_EDGE, LEVEL_VIA_GENERATED_EDGE, LEVEL_NONE)

# ── classifier rules ─────────────────────────────────────────────────────────
RULE_GENERATED_TYPE = "isinstance:GeneratedText"
RULE_TEMPLATE_CATEGORY = "template:DescriptionGenerator.category"
RULE_TEMPLATE_EMERGENT = "template:DescriptionGenerator.emergent"
RULE_SOURCE_VERIFIED = "source_comparison:verbatim"
RULE_SOURCE_NORMALIZED = "source_comparison:normalized"
#: RC-10 / FASE D — the evidence is a SOURCE-RECORD REFERENCE, not prose: the
#: producer records ``[record:<origin>#row:<n>#sha256:<16hex>]`` when a fact
#: comes from a structured row (a CSV record) rather than from an extracted
#: sentence. The class stays ``extracted`` — the relation IS backed by its
#: source — but the rule is distinct so a reader can tell a record reference
#: from document prose. There is still exactly ONE classifier: this module.
RULE_SOURCE_RECORD = "source_record:row_reference"
RULE_NO_TEMPLATE = "no_generated_template"

#: The DECLARED normalization used by ``source_comparison:normalized``:
#: whitespace runs collapse to one space, the ends are stripped and the string
#: is case-folded. Nothing else is altered — no stemming, no punctuation
#: removal, no fuzzy matching — so a normalized hit still means "this exact
#: sequence of words occurs in the document", not "it looks similar". The exact
#: match is checked FIRST and reported with its own rule, so the two are never
#: conflated.
NORMALIZATION_NOTE = "whitespace collapsed + casefold; exact matches reported separately"
RULE_NO_EVIDENCE = "no_evidence_string"

#: RC-10 / FASE D FASE 2 — the states of a POSITIVE record verification. This
#: is a separate axis from the evidence class: a record whose row can no longer
#: be found stays ``extracted`` (it is still backed by its source record); only
#: the verification state reports that it could not be re-checked. A
#: ``hash_mismatch`` NEVER upgrades or downgrades the class — it says the row
#: changed after import, which is a fact about the file, not about the evidence.
RECORD_VERIFICATION_STATES = (
    "verified",
    "unverifiable",
    "hash_mismatch",
    "not_record",
)
#: Rule reported alongside :data:`UNCLASSIFIED` when the classifier raised.
RULE_UNCLASSIFIED = "classifier_error"

#: RC-8 / FASE D — the two populations of a producer are NEVER the same number.
#: ``RULE_ADMISSION`` names the population counted from ``GraphNode.source``
#: (the stamp written when the node enters the graph); ``RULE_ACQUISITION``
#: names the population counted by :func:`node_has_provenance`. A producer can
#: admit a node without ever recording evidence for it, so the difference is
#: published instead of being silently dropped — it is the whole point of the
#: reconciliation.
RULE_ADMISSION = "node_admission_stamp:GraphNode.source"
RULE_ACQUISITION = (
    "node_acquisition_evidence:sources|access_count|evidence_ids|fact_sources"
)
PRODUCER_READING = (
    "an admission stamp is NOT evidence: a producer may admit nodes that carry "
    "no recorded evidence; admitted >= with_recorded_provenance by construction"
)

#: RC-8 / FASE E — P5: a validated DECLARATION is not a RELATION. Consolidation
#: can only materialise an edge when BOTH endpoint nodes already exist in the
#: graph (``safe_add_edge`` needs two node ids), so a high "validated" count
#: never implies a high relation count. The census publishes the validated
#: declarations that produced no edge, split by the reason it can PROVE from the
#: graph (which endpoint is missing) and by evidence class — never by guessing a
#: cause it cannot observe.
LINKAGE_REASON_SUBJECT_ABSENT = "subject_not_in_graph"
LINKAGE_REASON_OBJECT_ABSENT = "object_not_in_graph"
LINKAGE_REASON_ENDPOINTS_PRESENT = "endpoints_present_edge_not_materialised"
LINKAGE_READING = (
    "a validated declaration materialises a KG relation only when BOTH endpoint "
    "nodes exist; the missing endpoint is reported, never inferred"
)
#: For an edge whose ``validated:<id>`` rule references a candidate that is no
#: longer ``validated``: the provable classification is the candidate's CURRENT
#: state (the edge survived a state change). ``state_reason`` refines it when the
#: revalidation marker is present.
LINKAGE_ORPHAN_REVALIDATION = "revalidation_below_threshold"
LINKAGE_ORPHAN_MISSING = "candidate_missing_from_store"
LINKAGE_ORPHAN_OTHER = "other_state_change"

#: RC-8 / FASE E — D9: a duplicate is a RE-OBSERVATION, not corroboration.
#: ``source_hits`` counts how many times the SAME declaration was seen again;
#: independent agreement is a different quantity (``independent_sources``). Two
#: observations of one source are still one source, so the two are classified
#: separately and never summed into a single "duplicates = quality" signal.
DUPLICATE_RULE = "candidate_dedup:source_hits>1"
DUPLICATE_REPEATED = "repeated_same_source"
DUPLICATE_CORROBORATED = "corroborated_multiple_sources"
DUPLICATE_READING = (
    "a duplicate is a re-observation: source_hits>1 means the same declaration "
    "was seen again, NOT that independent sources agreed; corroboration "
    "requires independent_sources>1"
)

#: Provenance CLASS tokens that denote a REAL EXTERNAL SOURCE (documentary
#: provenance). A source string carries documentary provenance when it has an
#: explicit ``<class>:<origin>`` shape whose class token is one of these
#: (``"file:doc.pdf"``, ``"web:https://…"``, ``"document:origin"``). A BARE
#: identifier with no colon (``"concept_learning_engine"``) is the name of an
#: internal producer: the pipeline stamped the node, no document provided it.
#:
#: This is a GOVERNED DECISION (2026-10-17, H1 option A), not an inferred
#: heuristic — see ``quality_matrix.json::h1_documented_provenance_measurement_
#: 2026_10_17``. It was measured on the real canonical (``b32c9a2d…``), where
#: the whole graph carries exactly THREE distinct ``sources`` values:
#: ``concept_learning_engine`` (x9) and two ``file:`` origins (x3). The class
#: list is deliberately NARROW: an unknown class token is never claimed as
#: documentary, so the reading can only understate, never overstate.
DOCUMENTARY_SOURCE_CLASSES = frozenset({
    "file", "document", "doc", "web", "url", "pdf", "scan", "email",
})


# ── provenance helpers (single authority) ────────────────────────────────────

def source_class_token(source: Any) -> str:
    """Class token of a provenance string, ``""`` for a bare (colon-less) name.

    ``"file:doc.pdf"`` -> ``"file"`` · ``"concept_learning_engine"`` -> ``""``.
    A token containing a path separator is an origin, not a class.
    """
    token, sep, _rest = str(source or "").partition(":")
    if not sep:
        return ""
    token = token.strip().lower()
    if not token or "/" in token or "\\" in token or " " in token:
        return ""
    return token


def node_provenance_sources(node: Any) -> List[str]:
    """Every provenance string recorded on a node (node level + fact level)."""
    out: List[str] = []
    try:
        for s in _get(node, "sources") or []:
            out.append(str(s))
        for fact in _get(node, "facts") or []:
            fact_sources = _get(fact, "sources")
            if fact_sources is None and isinstance(fact, dict):
                fact_sources = fact.get("sources")
            for s in fact_sources or []:
                out.append(str(s))
    except Exception:
        return out
    return out


def retained_documents(file_parser: Any) -> Dict[str, str]:
    """Read-only index ``name -> retained text`` for a ``FileParser``.

    Accepts the live object (``.files`` of ``FileInfo``), the serialized shape
    (a dict with ``files``) or ``None``. A document is indexed under its
    ``original_name``, its ``filename`` and its key, plus the basename of each,
    all lower-cased. Content is referenced, never copied, and only documents
    with non-empty text are indexed.

    First writer wins (``setdefault``): the parser itself refuses a second
    upload with the same original name, so the index cannot be ambiguous.
    Deterministic: iteration follows the parser's insertion order and nothing
    here sorts or re-hashes.
    """
    if file_parser is None:
        return {}
    files = _get(file_parser, "files", None)
    if files is None and isinstance(file_parser, dict):
        files = file_parser.get("files")
    if not isinstance(files, dict):
        return {}
    index: Dict[str, str] = {}
    for key, info in files.items():
        content = _get(info, "content", "") or ""
        if not isinstance(content, str) or not content.strip():
            continue
        names = [
            str(_get(info, "original_name", "") or ""),
            str(_get(info, "filename", "") or ""),
            str(key or ""),
        ]
        for name in names:
            name = name.strip().lower()
            if not name:
                continue
            index.setdefault(name, content)
            base = os.path.basename(name)
            if base and base != name:
                index.setdefault(base, content)
    return index


def resolve_origin_text(file_parser: Any, origin: Any) -> Optional[str]:
    """Retained text of a documentary origin, or ``None``.

    Only a string shaped ``<class>:<origin>`` with a class token in
    :data:`DOCUMENTARY_SOURCE_CLASSES` can be resolved: a bare producer
    identifier was never a document, so it has no text to compare against.
    Exact name first, then basename; when several documents share a basename
    the exact match still wins.
    """
    label = str(origin or "").strip()
    token, sep, rest = label.partition(":")
    if not sep or token.strip().lower() not in DOCUMENTARY_SOURCE_CLASSES:
        return None
    key = rest.strip().lower()
    if not key:
        return None
    documents = retained_documents(file_parser)
    text = documents.get(key)
    if text is not None:
        return text
    return documents.get(os.path.basename(key))


def resolver_from_file_parser(file_parser_provider: Any) -> Callable[[str], Optional[str]]:
    """Build a ``census(source_resolver=…)`` callable from a parser PROVIDER.

    ``file_parser_provider`` may be a ``FileParser``, its serialized dict, or a
    zero-arg callable returning either. The callable form is the one production
    uses: ``FileParser`` is REPLACED on restore/reset, so a resolver that
    captured the old object would silently stop resolving new uploads. The
    provider is re-evaluated on every lookup; the index itself is rebuilt per
    lookup and never cached across calls.
    """

    def _resolver(origin: Any) -> Optional[str]:
        target = file_parser_provider() if callable(file_parser_provider) \
            else file_parser_provider
        return resolve_origin_text(target, origin)

    def _documents() -> int:
        target = file_parser_provider() if callable(file_parser_provider) \
            else file_parser_provider
        return len(_get(target, "files", None) or ())

    _resolver.documents = _documents  # lets a caller see that the texts changed
    return _resolver


def node_has_documentary_provenance(node: Any) -> bool:
    """True when a node's recorded provenance includes a REAL EXTERNAL SOURCE.

    Documentary provenance = at least one source string shaped
    ``<class>:<origin>`` with the class token in
    :data:`DOCUMENTARY_SOURCE_CLASSES`. A node whose provenance is only a bare
    producer identifier carries TECHNICAL provenance instead.

    Deliberately NOT :func:`node_has_provenance`: that one asks whether the node
    is acquisition-backed at all. A node can be acquisition-backed AND have no
    documentary source — which is exactly the distinction the report must
    expose rather than leave implicit.
    """
    for source in node_provenance_sources(node):
        if source_class_token(source) in DOCUMENTARY_SOURCE_CLASSES:
            return True
    return False


def admission_producer(stamp: Any) -> str:
    """Population key of the producer that ADMITTED a node (RC-8 / FASE D).

    ``GraphNode.source`` is the admission stamp. A documentary origin
    (``"file:doc.pdf"``) is grouped under its class token, so the key is a
    producer CLASS; a bare identifier (``"concept_learning_engine"``) is the
    producer NAME itself. An absent stamp is its own key (``""``) and is
    reported, never dropped: dropping it would make the counts stop summing to
    the graph.

    This function does NOT decide whether a node was acquired — that is
    :func:`node_has_provenance`. It only answers "who put the node here".
    """
    label = str(stamp or "").strip()
    if not label:
        return ""
    token = source_class_token(label)
    return token or label


def node_has_provenance(node: Any) -> bool:
    """True when a KG node carries ACQUISITION evidence, i.e. it was acquired
    through a traceable source rather than merely recognised.

    A node is acquisition-backed if ANY of these hold:

    * ``sources`` is non-empty — the sanctioned-source list populated by the
      real acquisition transitions (``KnowledgeGraph.register_source`` /
      KAE ``_consolidate``);
    * ``access_count > 0`` — the node has actually been used/confirmed;
    * ``evidence_ids`` is non-empty (the KAE evidence contract);
    * any of the node's ``facts`` carries its own ``sources``.

    The bare ``source`` origin stamp (e.g. ``"file:doc.md"``, ``"web:..."``)
    is ADMISSION metadata: every node admitted into the graph gets one. It is
    deliberately NOT acquisition evidence — counting it made every admitted
    node "acquired" and collapsed ``signal`` to zero. Only nodes for which
    NONE of the above holds are true semantic signals.
    """
    try:
        if _get(node, "sources"):
            return True
        if (_get(node, "access_count") or 0) > 0:
            return True
        if _get(node, "evidence_ids"):
            return True
        for fact in _get(node, "facts") or []:
            fact_sources = _get(fact, "sources")
            if fact_sources is None and isinstance(fact, dict):
                fact_sources = fact.get("sources")
            if fact_sources:
                return True
    except Exception:
        return False
    return False


# ── text / evidence classification ───────────────────────────────────────────

@lru_cache(maxsize=1)
def _generated_templates() -> Tuple[Tuple[re.Pattern, str], ...]:
    """Regexes for the generator's templates, built from the generator itself."""
    from core.knowledge_extraction import (
        DESCRIPTION_TEMPLATE_CATEGORY,
        DESCRIPTION_TEMPLATE_EMERGENT,
        DESCRIPTION_TEMPLATE_SUPPORT_PREFIX,
    )

    def _shape(template: str) -> str:
        # Turn the format string into a literal pattern: placeholders become
        # ``.+`` (non-empty, greedy within the literal anchors) and every other
        # character is escaped. Anchored so partial matches never classify.
        parts = re.split(r"(\{[a-z_]+\})", template)
        return "".join(
            r".+" if (p.startswith("{") and p.endswith("}")) else re.escape(p)
            for p in parts
        )

    category = re.compile("^" + _shape(DESCRIPTION_TEMPLATE_CATEGORY) + "$")
    emergent_base = _shape(DESCRIPTION_TEMPLATE_EMERGENT)
    emergent = re.compile(
        "^" + emergent_base
        + r"(?: " + re.escape(DESCRIPTION_TEMPLATE_SUPPORT_PREFIX) + r" .+\.)?$"
    )
    return (
        (category, RULE_TEMPLATE_CATEGORY),
        (emergent, RULE_TEMPLATE_EMERGENT),
    )


def _normalized_text(text: str) -> str:
    """The declared normalization (see :data:`NORMALIZATION_NOTE`)."""
    return re.sub(r"\s+", " ", text).strip().casefold()


def _evidence_match(
    values: List[str],
    source_text: Optional[str],
    source_text_normalized: Optional[str] = None,
) -> Optional[str]:
    """How the evidence relates to the retained text.

    ``"exact"`` / ``"normalized"`` / ``"none"``, or ``None`` when no text was
    supplied at all. ``None`` never means "not found".
    """
    if source_text is None:
        return None
    for value in values:
        try:
            if value in source_text:
                return "exact"
        except Exception:
            continue
    normalized = (
        source_text_normalized
        if source_text_normalized is not None
        else _normalized_text(source_text)
    )
    if not normalized:
        return "none"
    for value in values:
        try:
            needle = _normalized_text(value)
        except Exception:
            continue
        if needle and needle in normalized:
            return "normalized"
    return "none"


def record_marker(value: Any) -> Optional[Dict[str, Any]]:
    """Parsed parts of a record marker, or ``None`` (never a guess)."""
    if value is None:
        return None
    try:
        from core.knowledge_extraction import parse_record_evidence
    except Exception as exc:
        log_silent_error(
            "evidence_census",
            "record_marker_parse",
            exc=exc,
            note="record grammar unavailable; marker not parsed",
        )
        return None
    try:
        return parse_record_evidence(value)
    except Exception as exc:
        log_silent_error("evidence_census", "record_marker_parse", exc=exc)
        return None


def verify_record_evidence(
    value: Any,
    record_resolver: Optional[Callable[[str, int], Optional[str]]] = None,
) -> str:
    """Compare a record marker's digest with the retained row. Read-only.

    Returns one of :data:`RECORD_VERIFICATION_STATES`. The digest is recomputed
    with the PRODUCER's own :func:`core.knowledge_extraction.record_evidence`
    (no second sanitizer, no second grammar), so a difference can only mean the
    row changed since import.

    ``unverifiable`` is the honest answer when there is no retained row to
    compare with (no resolver, resolver error, origin/row not retained). It is
    never upgraded and never downgraded: only ``hash_mismatch`` reports a
    changed row, and NOTHING here changes the evidence class — verification is
    a separate axis from classification (FASE 2 contract).
    """
    parts = record_marker(value)
    if parts is None:
        return "not_record"
    if record_resolver is None:
        return "unverifiable"
    try:
        from core.knowledge_extraction import record_evidence
    except Exception as exc:
        log_silent_error(
            "evidence_census", "record_verify_import", exc=exc,
            note="producer digest helper unavailable; row unverifiable",
        )
        return "unverifiable"
    origin = str(parts.get("origin") or "")
    row = int(parts.get("row") or 0)
    expected_marker = str(parts.get("sha256") or "")
    try:
        row_text = record_resolver(origin, row)
    except Exception as exc:
        log_silent_error(
            "evidence_census", "record_verify_resolver", exc=exc,
            note="record resolver failed; row unverifiable",
        )
        return "unverifiable"
    if row_text is None:
        return "unverifiable"
    try:
        rebuilt = record_evidence(
            origin, row, "", "", "", row_text=str(row_text))
    except Exception as exc:
        log_silent_error("evidence_census", "record_verify_digest", exc=exc)
        return "unverifiable"
    actual = getattr(rebuilt, "digest", "") or ""
    return "verified" if actual and actual == expected_marker else "hash_mismatch"


def record_resolver_from_provider(
    provider: Any,
) -> Callable[[str, int], Optional[str]]:
    """Build a ``(origin, row) -> row_text`` resolver from a PROVIDER.

    ``provider`` is a zero-arg callable returning
    ``{origin: {row_number: row_text}}``. The caller owns how those rows were
    read (the producer's :func:`read_structured_csv` is the expected way), so
    this module never parses a file itself and can never disagree with the
    importer about a row's identity. A provider — not a snapshot — because a
    reader can be replaced at runtime; a stale snapshot would verify against a
    document that no longer exists.
    """
    def resolver(origin: str, row: int) -> Optional[str]:
        try:
            table = provider() or {}
        except Exception as exc:
            log_silent_error(
                "evidence_census", "record_resolver_provider", exc=exc,
                note="record provider failed; rows unverifiable",
            )
            return None
        rows = table.get(str(origin or ""))
        if not isinstance(rows, dict):
            return None
        value = rows.get(int(row))
        return None if value is None else str(value)

    return resolver


def is_record_evidence(value: Any) -> bool:
    """True iff ``value`` is a source-record reference (RC-10 / FASE D).

    Two accepted forms, both decided by the PRODUCER, never by a copy of its
    grammar here:

    * a live :class:`core.knowledge_extraction.SourceRecordEvidence` object
      (structural check);
    * a PERSISTED string, where JSON has no subclasses, parsed by the producer's
      own :func:`core.knowledge_extraction.parse_record_evidence`.

    If the producer cannot be imported the answer is ``False`` — the caller then
    reports the weaker ``no_generated_template`` rule. That degrades the RULE,
    never the class: a relation whose evidence is a record stays ``extracted``,
    which is the conservative direction (it is not quietly promoted to a
    stronger claim).
    """
    if value is None:
        return False
    try:
        from core.knowledge_extraction import (
            SourceRecordEvidence,
            parse_record_evidence,
        )
    except Exception as exc:  # never silent: a failed probe weakens the rule
        log_silent_error(
            "evidence_census",
            "record_evidence_probe",
            exc=exc,
            note="SourceRecordEvidence unavailable; record rule not reported",
        )
        return False
    try:
        if isinstance(value, SourceRecordEvidence):
            return True
        return parse_record_evidence(str(value)) is not None
    except Exception as exc:
        log_silent_error(
            "evidence_census",
            "record_evidence_parse",
            exc=exc,
            note="record marker could not be parsed; not reported as a record",
        )
        return False


def classify_text(
    value: Any,
    source_text: Optional[str] = None,
    source_text_normalized: Optional[str] = None,
) -> Tuple[str, str]:
    """Classify ONE evidence value. Returns ``(class, rule)``.

    The structural check comes first: a live ``GeneratedText`` is generated by
    type, whatever it says. Only for a PERSISTED string (where the type is gone
    — JSON has no subclasses) does the classifier fall back to the generator's
    own templates, and it says so in the returned rule.

    When the caller supplies retained source text, an exact containment hit is
    reported as ``source_comparison:verbatim``; a hit that only holds after the
    DECLARED normalization is reported as ``source_comparison:normalized``.
    Pass ``source_text_normalized`` to reuse a precomputed normalization (the
    census does this once per origin); otherwise it is computed here.
    """
    text = str(value)
    try:
        from core.knowledge_extraction import GeneratedText
        if isinstance(value, GeneratedText):
            return GENERATED, RULE_GENERATED_TYPE
    except Exception as exc:  # never silent: a failed probe degrades classification
        log_silent_error(
            "evidence_census",
            "generated_type_probe",
            exc=exc,
            note="GeneratedText unavailable; falling back to template-only classification",
        )
    for pattern, rule in _generated_templates():
        if pattern.match(text):
            return GENERATED, rule
    # FASE D: a source-record reference is a first-class evidence form. It is
    # checked BEFORE the source comparison because a marker is never a substring
    # of the retained document text; without this branch it would be reported
    # as ``no_generated_template`` and a record-backed relation would be
    # indistinguishable from unverified prose.
    if is_record_evidence(value):
        return EXTRACTED, RULE_SOURCE_RECORD
    if source_text is not None and text and text in source_text:
        return EXTRACTED, RULE_SOURCE_VERIFIED
    if source_text is not None and text:
        normalized = (
            source_text_normalized
            if source_text_normalized is not None
            else _normalized_text(source_text)
        )
        needle = _normalized_text(text)
        if needle and normalized and needle in normalized:
            return EXTRACTED, RULE_SOURCE_NORMALIZED
    return EXTRACTED, RULE_NO_TEMPLATE


def classify_evidence(
    values: Iterable[Any],
    source_text: Optional[str] = None,
    source_text_normalized: Optional[str] = None,
) -> Tuple[str, str]:
    """Classify a list of evidence strings for one relation.

    ``generated`` wins over ``extracted``: one generated sentence is enough to
    make the relation's evidence non-admissible, so the census can never
    overstate the number of relations backed by real text. Empty -> ``absent``.
    """
    items = [v for v in values if v is not None and str(v)]
    if not items:
        return ABSENT, RULE_NO_EVIDENCE
    rules: List[str] = []
    for value in items:
        cls, rule = classify_text(
            value,
            source_text=source_text,
            source_text_normalized=source_text_normalized,
        )
        if cls == GENERATED:
            return GENERATED, rule
        rules.append(rule)
    # Prefer the strongest declared rule when several apply.
    for preferred in (
        RULE_SOURCE_VERIFIED,
        RULE_SOURCE_NORMALIZED,
        RULE_SOURCE_RECORD,
        RULE_NO_TEMPLATE,
    ):
        if preferred in rules:
            return EXTRACTED, preferred
    return EXTRACTED, RULE_NO_TEMPLATE


def classify_edge(
    edge: Any,
    source_text: Optional[str] = None,
    source_text_normalized: Optional[str] = None,
) -> Tuple[str, str]:
    """Classify ONE consolidated KG edge exactly as :func:`census` does.

    Public read-only entry point for an answer path that must DECLARE the class
    of a relation it is about to state. There is exactly ONE classifier: this
    delegates to :func:`classify_evidence`, and :func:`census` calls THIS
    function, so a read path and the census can never disagree about an edge.

    An edge that carries no ``validated:<id>`` rule is ``no_rule`` (it was not
    produced by the consolidation path at all); otherwise the edge's evidence
    strings decide, and a generated sentence always wins over extracted ones.

    O1-declare: a COMPLETE persisted declaration
    (``metadata.evidence_class`` in {extracted, generated} plus a non-empty
    ``metadata.classifier_rule``) is honored, EXCEPT when the sole classifier
    detects ``generated`` at read time (GEN-1: a persisted stamp can never
    downgrade prose positively identified as generated) or the evidence is
    structurally empty (``absent`` is never stampable). A partial or unknown
    stamp is fail-closed: the census re-derives exactly as before.
    """
    if not _rule_candidate_id(edge):
        return NO_RULE, RULE_NO_EVIDENCE
    # O1-declare: read the persisted declaration (dict shape AND live object).
    metadata = _get(edge, "metadata") or {}
    stamp_class = metadata.get("evidence_class") if isinstance(metadata, dict) else None
    stamp_rule = metadata.get("classifier_rule") if isinstance(metadata, dict) else None
    # The sole classifier still runs: it decides structural/absent/GEN-1 cases
    # and is the fail-closed fallback for any malformed declaration.
    derived_class, derived_rule = classify_evidence(
        _evidence_values(edge),
        source_text=source_text,
        source_text_normalized=source_text_normalized,
    )
    if not (
        stamp_class in (EXTRACTED, GENERATED)
        and isinstance(stamp_rule, str)
        and stamp_rule
    ):
        return derived_class, derived_rule
    if stamp_class == GENERATED:
        return (GENERATED, stamp_rule)
    if derived_class == GENERATED or derived_class == ABSENT:
        return (derived_class, derived_rule)
    return (EXTRACTED, stamp_rule)


def edge_evidence_class(
    edge: Any,
    source_text: Optional[str] = None,
    source_text_normalized: Optional[str] = None,
) -> Tuple[str, str]:
    """Never-raising wrapper around :func:`classify_edge` for read paths.

    A failure is reported as ``(unclassified, classifier_error)``. Because
    ``unclassified`` is not one of :data:`EDGE_CLASSES`, a consumer that asks
    "is this relation backed by extracted evidence?" and compares against
    ``EXTRACTED`` stays conservative: an error is never read as proof.
    """
    try:
        return classify_edge(
            edge,
            source_text=source_text,
            source_text_normalized=source_text_normalized,
        )
    except Exception:
        return UNCLASSIFIED, RULE_UNCLASSIFIED


# ── graph access (works on live objects AND on the serialized dict shape) ────

def _get(obj: Any, name: str, default: Any = None) -> Any:
    """Attribute-or-key read, so the census works on GraphNode/GraphEdge and on
    the persisted ``state.json`` dict shape with the same code."""
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _node_items(kg: Any) -> List[Any]:
    """Nodes in a deterministic order (insertion order when available)."""
    nodes = _get(kg, "nodes") or {}
    if isinstance(nodes, dict):
        order = _get(kg, "_order") or []
        seen = set()
        out = []
        for nid in order:
            node = nodes.get(nid)
            if node is not None:
                out.append(node)
                seen.add(nid)
        for nid in sorted(nodes, key=str):
            if nid not in seen:
                out.append(nodes[nid])
        return out
    return list(nodes)


def _edge_items(kg: Any) -> List[Any]:
    return list(_get(kg, "edges") or [])


def _evidence_values(edge: Any) -> List[Any]:
    """The RAW evidence objects of an edge.

    The census must classify the raw values, never their ``str()`` projection:
    ``GeneratedText`` is a ``str`` subclass, so stringifying it would erase the
    structural type and a generated sentence would be classified as extracted
    by absence of a template. ``_evidence_strings`` is only for comparisons.
    """
    ev = _get(edge, "evidence") or []
    if isinstance(ev, (str, bytes)):
        ev = [ev]
    return [x for x in ev if x is not None and str(x)]


def _evidence_strings(edge: Any) -> List[str]:
    return [str(x) for x in _evidence_values(edge)]


def _rule_candidate_id(edge: Any) -> str:
    """``validated:<candidate_id>`` rule of an edge, ``""`` when absent."""
    for rule in _get(edge, "rules") or []:
        text = str(rule)
        if text.startswith("validated:"):
            return text.split(":", 1)[1]
    return ""


def _node_label(node: Any) -> str:
    return str(_get(node, "label", "") or "")


def _node_ident(node: Any) -> str:
    return str(_get(node, "id", "") or "")


def _node_names(node: Any) -> List[str]:
    """Every name a node answers to: its label plus its aliases (FASE E).

    A candidate's endpoint is checked against this set with an EXACT casefold
    match — never fuzzy, never stemmed — so "the endpoint is not a node" is a
    provable statement and not an approximation.
    """
    names = [str(_get(node, "label", "") or "")]
    aliases = _get(node, "aliases") or []
    if isinstance(aliases, (str, bytes)):
        aliases = [aliases]
    names.extend(str(a) for a in aliases)
    return [n.strip().casefold() for n in names if str(n).strip()]


def _int_field(obj: Any, name: str, default: int = 1) -> int:
    """Integer counter of a candidate, ``default`` when absent/unreadable.

    The producer's own default for the dedup counters is 1 (``to_dict``/
    ``from_dict``), so an absent counter means "seen once", never zero.
    """
    value = _get(obj, name, default)
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _orphan_reason_class(detail: Any) -> str:
    """Why an edge's ``validated:<id>`` candidate is no longer validated.

    Provable classification: the candidate is absent from the store, or its
    ``state_reason`` carries the revalidation marker, or it is some other state
    change. Nothing is inferred beyond what the record states.
    """
    if not detail:
        return LINKAGE_ORPHAN_MISSING
    reason = str(detail.get("state_reason", "") or "").strip().upper()
    if reason.startswith("RIVALIDATION"):
        return LINKAGE_ORPHAN_REVALIDATION
    return LINKAGE_ORPHAN_OTHER


# ── the census ───────────────────────────────────────────────────────────────

def census(
    knowledge_graph: Any,
    candidates: Any = None,
    source_resolver: Optional[Callable[[str], Optional[str]]] = None,
    record_resolver: Optional[Callable[[str, int], Optional[str]]] = None,
) -> Dict[str, Any]:
    """Read-only census of evidence and provenance. Deterministic, idempotent.

    ``source_resolver(origin)`` may return the retained text of a source so the
    census can positively verify an evidence string (``source_comparison:
    verbatim``); when it returns ``None`` the classification stays
    ``no_generated_template`` and the limitation is published, never hidden.

    ``record_resolver(origin, row)`` may return the retained text of one row of
    a structured source so a ``source_record:row_reference`` marker can be
    re-checked (FASE 2): the digest is recomputed from the row text and
    compared with the one in the marker. The outcome is a SEPARATE axis
    (:data:`RECORD_VERIFICATION_STATES`) and never changes the evidence class —
    a row that changed after import is still backed by the record it named, the
    file simply no longer agrees. ``None`` means "cannot re-check", never
    "wrong".
    """
    nodes = _node_items(knowledge_graph)
    edges = _edge_items(knowledge_graph)

    nodes_by_level: Dict[str, int] = {level: 0 for level in NODE_LEVELS}
    edges_by_class: Dict[str, int] = {cls: 0 for cls in EDGE_CLASSES}

    node_details: List[Dict[str, Any]] = []
    edge_details: List[Dict[str, Any]] = []

    # ── edges: classification + linkage ─────────────────────────────────────
    incident: Dict[str, List[Dict[str, Any]]] = {}
    rule_candidate_ids: set = set()
    source_cache: Dict[str, Optional[str]] = {}
    source_norm_cache: Dict[str, Optional[str]] = {}
    # FASE D / FASE 2 — positive re-check of record references. One state per
    # edge that carries a record marker; the four states partition those edges.
    records_by_state: Dict[str, int] = {
        state: 0 for state in RECORD_VERIFICATION_STATES
    }
    record_details: List[Dict[str, Any]] = []

    for edge in edges:
        origin = str(_get(edge, "source", "") or "")
        cid = _rule_candidate_id(edge)
        raw_evidence = _evidence_values(edge)
        evidence = [str(v) for v in raw_evidence]

        if source_resolver is not None:
            if origin not in source_cache:
                try:
                    source_cache[origin] = source_resolver(origin)
                except Exception:
                    source_cache[origin] = None
            source_text = source_cache.get(origin)
        else:
            source_text = None
        if source_text is not None and origin not in source_norm_cache:
            source_norm_cache[origin] = _normalized_text(source_text)
        source_text_normalized = source_norm_cache.get(origin)

        if cid:
            rule_candidate_ids.add(cid)
        # ONE classifier for an edge: the same public function a read path
        # calls, so the census and an answer path can never disagree about the
        # class of a relation.
        ev_class, ev_rule = classify_edge(
            edge,
            source_text=source_text,
            source_text_normalized=source_text_normalized,
        )

        # Positive verification (FASE B): does the recorded evidence actually
        # occur in the retained text? ``None`` means "no text to compare with",
        # never "not found". A generated edge that DOES occur in the source
        # would be a contradiction worth surfacing, so it is measured too.
        evidence_match = _evidence_match(
            evidence, source_text, source_text_normalized
        )

        # FASE 2 — re-check EVERY record marker on this edge. The digest is
        # recomputed from the retained row when the resolver can supply it; a
        # mismatch is reported but never rewrites the class.
        marker_states = [
            verify_record_evidence(value, record_resolver)
            for value in evidence
            if record_marker(value) is not None
        ]
        if not marker_states:
            record_state = "not_record"
        elif "hash_mismatch" in marker_states:
            record_state = "hash_mismatch"
        elif "unverifiable" in marker_states:
            record_state = "unverifiable"
        else:
            record_state = "verified"
        records_by_state[record_state] += 1

        edges_by_class[ev_class] += 1
        record = {
            "id": str(_get(edge, "id", "") or ""),
            "source_id": str(_get(edge, "source_id", "") or ""),
            "target_id": str(_get(edge, "target_id", "") or ""),
            "relation_type": str(_get(edge, "relation_type", "") or ""),
            "origin": origin,
            "candidate_id": cid,
            "evidence_class": ev_class,
            "classifier_rule": ev_rule,
            "evidence_count": len(evidence),
            "source_text_available": source_text is not None,
            "evidence_match": evidence_match,
            "evidence_in_source": (
                None if evidence_match is None else evidence_match != "none"
            ),
            "record_verification": record_state,
            "record_markers": len(marker_states),
        }
        edge_details.append(record)
        if record_state != "not_record":
            record_details.append(record)
        incident.setdefault(record["source_id"], []).append(record)
        incident.setdefault(record["target_id"], []).append(record)

    # ── nodes: own level, and the incident-edge level kept separate ─────────
    node_details_by_id: Dict[str, Dict[str, Any]] = {}
    for node in nodes:
        nid = _node_ident(node)
        own = node_has_provenance(node)
        inc = incident.get(nid) or []
        inc_extracted = sum(1 for e in inc
                            if e["evidence_class"] == EXTRACTED)
        inc_generated = sum(1 for e in inc
                            if e["evidence_class"] == GENERATED)
        if own:
            level = LEVEL_OWN
        elif inc_extracted:
            level = LEVEL_VIA_EXTRACTED_EDGE
        elif inc_generated:
            level = LEVEL_VIA_GENERATED_EDGE
        else:
            level = LEVEL_NONE
        nodes_by_level[level] += 1
        detail = {
            "id": nid,
            "label": _node_label(node),
            "verified": bool(_get(node, "verified", False)),
            "own_provenance": own,
            "documentary_provenance": node_has_documentary_provenance(node),
            "admission_stamp": str(_get(node, "source", "") or ""),
            "level": level,
            "incident_extracted_edges": inc_extracted,
            "incident_generated_edges": inc_generated,
        }
        node_details.append(detail)
        node_details_by_id[nid] = detail

    # ── candidates: evidence class per lifecycle state ──────────────────────
    candidate_items: List[Any] = []
    if candidates is not None:
        try:
            candidate_items = list(candidates.all())
        except Exception:
            candidate_items = []

    # A casefolded index of every node NAME (label + aliases). A validated
    # declaration becomes a relation only when BOTH endpoints already exist as
    # nodes, so this index is what makes "the endpoint is not a node" a
    # provable statement instead of an approximation (FASE E / P5).
    node_name_index: set = set()
    for node in nodes:
        node_name_index.update(_node_names(node))

    candidates_by_state: Dict[str, int] = {}
    candidates_by_class: Dict[str, int] = {EXTRACTED: 0, GENERATED: 0, ABSENT: 0}
    validated_by_class: Dict[str, int] = {EXTRACTED: 0, GENERATED: 0, ABSENT: 0}
    candidate_details: List[Dict[str, Any]] = []
    for candidate in candidate_items:
        state = str(_get(candidate, "state", "") or "")
        ev = _get(candidate, "evidence") or []
        if isinstance(ev, str):
            ev = [ev]
        cls, rule = classify_evidence(ev)
        candidates_by_state[state] = candidates_by_state.get(state, 0) + 1
        candidates_by_class[cls] = candidates_by_class.get(cls, 0) + 1
        if state == "validated":
            validated_by_class[cls] += 1
        subject = str(_get(candidate, "subject", "") or "")
        predicate = str(_get(candidate, "predicate", "") or "")
        obj = str(_get(candidate, "object", "") or "")
        source_hits = _int_field(candidate, "source_hits", 1)
        access_count = _int_field(candidate, "access_count", 1)
        independent_sources = _int_field(candidate, "independent_sources", 1)
        subject_key = subject.strip().casefold()
        object_key = obj.strip().casefold()
        # D9 — a duplicate is a RE-OBSERVATION, not corroboration. `source_hits`
        # counts repeats of the same declaration; independent agreement is
        # `independent_sources`. Only a >1 independent count is corroboration.
        duplicate_class = ""
        if source_hits > 1:
            duplicate_class = (
                DUPLICATE_CORROBORATED if independent_sources > 1
                else DUPLICATE_REPEATED
            )
        candidate_details.append({
            "id": str(_get(candidate, "id", "") or ""),
            "state": state,
            "state_reason": str(_get(candidate, "state_reason", "") or ""),
            "evidence_class": cls,
            "classifier_rule": rule,
            "subject": subject,
            "predicate": predicate,
            "object": obj,
            "source_hits": source_hits,
            "access_count": access_count,
            "independent_sources": independent_sources,
            "subject_in_graph": bool(subject_key) and subject_key in node_name_index,
            "object_in_graph": bool(object_key) and object_key in node_name_index,
            "duplicate_class": duplicate_class,
        })

    # ── per document ───────────────────────────────────────────────────────
    documents: Dict[str, Dict[str, Any]] = {}

    def _doc(origin: str) -> Dict[str, Any]:
        key = origin or "(nessuna origine)"
        row = documents.get(key)
        if row is None:
            # Resolve origins that only ever appear on NODES too, so a document
            # with retained text is not reported as unverifiable merely because
            # it produced no edge.
            if origin and source_resolver is not None and origin not in source_cache:
                try:
                    source_cache[origin] = source_resolver(origin)
                except Exception:
                    source_cache[origin] = None
            if origin and source_cache.get(origin) is not None \
                    and origin not in source_norm_cache:
                source_norm_cache[origin] = _normalized_text(source_cache[origin])
            row = {
                "origin": key,
                "source_text_available": bool(
                    origin and source_cache.get(origin) is not None
                ),
                "nodes": 0,
                "nodes_own_provenance": 0,
                "nodes_without_own_provenance": 0,
                "edges": 0,
                "edges_extracted": 0,
                "edges_generated": 0,
                "edges_absent": 0,
                "edges_no_rule": 0,
                "edges_source_record": 0,
            }
            documents[key] = row
        return row

    for detail in node_details:
        row = _doc(detail["admission_stamp"])
        row["nodes"] += 1
        if detail["own_provenance"]:
            row["nodes_own_provenance"] += 1
        else:
            row["nodes_without_own_provenance"] += 1

    for record in edge_details:
        row = _doc(record["origin"])
        row["edges"] += 1
        row["edges_" + record["evidence_class"]] += 1
        if record["classifier_rule"] == RULE_SOURCE_RECORD:
            row["edges_source_record"] += 1

    # ── derived aggregates (all are sums of the classes above) ─────────────
    edges_consolidated = len(edges) - edges_by_class[NO_RULE]
    # FASE D — record-backed relations. A record is a distinct EVIDENCE FORM
    # inside the ``extracted`` class (a source reference, not prose), so it is
    # counted here and never added to any other class.
    edges_source_record = sum(
        1 for record in edge_details
        if record["classifier_rule"] == RULE_SOURCE_RECORD
    )
    candidates_source_record = sum(
        1 for detail in candidate_details
        if detail["classifier_rule"] == RULE_SOURCE_RECORD
    )
    # FASE 2 — the partition of record-bearing edges. ``present`` is not
    # ``edges_source_record`` in general: an edge can carry a marker and still be
    # classified ``generated`` if a template matches its evidence, so the two
    # numbers are published separately and never assumed equal.
    records_present = len(record_details)
    records_block = {
        "rule": RULE_SOURCE_RECORD,
        "states": list(RECORD_VERIFICATION_STATES),
        "reading": (
            "a record marker is re-checked against the retained row: the digest "
            "is recomputed and compared. A hash mismatch or an unretrievable row "
            "never changes the evidence class, it only says whether the file "
            "still agrees with the marker"
        ),
        "present": records_present,
        "by_state": dict(records_by_state),
        "verified": records_by_state["verified"],
        "unverifiable": records_by_state["unverifiable"],
        "hash_mismatch": records_by_state["hash_mismatch"],
        "identity_present_equals_states": (
            records_present
            == records_by_state["verified"]
            + records_by_state["unverifiable"]
            + records_by_state["hash_mismatch"]
        ),
        "details": record_details,
    }
    nodes_with_own = nodes_by_level[LEVEL_OWN]
    nodes_with_real_evidence = (
        nodes_by_level[LEVEL_OWN] + nodes_by_level[LEVEL_VIA_EXTRACTED_EDGE]
    )

    validated_ids = {
        detail["id"] for detail in candidate_details
        if detail["state"] == "validated"
    }
    candidate_by_id = {detail["id"]: detail for detail in candidate_details}

    # P5 — a validated DECLARATION that produced no edge. The reason is proven
    # from the graph (which endpoint is absent); the evidence class is the same
    # classification every other surface consumes. A relation is materialised
    # only when BOTH endpoints exist, so a high "validated" count never implies
    # a high relation count and the difference is explained, not hidden.
    without_ids = sorted(
        detail["id"] for detail in candidate_details
        if detail["state"] == "validated" and detail["id"] not in rule_candidate_ids
    )
    without_by_class: Dict[str, int] = {}
    without_by_reason: Dict[str, int] = {
        LINKAGE_REASON_SUBJECT_ABSENT: 0,
        LINKAGE_REASON_OBJECT_ABSENT: 0,
        LINKAGE_REASON_ENDPOINTS_PRESENT: 0,
    }
    for cid in without_ids:
        detail = candidate_by_id.get(cid) or {}
        cls = detail.get("evidence_class", ABSENT)
        without_by_class[cls] = without_by_class.get(cls, 0) + 1
        if not detail.get("subject_in_graph"):
            without_by_reason[LINKAGE_REASON_SUBJECT_ABSENT] += 1
        elif not detail.get("object_in_graph"):
            without_by_reason[LINKAGE_REASON_OBJECT_ABSENT] += 1
        else:
            without_by_reason[LINKAGE_REASON_ENDPOINTS_PRESENT] += 1

    # An edge whose rule references a candidate that is no longer validated: the
    # provable classification is the candidate's CURRENT state (the edge survived
    # a state change). A candidate absent from the store is named explicitly.
    orphan_records = [
        record for record in edge_details
        if record["candidate_id"] and record["candidate_id"] not in validated_ids
    ]
    orphan_by_state: Dict[str, int] = {}
    orphan_by_reason: Dict[str, int] = {}
    for record in orphan_records:
        detail = candidate_by_id.get(record["candidate_id"])
        state = detail["state"] if detail else "missing_from_store"
        orphan_by_state[state] = orphan_by_state.get(state, 0) + 1
        reason = _orphan_reason_class(detail)
        orphan_by_reason[reason] = orphan_by_reason.get(reason, 0) + 1
    orphan_candidate_ids = sorted({r["candidate_id"] for r in orphan_records})

    # Every edge now names the state of the candidate its rule references, so the
    # linkage is inspectable per edge and not only in aggregate.
    for record in edge_details:
        cid = record["candidate_id"]
        if not cid:
            record["candidate_state"] = ""
        else:
            detail = candidate_by_id.get(cid)
            record["candidate_state"] = detail["state"] if detail else "missing_from_store"

    edges_referencing_nonvalidated = len(orphan_records)
    validated_candidates_consolidated = sum(
        1 for cid in rule_candidate_ids if cid in validated_ids
    )
    linkage = {
        "edge_rule_ids_distinct": len(rule_candidate_ids),
        "edges_referencing_nonvalidated_candidates": edges_referencing_nonvalidated,
        "edges_referencing_nonvalidated_candidates_by_state": dict(
            sorted(orphan_by_state.items())
        ),
        "edges_referencing_nonvalidated_candidates_by_reason": dict(
            sorted(orphan_by_reason.items())
        ),
        "edges_referencing_nonvalidated_candidate_ids": orphan_candidate_ids,
        "validated_candidates_consolidated": validated_candidates_consolidated,
        "validated_without_consolidated_relation": max(
            0, len(validated_ids) - validated_candidates_consolidated
        ),
        "validated_without_consolidated_relation_ids": without_ids,
        "validated_without_consolidated_relation_by_evidence_class": dict(
            sorted(without_by_class.items())
        ),
        "validated_without_consolidated_relation_by_reason": dict(
            sorted(without_by_reason.items())
        ),
        "subject_in_graph_total": sum(
            1 for detail in candidate_details if detail["subject_in_graph"]
        ),
        "object_in_graph_total": sum(
            1 for detail in candidate_details if detail["object_in_graph"]
        ),
        "reading": LINKAGE_READING,
    }

    # ── D9 — duplicates: re-observation, not corroboration (FASE E) ─────────
    # ``source_hits > 1`` means the same declaration was seen again. Two
    # observations of one source are still ONE source, so a re-observation is
    # never presented as independent agreement (that is ``independent_sources``),
    # and the two classes are never summed into one "duplicates = quality" total.
    duplicate_details = [d for d in candidate_details if d["duplicate_class"]]
    duplicates_by_class: Dict[str, int] = {
        DUPLICATE_REPEATED: 0,
        DUPLICATE_CORROBORATED: 0,
    }
    duplicates_by_state: Dict[str, int] = {}
    for detail in duplicate_details:
        duplicates_by_class[detail["duplicate_class"]] += 1
        state = detail["state"] or "(senza stato)"
        duplicates_by_state[state] = duplicates_by_state.get(state, 0) + 1
    duplicates_block = {
        "rule": DUPLICATE_RULE,
        "predicate": "source_hits > 1",
        "reading": DUPLICATE_READING,
        "total": len(duplicate_details),
        "by_class": duplicates_by_class,
        "by_state": dict(sorted(duplicates_by_state.items())),
        "repeated_same_source": duplicates_by_class[DUPLICATE_REPEATED],
        "corroborated_multiple_sources": duplicates_by_class[DUPLICATE_CORROBORATED],
        "max_source_hits": max(
            (detail["source_hits"] for detail in duplicate_details), default=0
        ),
        "identity_total_equals_by_class": (
            sum(duplicates_by_class.values()) == len(duplicate_details)
        ),
    }

    # ── positive verification against retained source text (FASE B) ────────
    # ``source_cache`` is filled for every distinct edge origin, so these
    # counters are exact: an edge is "checked" only when text was returned.
    resolved_origins = sorted(
        origin for origin, text in source_cache.items() if origin and text is not None
    )
    unresolved_origins = sorted(
        origin for origin, text in source_cache.items() if origin and text is None
    )
    edges_checked = [r for r in edge_details if r["source_text_available"]]
    edges_exact = [r for r in edges_checked if r["evidence_match"] == "exact"]
    edges_normalized = [
        r for r in edges_checked if r["evidence_match"] == "normalized"
    ]
    extracted_checked = [
        r for r in edges_checked if r["evidence_class"] == EXTRACTED
    ]
    extracted_exact = [
        r for r in extracted_checked if r["evidence_match"] == "exact"
    ]
    extracted_normalized = [
        r for r in extracted_checked if r["evidence_match"] == "normalized"
    ]
    extracted_unverifiable = [
        r for r in edge_details
        if r["evidence_class"] == EXTRACTED and not r["source_text_available"]
    ]
    generated_checked = [
        r for r in edges_checked if r["evidence_class"] == GENERATED
    ]
    generated_in_source = [
        r for r in generated_checked if r["evidence_in_source"] is True
    ]
    source_comparison_available = bool(resolved_origins)

    # ── producer reconciliation: admission ≠ acquisition (FASE D) ───────────
    # The same producer contributes to two DISJOINT populations and only one of
    # them is the "acquired" axis. On the measured canonical the CLE admitted
    # 29 nodes but only 9 carry recorded provenance, so a report showing 29 and
    # a panel showing 9 were both true and neither explained the other. Every
    # producer is therefore published with both numbers plus the residue.
    producers: Dict[str, Dict[str, Any]] = {}
    for detail in node_details:
        key = admission_producer(detail["admission_stamp"])
        row = producers.get(key)
        if row is None:
            row = {
                "producer": key,
                "nodes_admitted": 0,
                "nodes_with_recorded_provenance": 0,
                "nodes_admitted_without_recorded_provenance": 0,
                "nodes_verified": 0,
                "admission_rule": RULE_ADMISSION,
                "acquisition_rule": RULE_ACQUISITION,
            }
            producers[key] = row
        row["nodes_admitted"] += 1
        if detail["own_provenance"]:
            row["nodes_with_recorded_provenance"] += 1
        else:
            row["nodes_admitted_without_recorded_provenance"] += 1
        if detail["verified"]:
            row["nodes_verified"] += 1

    producer_rows = sorted(
        producers.values(),
        key=lambda r: (-r["nodes_admitted"], r["producer"]),
    )
    producers_block = {
        "rule_admission": RULE_ADMISSION,
        "rule_acquisition": RULE_ACQUISITION,
        "reading": PRODUCER_READING,
        "by_producer": producer_rows,
        "nodes_admitted": sum(r["nodes_admitted"] for r in producer_rows),
        "nodes_with_recorded_provenance": sum(
            r["nodes_with_recorded_provenance"] for r in producer_rows
        ),
        "nodes_admitted_without_recorded_provenance": sum(
            r["nodes_admitted_without_recorded_provenance"] for r in producer_rows
        ),
        # Structural identities over the SAME node population. They hold by
        # construction and are published so a consumer can check them instead
        # of trusting the totals.
        "identity_admitted_equals_nodes": (
            sum(r["nodes_admitted"] for r in producer_rows) == len(nodes)
        ),
        "identity_with_plus_without_equals_admitted": all(
            r["nodes_with_recorded_provenance"]
            + r["nodes_admitted_without_recorded_provenance"]
            == r["nodes_admitted"]
            for r in producer_rows
        ),
        "identity_without_equals_nodes_signal": (
            sum(r["nodes_admitted_without_recorded_provenance"]
                for r in producer_rows)
            == (len(nodes) - nodes_by_level[LEVEL_OWN])
        ),
    }

    return {
        "schema": SCHEMA,
        "verification": {
            "source_comparison_available": source_comparison_available,
            "retained_sources": len(resolved_origins),
            "origins_unresolved": len(unresolved_origins),
            "edges_checked_against_source": len(edges_checked),
            "edges_verified_exact": len(edges_exact),
            "edges_verified_normalized": len(edges_normalized),
            "edges_verified_against_source": (
                len(edges_exact) + len(edges_normalized)
            ),
            "extracted_checked": len(extracted_checked),
            "extracted_verified_exact": len(extracted_exact),
            "extracted_verified_normalized": len(extracted_normalized),
            "extracted_unverifiable": len(extracted_unverifiable),
            "generated_checked": len(generated_checked),
            # Must be 0: a generated sentence occurring in the source would
            # mean the classifier flagged real extracted text as synthetic.
            # Published, never hidden, so a contradiction is visible.
            "generated_found_in_source": len(generated_in_source),
            "normalization": NORMALIZATION_NOTE,
            "reason": (
                "source text retained for "
                f"{len(resolved_origins)} origin(s) and supplied by the caller; "
                f"{len(edges_checked)} edge(s) with evidence checked against it "
                f"({len(edges_exact)} exact, {len(edges_normalized)} after the "
                "declared normalization)"
                if source_comparison_available
                else "the retained source text is not available for the persisted "
                     "corpus, so extraction cannot be positively certified"
            ),
            "extracted_class_means": (
                "no DescriptionGenerator template matched; NOT a proof of "
                "extraction (the quote-derived variant '<label> è <complement>.' "
                "is indistinguishable once persisted)"
            ),
            "never_admits_knowledge": True,
        },
        "kg": {
            "nodes": len(nodes),
            "edges": len(edges),
            "nodes_by_level": dict(nodes_by_level),
            "nodes_by_level_sum": sum(nodes_by_level.values()),
            "edges_by_class": dict(edges_by_class),
            "edges_by_class_sum": sum(edges_by_class.values()),
            "edges_consolidated": edges_consolidated,
            "edges_no_rule": edges_by_class[NO_RULE],
            "edges_extracted": edges_by_class[EXTRACTED],
            "edges_generated": edges_by_class[GENERATED],
            "edges_absent": edges_by_class[ABSENT],
            "edges_source_record": edges_source_record,
            "nodes_with_own_provenance": nodes_with_own,
            "nodes_with_real_evidence": nodes_with_real_evidence,
            "nodes_signal": nodes_by_level[LEVEL_VIA_EXTRACTED_EDGE]
                            + nodes_by_level[LEVEL_VIA_GENERATED_EDGE]
                            + nodes_by_level[LEVEL_NONE],
        },
        "candidates": {
            "total": len(candidate_items),
            "by_state": dict(sorted(candidates_by_state.items())),
            "by_evidence_class": dict(candidates_by_class),
            "validated_by_evidence_class": dict(validated_by_class),
            "source_record": candidates_source_record,
        },
        "linkage": linkage,
        "records": records_block,
        "duplicates": duplicates_block,
        "producers": producers_block,
        "documents": sorted(documents.values(), key=lambda r: (-r["edges"], r["origin"])),
        "nodes": node_details,
        "edges": edge_details,
        "candidates_detail": candidate_details,
    }


def summary(
    knowledge_graph: Any,
    candidates: Any = None,
    source_resolver: Optional[Callable[[str], Optional[str]]] = None,
    record_resolver: Optional[Callable[[str, int], Optional[str]]] = None,
) -> Dict[str, Any]:
    """Counts-only view of :func:`census` (no per-item detail).

    This is what ``KnowledgeQueryService.aggregate()`` publishes: consumers get
    the numbers and the declared rule, never a second implementation.
    """
    full = census(
        knowledge_graph,
        candidates,
        source_resolver=source_resolver,
        record_resolver=record_resolver,
    )
    records = dict(full["records"])
    records.pop("details", None)
    return {
        "schema": full["schema"],
        "verification": full["verification"],
        "kg": full["kg"],
        "candidates": full["candidates"],
        "linkage": full["linkage"],
        "records": records,
        "duplicates": full["duplicates"],
        "producers": full["producers"],
        "documents": full["documents"],
    }
