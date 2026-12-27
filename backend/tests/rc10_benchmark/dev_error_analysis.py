"""RC-10 FASE 1.0 — DEV-only error analysis (diagnostic, NOT collected by pytest).

Explains, for the **dev** split only, why an expected fact did not become a KG
edge.  This is the instrument that orders the FASE 1.1 schema work, so it must
never flatter the numbers.

Hard rules baked in here
------------------------
* **R2 (hidden discipline)**: this module filters ``split == "dev"`` *before*
  anything is measured and re-asserts it in every render path.  It never
  iterates the hidden split, never prints it, never stores it.
* It does not modify the benchmark, the manifest or the run digest.  It only
  reads the frozen corpus/ontology and a ``state.json`` produced by
  ``run_node.run(..., keep=True)``.
* A cause is assigned from **measured evidence** (producer output, candidate
  store, graph), never guessed from the sentence.  Sentence features are
  measured too, and reported next to the cause — never used to *decide* a cause
  they cannot prove.

Cause ladder (exclusive, first match wins)
------------------------------------------
1. ``direction_only``                 expected pair present, reversed
2. ``discarded_downstream``           candidate exists, not in the KG
3. ``dropped_by_acquisition_gate``    producer emitted it, a downstream gate
                                      refused it before the candidate store
                                      (measured by replaying the real gate
                                      chain, with the real source context)
4. ``extracted_no_candidate``         gate accepted it, store has no candidate
5. ``wrong_entity_boundary``          an emitted span overlaps the label by
                                      containment (too narrow or too wide)
6. ``coreference_or_implicit_subject`` subject absent from the text *and* an
                                      anaphora marker is present
7. ``subject_absent_from_text``       the GT subject never occurs in the text
                                      (GT canonicalisation/lemma gap, not a
                                      span error: ``italiano`` → ``Italia``)
8. ``object_absent_from_text``        same, for the GT object
9. ``negation_or_numeric_entity``     the sentence carries a negation, or a
                                      digit is part of the expected
                                      subject/object (an incidental date
                                      elsewhere in the sentence does not
                                      block the pair, so it is not a cause)
10. ``fact_in_complex_sentence``      >= 2 clause markers
11. ``no_applicable_schema``          nothing was emitted for the pair
12. ``schema_missed_pair``            relations were emitted, the pair was not

``no_applicable_schema`` carries a measured sub-split:
``predicate_class_missing_from_system`` (the GT *class* has no system predicate
at all — this caps M3, never M1) versus ``frame_missing`` (the class exists,
the sentence frame is not implemented).  Keeping it as a sub-split rather than
a separate cause is deliberate: for M1 the predicate label is ignored, so what
blocks the fact is the missing frame, not the vocabulary name.

Denominators (decided, published)
---------------------------------
* funnel   → distinct DEV GT **pairs** (what M1 measures: 244)
* causes   → DEV **unit facts** (129, one sentence each, so attribution is
  per-sentence)
* structured CSV rows (136 dev) are a **separate axis**: their dominant cause
  is "no structured path", which is FASE 2 work, not an extractor schema gap.

Usage
-----
    ./.venv/bin/python3 -m tests.rc10_benchmark.dev_error_analysis \
        --node /path/to/kept/node/state.json [--json out.json]
"""

from __future__ import annotations

import argparse
import json
import re
import unicodedata
from collections import Counter, defaultdict
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from tests.rc10_benchmark import benchmark as _bench
from tests.rc10_benchmark import ontology as _ont

# ── text normalisation ────────────────────────────────────────────────────

_APOSTROPHES = "'\u2019\u02bc`"


def _strip_accents(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(c)
    )


def _tokens(text: str) -> List[str]:
    """Lowercase content-free token list.

    Apostrophes become spaces on purpose: ``L'acqua`` must yield ``acqua``.
    Treating the elided form as a single token is what made a first version of
    this probe report 31 phantom "wrong entity boundary" cases.
    """
    t = _strip_accents(text.casefold())
    for ch in _APOSTROPHES:
        t = t.replace(ch, " ")
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return [x for x in t.split() if x]


_ARTICLES = {
    "il", "lo", "la", "i", "gli", "le", "l", "un", "uno", "una",
    "the", "a", "an",
}
_PREPOSITIONS = {
    "di", "del", "dello", "della", "dei", "degli", "delle",
    "da", "dal", "dallo", "dalla", "dai", "dagli", "dalle",
    "in", "nel", "nello", "nella", "nei", "negli", "nelle",
    "a", "al", "allo", "alla", "ai", "agli", "alle",
    "su", "sul", "sullo", "sulla", "sui", "sugli", "sulle",
    "con", "col", "coi", "per", "tra", "fra",
    "of", "to", "on", "at", "in", "with", "by",
}
_CONJUNCTIONS = {"e", "ed", "o", "od", "and", "or"}
_STOP = _ARTICLES | _PREPOSITIONS | _CONJUNCTIONS


def _content_tokens(text: str) -> List[str]:
    return [x for x in _tokens(text) if x not in _STOP]


def label_present(label: str, text: str) -> bool:
    """True when every content token of ``label`` occurs in ``text``."""
    want = _content_tokens(label)
    have = set(_tokens(text))
    return bool(want) and all(t in have for t in want)


def _pair(subject: str, obj: str) -> Tuple[str, str]:
    return (
        _ont.normalize_label_loose(subject),
        _ont.normalize_label_loose(obj),
    )


# ── sentence features (measured, never used to decide alone) ──────────────

_NEGATION_RE = re.compile(
    r"\b(non|mai|nessun[oa]?|neppure|nemmeno|senza|n[eé])\b", re.IGNORECASE
)
_CONDITIONAL_RE = re.compile(
    r"\b(se|qualora|purch[eé]|ove|sebbene|benche|bench[eé])\b", re.IGNORECASE
)
_NUMBER_RE = re.compile(r"\d")
_CLAUSE_MARKERS = (
    ",", ";", " ma ", " per[oò] ", " mentre ", " perch[eé] ", " poich[eé] ",
    " sebbene ", " quando ", " bench[eé] ", " tuttavia ", " invece ",
)
_PRONOUN_RE = re.compile(
    r"\b(esso|essa|essi|esse|egli|ella|loro|lui|lei|questo|questa|questi|"
    r"queste|quello|quella|ci[oò]|ne|vi|gli)\b",
    re.IGNORECASE,
)


def sentence_features(text: str) -> Dict[str, Any]:
    lowered = text.casefold()
    markers = [m for m in _CLAUSE_MARKERS if m in lowered]
    return {
        "has_negation": bool(_NEGATION_RE.search(text)),
        "has_conditional": bool(_CONDITIONAL_RE.search(text)),
        "has_number_or_date": bool(_NUMBER_RE.search(text)),
        "has_pronoun": bool(_PRONOUN_RE.search(text)),
        "clause_markers": markers,
        "is_complex": len(markers) >= 2,
    }


def blocking_negation(text: str, subject: str, obj: str) -> bool:
    """A negation marker blocks the pair only when it is *outside* the labels.

    ``Il quality matrix classifica i test non verdi`` — the GT object is
    ``test non verdi``: the sentence is affirmative and ``non`` belongs to the
    label.  ``Il pinguino non vola`` — the marker is in the predicate and does
    block.  Counting markers instead of testing presence is what distinguishes
    them.
    """
    total = len(_NEGATION_RE.findall(text))
    inside = len(_NEGATION_RE.findall(subject)) + len(_NEGATION_RE.findall(obj))
    return total > inside


# ── graph / store access ──────────────────────────────────────────────────

def _load_state(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def kg_index(state: Dict[str, Any]) -> Tuple[Dict[str, str], List[Dict[str, Any]]]:
    """``({node_id: label}, edges)``.

    The persisted graph is a **list** of nodes and edges use ``source_id`` /
    ``target_id`` — not ``{id: …}`` plus ``source`` / ``target``.  Reading it
    the other way is what produced a first-pass ``in_kg = 0`` that contradicted
    the benchmark's dev M1 = 13/244.
    """
    graph = state.get("knowledge_graph") or {}
    nodes = graph.get("nodes") or []
    labels: Dict[str, str] = {}
    if isinstance(nodes, dict):
        items: Iterable[Any] = nodes.values()
    else:
        items = nodes
    for node in items:
        if not isinstance(node, dict):
            continue
        nid = str(node.get("id") or "")
        label = node.get("label") or node.get("name") or ""
        if nid:
            labels[nid] = label
    edges = [e for e in (graph.get("edges") or []) if isinstance(e, dict)]
    return labels, edges


def kg_pairs(state: Dict[str, Any]) -> Tuple[Set[Tuple[str, str]], Set[Tuple[str, str]]]:
    """(exact pairs, reversed pairs) present as KG edges."""
    labels, edges = kg_index(state)
    exact: Set[Tuple[str, str]] = set()
    for edge in edges:
        src = labels.get(str(edge.get("source_id") or ""), "")
        dst = labels.get(str(edge.get("target_id") or ""), "")
        if src and dst:
            exact.add(_pair(src, dst))
    return exact, {(b, a) for (a, b) in exact}


def candidate_pairs(state: Dict[str, Any]) -> Dict[Tuple[str, str], List[Dict[str, Any]]]:
    store = state.get("candidate_knowledge") or {}
    out: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
    for cand in store.get("candidates") or []:
        if not isinstance(cand, dict):
            continue
        subj, obj = cand.get("subject"), cand.get("object")
        if not subj or not obj:
            continue
        out[_pair(subj, obj)].append(cand)
    return dict(out)


# ── measurement ───────────────────────────────────────────────────────────

def _dev_units() -> List[Any]:
    units = [u for u in _bench.load_units() if u.split == "dev"]
    assert all(u.split == "dev" for u in units), "R2: hidden unit leaked"
    return units


def _dev_structured() -> List[Any]:
    rows = [r for r in _bench.load_structured() if r.split == "dev"]
    assert all(r.split == "dev" for r in rows), "R2: hidden row leaked"
    return rows


_ORIGINS: Optional[Dict[str, str]] = None


def _origins() -> Dict[str, str]:
    """Declared origin per source kind, read from the frozen ingestion plan.

    Only the ``origin`` field is consumed.  The plan also materialises unit
    text lists; they are never read here (R2: hidden content is not inspected).
    """
    global _ORIGINS
    if _ORIGINS is None:
        from tests.rc10_benchmark import run_node as _rn

        _ORIGINS = {
            p["benchmark_kind"]: p["origin"]
            for p in _rn._source_plan()
        }
    return _ORIGINS


def _unit_context(unit: Any) -> str:
    """The context SourceContinuum passes to the KAE gate **since the FASE C
    remedy** (RC-10): the extracted unit text itself.

    Measured, not assumed: the concept validator counts label occurrences in
    the context string, so a context that does not contain the sentence refuses
    labels that the sentence supports.
    """
    return unit.text


def _region_context(unit: Any) -> str:
    """Counterfactual: the context passed to the gate **before** the FASE C
    remedy, i.e. ``f"{origin} [unit:{index}]"`` reduced to its content tokens.

    ``[unit:N]`` adds no content token, so the validator reaches the same
    decision with or without it.  Kept so every run can report what the old
    contract would have refused (reported as the counterfactual), instead of asking
    the reader to remember a number from an older report.
    """
    return _origins()[unit.source_kind]


def _extract(unit_text: str, source: str = "rc10-dev-probe"):
    from core.knowledge_extraction import extract_knowledge

    return extract_knowledge(unit_text, source=source)


def _gate_decision(subject: str, predicate: str, obj: str,
                   context: str) -> Tuple[bool, str]:
    """Replay the KAE pre-store gate chain for one emitted relation.

    ``submit_candidate`` returns ``None`` (silently, storing nothing and
    counting nothing) when ``RelationValidator.validate_triple`` refuses the
    triple.  Replaying it here is what turns an opaque "no candidate" into an
    attributed cause.
    """
    from core.relation_validator import RelationValidator

    ok, reason, _canonical = RelationValidator().validate_triple(
        subject, predicate, obj, context
    )
    return bool(ok), str(reason)


def _gate_reason_class(reason: str) -> str:
    """Coarse, stable bucket for a ``validate_triple`` refusal reason."""
    low = reason.casefold()
    if low.startswith("soggetto"):
        return "subject_refused"
    if low.startswith("oggetto"):
        return "object_refused"
    if "predicato" in low:
        return "predicate_refused"
    if "auto-referenza" in low:
        return "self_reference"
    return "other"




def _class_has_system_predicate(gt_predicate: str) -> bool:
    cls = _ont.gt_class(gt_predicate)
    return any(v == cls for v in _ont.SYSTEM_PREDICATE_CLASS.values())


def _span_overlap(label: str, emitted: Sequence[str]) -> Optional[str]:
    """An emitted subject/object that contains, or is contained by, ``label``."""
    want = _ont.normalize_label_loose(label)
    if not want:
        return None
    for candidate in emitted:
        got = _ont.normalize_label_loose(candidate)
        if not got or got == want:
            continue
        if want in got or got in want:
            return candidate
    return None


_GENITIVE_WORDS = (
    "di", "del", "dello", "della", "dei", "degli", "delle", "d'", "d\u2019",
)


def _boundary_kind(label: str, emitted: Sequence[str]) -> str:
    """Classify *how* an emitted span misses ``label``.

    ``genitive_overcapture`` is the actionable class: the producer swallowed a
    ``di``-complement (``capoluogo della Lombardia``, ``vetta più alta delle
    Alpi``).  It is fixed by a dedicated frame (``capital_of`` / ``part_of``),
    not by widening the copula rule.
    """
    want = _ont.normalize_label_loose(label)
    if not want:
        return "other_overlap"
    for candidate in emitted:
        got = _ont.normalize_label_loose(candidate)
        if not got or got == want:
            continue
        if want in got:
            head = got.split(want, 1)[0].rstrip()
            last = head.rsplit(" ", 1)[-1] if head else ""
            if last in _GENITIVE_WORDS or last.endswith("'"):
                return "genitive_overcapture"
            return "overcapture_other"
        if got in want:
            return "undercapture"
    return "other_overlap"


def analyse(node_path: str, context_contract: str = "current") -> Dict[str, Any]:
    """Diagnose a kept node.

    ``context_contract`` selects which context the gate replay attributes a
    refusal to: ``current`` is what the pipeline passes today (the extracted
    unit text since the FASE C remedy), ``legacy`` is the pre-remedy region
    label.  The other contract is always reported as a counterfactual, so a
    "before" node and an "after" node are both diagnosed against the contract
    that produced them instead of against whichever one happens to be newest.
    """
    assert context_contract in ("current", "legacy"), context_contract
    state = _load_state(node_path)
    in_kg, reversed_kg = kg_pairs(state)
    cands = candidate_pairs(state)

    dev_pairs: Set[Tuple[str, str]] = set()
    for unit in _dev_units():
        for (s, _p, o) in unit.facts:
            dev_pairs.add(_pair(s, o))
    structured_pairs: Set[Tuple[str, str]] = set()
    for row in _dev_structured():
        structured_pairs.add(_pair(row.subject, row.object))
    unit_pairs = dev_pairs
    union_pairs = unit_pairs | structured_pairs
    assert isinstance(structured_pairs, set)

    # ── funnel over distinct DEV GT pairs ────────────────────────────────
    extracted_pairs: Set[Tuple[str, str]] = set()
    gate_ok_pairs: Set[Tuple[str, str]] = set()
    gate_ok_pairs_counterfactual: Set[Tuple[str, str]] = set()
    emitted_by_unit: Dict[str, List[Tuple[str, str]]] = {}
    emitted_spans: Dict[str, List[str]] = {}
    emitted_triples: Dict[str, List[List[str]]] = {}
    blocked_by_unit: Dict[str, Dict[Tuple[str, str], str]] = {}
    unit_relation_counts: Dict[str, int] = {}
    predicate_counts: Counter = Counter()
    gate_reasons: Counter = Counter()
    context_mismatches = 0

    dev_units = _dev_units()
    for unit in dev_units:
        result = _extract(unit.text, source=f"{unit.source_kind}:"
                          f"{_origins()[unit.source_kind]}")
        if context_contract == "legacy":
            context = _region_context(unit)
            counterfactual_context = _unit_context(unit)
        else:
            context = _unit_context(unit)
            counterfactual_context = _region_context(unit)
        pairs: List[Tuple[str, str]] = []
        spans: List[str] = []
        blocked: Dict[Tuple[str, str], str] = {}
        for rel in result.relations:
            p = _pair(rel.subject, rel.object)
            pairs.append(p)
            extracted_pairs.add(p)
            spans.extend([rel.subject, rel.object])
            predicate_counts[rel.predicate] += 1
            ok, reason = _gate_decision(rel.subject, rel.predicate, rel.object,
                                        context)
            ok_counterfactual, _ = _gate_decision(
                rel.subject, rel.predicate, rel.object, counterfactual_context)
            if ok != ok_counterfactual:
                context_mismatches += 1
            if ok_counterfactual:
                gate_ok_pairs_counterfactual.add(p)
            if ok:
                gate_ok_pairs.add(p)
                blocked.pop(p, None)
            else:
                gate_reasons[_gate_reason_class(reason)] += 1
                blocked.setdefault(p, reason)
        emitted_by_unit[unit.unit_id] = pairs
        emitted_spans[unit.unit_id] = spans
        emitted_triples[unit.unit_id] = [
            [r.subject, r.predicate, r.object] for r in result.relations
        ]
        blocked_by_unit[unit.unit_id] = blocked
        unit_relation_counts[unit.unit_id] = len(result.relations)

    in_candidate = {p for p in union_pairs if p in cands}
    validated = {
        p for p in union_pairs
        if any(c.get("state") == "validated" for c in cands.get(p, []))
    }
    in_kg_union = {p for p in union_pairs if p in in_kg}

    funnel = {
        "denominator": "distinct DEV GT pairs (unit + structured)",
        "expected_pairs": len(union_pairs),
        "expected_unit_pairs": len(unit_pairs),
        "expected_structured_pairs": len(structured_pairs),
        "extracted_by_producer": len(extracted_pairs & union_pairs),
        "producer_emission_passed_gate": len(gate_ok_pairs & union_pairs),
        "producer_emission_passed_gate_counterfactual": len(
            gate_ok_pairs_counterfactual & union_pairs),
        "candidate_in_store": len(in_candidate),
        "validated": len(validated),
        "in_kg_m1": len(in_kg_union),
        "in_kg_m2_only": len(
            {p for p in union_pairs if p not in in_kg and (p[1], p[0]) in in_kg}
        ),
        "structured_pairs_in_kg": len(structured_pairs & in_kg),
        "structured_pairs_extracted": len(structured_pairs & extracted_pairs),
        "note": (
            "in_kg_m1 is measured on the persisted graph (list nodes, "
            "source_id/target_id). answerability is question-level, not "
            "pair-level: the benchmark has 75 free-form questions for 346 "
            "pairs, so a per-pair 'answerable' number would be invented."
        ),
    }

    # The store-side stages receive contributions from **every** source in the
    # node (all units, plus the CSV ingested as text), so the union funnel can
    # credit a unit GT pair to a non-unit emission.  The unit-only funnel is
    # the one the extractor analysis is accountable for; both are published.
    unit_in_candidate = {p for p in unit_pairs if p in cands}
    unit_in_kg = {p for p in unit_pairs if p in in_kg}
    funnel_unit = {
        "denominator": "distinct DEV GT pairs derived from units",
        "expected_pairs": len(unit_pairs),
        "extracted_by_producer": len(extracted_pairs & unit_pairs),
        "producer_emission_passed_gate": len(gate_ok_pairs & unit_pairs),
        "producer_emission_passed_gate_counterfactual": len(
            gate_ok_pairs_counterfactual & unit_pairs),
        "candidate_in_store": len(unit_in_candidate),
        "candidate_from_other_sources": len(unit_in_candidate - extracted_pairs),
        "in_kg_m1": len(unit_in_kg),
        "in_kg_from_other_sources": len(unit_in_kg - extracted_pairs),
    }

    # ── cause table over DEV unit facts ──────────────────────────────────
    causes: Counter = Counter()
    examples: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    features_by_cause: Dict[str, Counter] = defaultdict(Counter)
    class_gap: Counter = Counter()
    gate_block_class: Counter = Counter()
    boundary_kinds: Counter = Counter()
    for unit in dev_units:
        pairs = set(emitted_by_unit[unit.unit_id])
        spans = emitted_spans[unit.unit_id]
        blocked = blocked_by_unit[unit.unit_id]
        feats = sentence_features(unit.text)
        for (subject, predicate, obj) in unit.facts:
            expected = _pair(subject, obj)
            if expected in in_kg:
                causes["recovered_in_kg"] += 1
                continue
            reason: str
            if (expected[1], expected[0]) in in_kg or (expected[1], expected[0]) in pairs:
                reason = "direction_only"
            elif expected in cands:
                reason = "discarded_downstream"
            elif expected in pairs and expected in blocked:
                # The producer did emit it; a gate inside the acquisition
                # engine refused it before the candidate store.  This is a
                # real downstream discard (measured, not inferred).
                reason = "dropped_by_acquisition_gate"
            elif expected in pairs:
                reason = "extracted_no_candidate"
            elif _span_overlap(subject, spans) or _span_overlap(obj, spans):
                reason = "wrong_entity_boundary"
            elif not label_present(subject, unit.text):
                reason = (
                    "coreference_or_implicit_subject"
                    if feats["has_pronoun"]
                    else "subject_absent_from_text"
                )
            elif not label_present(obj, unit.text):
                reason = "object_absent_from_text"
            elif blocking_negation(unit.text, subject, obj) \
                    or _NUMBER_RE.search(subject) or _NUMBER_RE.search(obj):
                # An incidental date elsewhere in the sentence does not block
                # the pair: only a negation, or a digit inside the expected
                # entity, can.
                reason = "negation_or_numeric_entity"
            elif feats["is_complex"]:
                reason = "fact_in_complex_sentence"
            elif not pairs:
                reason = "no_applicable_schema"
            else:
                reason = "schema_missed_pair"

            causes[reason] += 1
            for key in ("has_negation", "has_conditional", "has_number_or_date",
                        "has_pronoun", "is_complex"):
                if feats[key]:
                    features_by_cause[reason][key] += 1
            if reason == "no_applicable_schema":
                gap = (
                    "predicate_class_missing_from_system"
                    if not _class_has_system_predicate(predicate)
                    else "frame_missing"
                )
                class_gap[gap] += 1
            if reason == "dropped_by_acquisition_gate":
                gate_block_class[_gate_reason_class(blocked[expected])] += 1
            if reason == "wrong_entity_boundary":
                kind = "other_overlap"
                for label in (subject, obj):
                    if _span_overlap(label, spans):
                        kind = _boundary_kind(label, spans)
                        break
                boundary_kinds[kind] += 1
            if reason == "discarded_downstream":
                states = sorted({str(c.get("state")) for c in cands.get(expected, [])})
                class_gap["downstream_state:" + ",".join(states)] += 1

            if len(examples[reason]) < 3:
                examples[reason].append({
                    "unit": unit.unit_id,
                    "text": unit.text,
                    "fact": [subject, predicate, obj],
                    "gt_class": _ont.gt_class(predicate),
                    "emitted": emitted_triples[unit.unit_id],
                    "features": feats,
                })

    ordered = sorted(causes.items(), key=lambda kv: (-kv[1], kv[0]))
    residual_pool = sum(v for k, v in causes.items() if k != "recovered_in_kg")
    return {
        "schema": "rc10.dev_error_analysis/3",
        "split": "dev",
        "funnel": funnel,
        "causes": [
            {"cause": c,
             "count": n,
             # Two honest denominators: the whole DEV unit axis (127 pairs)
             # and the residual pool (pairs that are expected and not in the
             # KG).  The old single column divided by the residual pool while
             # being named "share_of_unit_facts", which made a 98.5% / 168.8%
             # appear next to counts that were shares of 127.
             "share_of_unit_facts": round(n / max(1, len(unit_pairs)), 4),
             "share_of_residual_pool": round(n / max(1, residual_pool), 4)}
            for c, n in ordered
        ],
        "no_schema_sub_split": dict(sorted(class_gap.items())),
        "wrong_entity_boundary_kinds": dict(sorted(boundary_kinds.items())),
        "funnel_unit_axis": funnel_unit,
        "gate_axis": {
            "note": (
                "Replay of the real pre-store gate chain "
                "(RelationValidator.validate_triple) with the context the "
                "pipeline passes under the contract named in context_contract "
                "('current' = the extracted unit text since the FASE C "
                "remedy; 'legacy' = the pre-remedy region label).  The other "
                "contract is reported as counterfactual, so a 'before' node "
                "and an 'after' node are each diagnosed against the contract "
                "that actually produced them.  A refusal here stores no "
                "candidate and increments no counter, so it is invisible in "
                "every other surface."
            ),
            "context_contract": context_contract,
            "counterfactual_contract": (
                "legacy" if context_contract == "current" else "current"),
            "relations_emitted": sum(predicate_counts.values()),
            "refusals_by_reason": dict(sorted(gate_reasons.items())),
            "gt_facts_blocked": dict(sorted(gate_block_class.items())),
            "context_contract_mismatches": context_mismatches,
            "counterfactual": {
                "producer_emission_passed_gate": len(
                    gate_ok_pairs_counterfactual & union_pairs),
                "producer_emission_passed_gate_unit_axis": len(
                    gate_ok_pairs_counterfactual & unit_pairs),
            },
        },
        "features_by_cause": {k: dict(sorted(v.items())) for k, v in sorted(features_by_cause.items())},
        "examples": dict(sorted(examples.items())),
        "unit_coverage": {
            "dev_units": len(dev_units),
            "units_emitting_at_least_one_relation": sum(
                1 for v in unit_relation_counts.values() if v > 0
            ),
            "relation_count_distribution": dict(sorted(Counter(
                unit_relation_counts.values()).items())),
        },
        "emitted_predicates": dict(sorted(predicate_counts.items())),
        "structured_axis": {
            "dev_rows": len(_dev_structured()),
            "note": (
                "structured CSV is ingested through the text path on purpose "
                "(measures the current broken behaviour); its cause axis is "
                "'no structured path' and belongs to FASE 2, not to an "
                "extractor schema."
            ),
            "rows_in_candidate_store": sum(
                1 for r in _dev_structured() if _pair(r.subject, r.object) in cands
            ),
            "rows_in_kg": len(structured_pairs & in_kg),
        },
    }


def render(report: Dict[str, Any]) -> str:
    assert report["split"] == "dev", "R2: report must be dev-only"
    lines: List[str] = []
    add = lines.append
    add("RC-10 FASE 1.0 — DEV error analysis")
    add("=" * 46)
    f = report["funnel"]
    add("")
    add("Funnel over distinct DEV GT pairs (denominator = %d)" % f["expected_pairs"])
    add("  unit pairs %d | structured pairs %d" % (
        f["expected_unit_pairs"], f["expected_structured_pairs"]))
    for stage in ("extracted_by_producer", "producer_emission_passed_gate",
                  "candidate_in_store", "validated",
                  "in_kg_m1", "in_kg_m2_only"):
        add("  %-24s %5d" % (stage, f[stage]))
    add("")
    add("Funnel restricted to DEV unit pairs (the extractor's own axis)")
    fu = report["funnel_unit_axis"]
    add("  denominator %d" % fu["expected_pairs"])
    for stage in ("extracted_by_producer", "producer_emission_passed_gate",
                  "candidate_in_store", "in_kg_m1"):
        add("  %-36s %5d" % (stage, fu[stage]))
    add("  %-36s %5d" % ("candidate_from_other_sources",
                         fu["candidate_from_other_sources"]))
    add("  %-36s %5d" % ("in_kg_from_other_sources",
                         fu["in_kg_from_other_sources"]))
    add("")
    add("Cause table over DEV unit facts (ordered by expected yield)")
    add("  %-38s %6s %9s %10s" % ("cause", "count", "of 127", "of residual"))
    for row in report["causes"]:
        add("  %-38s %6d %8.1f%% %9.1f%%" % (
            row["cause"], row["count"], row["share_of_unit_facts"] * 100,
            row["share_of_residual_pool"] * 100))
    add("")
    add("no_applicable_schema sub-split (measured)")
    for key, value in report["no_schema_sub_split"].items():
        add("  %-40s %5d" % (key, value))
    add("")
    add("wrong_entity_boundary kinds (measured)")
    for key, value in report["wrong_entity_boundary_kinds"].items():
        add("  %-40s %5d" % (key, value))
    add("")
    add("Pre-store gate replay (RelationValidator.validate_triple, %s context)"
        % report["gate_axis"]["context_contract"])
    g = report["gate_axis"]
    add("  relations emitted %d | refusals %s" % (
        g["relations_emitted"],
        json.dumps(g["refusals_by_reason"], ensure_ascii=False)))
    add("  GT facts blocked by the gate: %s" % json.dumps(
        g["gt_facts_blocked"], ensure_ascii=False))
    add("  context-contract decision mismatches (unit text vs legacy region "
        "label): %d" % g["context_contract_mismatches"])
    add("  the %s context would admit %d union pairs / %d unit pairs" % (
        g["counterfactual_contract"],
        g["counterfactual"]["producer_emission_passed_gate"],
        g["counterfactual"]["producer_emission_passed_gate_unit_axis"]))
    add("")
    add("Emitted predicates: %s" % json.dumps(report["emitted_predicates"],
                                              ensure_ascii=False))
    add("Unit coverage: %d/%d units emitted >=1 relation, distribution %s" % (
        report["unit_coverage"]["units_emitting_at_least_one_relation"],
        report["unit_coverage"]["dev_units"],
        json.dumps(report["unit_coverage"]["relation_count_distribution"]),
    ))
    add("")
    add("Examples (up to 3 per cause, DEV only)")
    for cause, rows in report["examples"].items():
        add("  [%s]" % cause)
        for row in rows:
            fact = row["fact"]
            add("    %s | %s" % (row["unit"], row["text"]))
            add("      GT (%s, %s, %s) class=%s emitted=%s" % (
                fact[0], fact[1], fact[2], row["gt_class"],
                json.dumps(row["emitted"], ensure_ascii=False)))
    return "\n".join(lines)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", required=True, help="path to kept node state.json")
    parser.add_argument("--json", help="write the report as JSON here")
    parser.add_argument(
        "--context-contract", choices=("current", "legacy"), default="current",
        help="which gate context the replay attributes a refusal to: 'current' "
             "= the extracted unit text (FASE C onward), 'legacy' = the "
             "pre-remedy region label.  The other one is always reported as a "
             "counterfactual.")
    args = parser.parse_args(argv)

    report = analyse(args.node, context_contract=args.context_contract)
    text = render(report)
    print(text)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(report, fh, ensure_ascii=False, indent=1, sort_keys=True)
            fh.write("\n")
        print("\nreport: %s" % args.json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
