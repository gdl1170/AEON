"""RC-8 / FASE B — POSITIVE verification against RETAINED source text.

FASE A made the census the single classifier of evidence and published the
honest limitation: ``no_generated_template`` means "no generated template
matched", which is NOT a proof of extraction. That limitation exists because
the source text used to be considered lost.

It is not lost. ``state.file_parser.files[*].content`` retains the full text of
every document uploaded through the ``FileParser``. FASE B therefore adds an
EXPLICIT, read-only resolver and asks a stronger question: *does the evidence
string actually occur in the document it claims to come from?*

This module pins the contract:

1. the resolver only resolves DOCUMENTARY origins (``file:``/``document:``/…);
   a bare producer identifier was never a document and has no text;
2. the resolver follows the CURRENT parser (a provider, not a snapshot), so a
   restore/reset that replaces ``FileParser`` cannot silently stop resolving;
3. an exact occurrence is ``source_comparison:verbatim``; an occurrence that
   only holds after the DECLARED normalization (whitespace collapsed, case
   folded) is ``source_comparison:normalized`` and is counted separately — the
   two are never conflated and no fuzzy matching is performed;
4. an edge is "checked" only when text was returned; ``extracted_unverifiable``
   is published for the rest, and it never means "false";
5. ``generated_found_in_source`` must be 0 — a generated sentence occurring in
   the document would mean the classifier flagged real text as synthetic, so
   the contradiction is measured and published, never hidden;
6. the three surfaces (census, endpoint, renderer) consume the same numbers;
7. the canonical cross-validation is a PIN: it skips (with the instruction to
   re-measure) when the blob is not the recorded one.

Nothing here weakens a test: the pin skips, the invariants always run, and a
canary in the accompanying run proves the counters can move.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from core import evidence_census as ec
from core.knowledge_extraction import (
    DESCRIPTION_TEMPLATE_CATEGORY,
    GeneratedText,
)

BACKEND = Path(__file__).resolve().parents[1]
CANONICAL = BACKEND / "state.json"

#: The canonical blob the recorded expectations were measured on. A different
#: blob is not an error — the pin must be re-measured, never silently accepted.
PINNED_CANONICAL_SHA256 = (
    # 32a re-cert 2026-12-19 (owner GO "fix all problem"); content values were
    # re-measured identical on the new blob. Previous pin 6d73bc9c (31a) kept
    # as history in .audit_p0_hashes.json.
    "e46a674cbafa41fc1e8c6953d0f844f5a8166beea9876122e7419470847150a5"
)

CATEGORY_SENTENCE = DESCRIPTION_TEMPLATE_CATEGORY.format(
    label="Python", category="Tecnologia"
)


# ── minimal shapes ──────────────────────────────────────────────────────────


class _Node:
    def __init__(self, nid: str, *, verified: bool = False, source: str = "",
                 sources=None, access_count: int = 0):
        self.id = nid
        self.label = nid
        self.verified = verified
        self.source = source
        self.sources = list(sources or [])
        self.access_count = access_count
        self.evidence_ids = []
        self.facts = []


class _Edge:
    def __init__(self, source_id: str, target_id: str, *, origin: str,
                 evidence=None, candidate_id: str = "c1"):
        self.id = f"e-{source_id}-{target_id}"
        self.source_id = source_id
        self.target_id = target_id
        self.relation_type = "is_a"
        self.source = origin
        self.evidence = list(evidence or [])
        self.rules = [f"validated:{candidate_id}"] if candidate_id else []
        self.weight = 1.0


class _KG:
    def __init__(self, nodes=None, edges=None):
        self.nodes = {n.id: n for n in (nodes or [])}
        self.edges = list(edges or [])


class _Cand:
    def __init__(self, cid: str, state: str = "validated", evidence=None):
        self.id = cid
        self.state = state
        self.evidence = list(evidence or [])


class _Store:
    def __init__(self, candidates=None):
        self._candidates = list(candidates or [])

    def all(self):
        return list(self._candidates)


def _parser(*documents):
    """A serialized ``FileParser`` shape: ``{"files": {id: {...}}}``."""
    files = {}
    for index, (name, content) in enumerate(documents):
        files[f"id{index}"] = {
            "original_name": name,
            "filename": f"stored{index}",
            "content": content,
        }
    return {"files": files}


def _census(kg, resolver=None, **kwargs):
    source_resolver = kwargs.pop("source_resolver", resolver)
    assert not kwargs, f"unexpected kwargs: {sorted(kwargs)}"
    return ec.census(kg, None, source_resolver=source_resolver)


# ── 1. the resolver resolves DOCUMENTS, never producers ─────────────────────


def test_resolves_documentary_origins_only():
    parser = _parser(("report.pdf", "Python is a language. It is used widely."))

    assert ec.resolve_origin_text(parser, "file:report.pdf") == (
        "Python is a language. It is used widely."
    )
    assert ec.resolve_origin_text(parser, "document:report.pdf") is not None
    assert ec.resolve_origin_text(parser, "web:report.pdf") is not None
    assert ec.resolve_origin_text(parser, "file:REPORT.PDF") is not None
    assert ec.resolve_origin_text(parser, "file:archive/report.pdf") is not None

    # A bare identifier is an internal producer, not a document.
    assert ec.resolve_origin_text(parser, "concept_learning_engine") is None
    assert ec.resolve_origin_text(parser, "file:missing.pdf") is None
    assert ec.resolve_origin_text(parser, "") is None
    assert ec.resolve_origin_text(None, "file:report.pdf") is None


def test_documents_without_content_are_not_indexed():
    parser = _parser(
        ("empty.txt", ""),
        ("blank.txt", "   \n\t "),
        ("real.txt", "Contenuto reale."),
    )
    assert ec.retained_documents(parser).get("empty.txt") is None
    assert ec.retained_documents(parser).get("blank.txt") is None
    assert ec.retained_documents(parser).get("real.txt") == "Contenuto reale."


def test_resolver_follows_a_replaced_parser():
    """The provider form is REQUIRED: ``FileParser`` is replaced on
    restore/reset, so a resolver holding the old object would silently stop
    resolving new uploads."""
    first = _parser(("a.txt", "Testo A."))
    second = _parser(("b.txt", "Testo B."))
    current = {"parser": first}

    resolver = ec.resolver_from_file_parser(lambda: current["parser"])
    assert resolver("file:a.txt") == "Testo A."
    assert resolver("file:b.txt") is None

    current["parser"] = second  # restore/reset replaces the object
    assert resolver("file:a.txt") is None
    assert resolver("file:b.txt") == "Testo B."


def test_a_failing_resolver_is_treated_as_no_text():
    """Fail-safe: a broken resolver must behave as "no text", never as a
    verification and never as an exception escaping into the census."""
    def _boom(_origin):
        raise RuntimeError("resolver unavailable")

    kg = _KG(
        nodes=[_Node("A"), _Node("B")],
        edges=[_Edge("A", "B", origin="file:doc.txt",
                     evidence=["A is a B."])],
    )
    out = _census(kg, source_resolver=_boom)
    verification = out["verification"]
    assert verification["source_comparison_available"] is False
    assert verification["edges_checked_against_source"] == 0
    assert verification["extracted_unverifiable"] == 1


# ── 2. positive verification, exact vs declared normalization ───────────────


def _verification_kg(sentence: str, source: str, *, generated=False):
    evidence = [GeneratedText(sentence)] if generated else [sentence]
    return _KG(
        nodes=[_Node("A"), _Node("B")],
        edges=[_Edge("A", "B", origin="file:doc.pdf", evidence=evidence)],
    )


def test_exact_occurrence_is_verified_verbatim():
    sentence = "Python is a programming language."
    out = _census(
        _verification_kg(sentence, f"Intro. {sentence} More."),
        source_resolver=ec.resolver_from_file_parser(
            _parser(("doc.pdf", f"Intro. {sentence} More."))
        ),
    )
    verification = out["verification"]
    assert verification["source_comparison_available"] is True
    assert verification["retained_sources"] == 1
    assert verification["edges_checked_against_source"] == 1
    assert verification["edges_verified_exact"] == 1
    assert verification["edges_verified_normalized"] == 0
    assert verification["edges_verified_against_source"] == 1
    assert verification["extracted_verified_exact"] == 1
    assert out["edges"][0]["classifier_rule"] == ec.RULE_SOURCE_VERIFIED


def test_normalized_occurrence_is_counted_separately_from_the_exact_one():
    """The extractor persists a lower-cased sentence while the document keeps
    its capitals. The declared normalization (whitespace + casefold) makes the
    match possible; it is reported as ``normalized``, never as exact."""
    source = "Oggi, una strada per cogliere le specificità linguistiche."
    evidence = "oggi, una strada per cogliere le specificità linguistiche."
    out = _census(
        _verification_kg(evidence, source),
        source_resolver=ec.resolver_from_file_parser(
            _parser(("doc.pdf", source))
        ),
    )
    verification = out["verification"]
    assert verification["edges_verified_exact"] == 0
    assert verification["edges_verified_normalized"] == 1
    assert verification["edges_verified_against_source"] == 1
    assert out["edges"][0]["classifier_rule"] == ec.RULE_SOURCE_NORMALIZED


def test_whitespace_collapse_alone_does_not_verify_an_unrelated_sentence():
    """The normalization is declared and narrow: it does not stem, does not
    drop punctuation and does not fuzzy-match. An unrelated sentence that only
    shares words stays unverified."""
    out = _census(
        _verification_kg(
            "Python is a programming language.",
            "Python is a programming language used by millions of people.",
        ),
        source_resolver=ec.resolver_from_file_parser(
            _parser(("doc.pdf",
                     "Python is a programming language used by millions "
                     "of people."))
        ),
    )
    verification = out["verification"]
    # The evidence sentence is NOT contained: the document continues with
    # "used by ...", so the match cannot be produced by fuzzy similarity.
    assert verification["edges_checked_against_source"] == 1
    assert verification["edges_verified_against_source"] == 0
    assert out["edges"][0]["classifier_rule"] == ec.RULE_NO_TEMPLATE

    contained = _census(
        _verification_kg(
            "Python is a programming language used by millions of people.",
            "Python is a programming language used by millions of people.",
        ),
        source_resolver=ec.resolver_from_file_parser(
            _parser(("doc.pdf",
                     "Python is a programming language used by millions "
                     "of people."))
        ),
    )
    assert contained["verification"]["edges_verified_against_source"] == 1
    assert contained["edges"][0]["classifier_rule"] == ec.RULE_SOURCE_VERIFIED


# ── 3. generated prose must never be "found" in the document ────────────────


def test_generated_prose_is_not_found_in_the_source():
    out = _census(
        _verification_kg(
            CATEGORY_SENTENCE,
            "Il documento parla di Python e del suo ecosistema.",
            generated=True,
        ),
        source_resolver=ec.resolver_from_file_parser(
            _parser(("doc.pdf",
                     "Il documento parla di Python e del suo ecosistema."))
        ),
    )
    verification = out["verification"]
    assert verification["generated_checked"] == 1
    assert verification["generated_found_in_source"] == 0
    assert out["edges"][0]["evidence_class"] == ec.GENERATED


def test_a_generated_string_occurring_in_the_source_is_published_as_a_contradiction():
    """This is the canary-shaped assertion: the counter must be able to move.
    If a generated sentence ever appeared in the document, the classifier
    would have flagged real text as synthetic — the number is published so the
    contradiction is visible instead of being swallowed by the classification."""
    sentence = "Ultimate Raspberry è un piccolo computer."
    out = _census(
        _verification_kg(sentence, sentence, generated=True),
        source_resolver=ec.resolver_from_file_parser(
            _parser(("doc.pdf", sentence))
        ),
    )
    verification = out["verification"]
    assert out["edges"][0]["evidence_class"] == ec.GENERATED
    assert verification["generated_checked"] == 1
    assert verification["generated_found_in_source"] == 1


# ── 4. honesty when no text is available ────────────────────────────────────


def test_without_a_resolver_the_limitation_is_published_not_hidden():
    out = _census(_verification_kg("A is a B.", "A is a B."))
    verification = out["verification"]
    assert verification["source_comparison_available"] is False
    assert verification["retained_sources"] == 0
    assert verification["edges_checked_against_source"] == 0
    assert verification["edges_verified_against_source"] == 0
    assert verification["extracted_unverifiable"] == 1
    assert "not available" in verification["reason"]


def test_an_origin_without_retained_text_is_unverifiable_not_false():
    kg = _KG(
        nodes=[_Node("A"), _Node("B"), _Node("C"), _Node("D")],
        edges=[
            _Edge("A", "B", origin="file:kept.pdf",
                  evidence=["Kept sentence."]),
            _Edge("C", "D", origin="file:lost.pdf",
                  evidence=["Lost sentence."]),
        ],
    )
    out = _census(
        kg,
        source_resolver=ec.resolver_from_file_parser(
            _parser(("kept.pdf", "Kept sentence."))
        ),
    )
    verification = out["verification"]
    assert verification["edges_checked_against_source"] == 1
    assert verification["edges_verified_against_source"] == 1
    assert verification["extracted_unverifiable"] == 1
    assert verification["origins_unresolved"] == 1
    rows = {row["origin"]: row for row in out["documents"]}
    assert rows["file:kept.pdf"]["source_text_available"] is True
    assert rows["file:lost.pdf"]["source_text_available"] is False


def test_document_rows_carry_the_retained_text_flag():
    out = _census(
        _verification_kg("A is a B.", "A is a B."),
        source_resolver=ec.resolver_from_file_parser(
            _parser(("doc.pdf", "A is a B."))
        ),
    )
    rows = {row["origin"]: row for row in out["documents"]}
    assert rows["file:doc.pdf"]["source_text_available"] is True


# ── 5. the surfaces consume the same numbers ────────────────────────────────


def _verification_kg_for_surfaces():
    sentence = "Python is a programming language."
    return _KG(
        nodes=[
            _Node("Python", verified=True),
            _Node("Tecnologia"),
        ],
        edges=[
            _Edge("Python", "Tecnologia", origin="file:doc.pdf",
                  evidence=[sentence]),
        ],
    ), _Store([_Cand("c1", "validated", [sentence])])


def test_endpoint_publishes_the_positive_verification():
    from api.routes.knowledge import _what_i_learned_payload

    kg, store = _verification_kg_for_surfaces()
    resolver = ec.resolver_from_file_parser(
        _parser(("doc.pdf", "Intro. Python is a programming language. Fine."))
    )
    payload = _what_i_learned_payload(
        kg=kg, store=store, source_resolver=resolver,
    )
    block = payload["evidenza"]["verifica_positiva"]
    assert block["origini_con_testo_conservato"] == 1
    assert block["archi_confrontati_con_la_fonte"] == 1
    assert block["archi_verificati_contro_la_fonte"] == 1
    assert block["archi_verificati_esatti"] == 1
    assert block["archi_generati_trovati_nel_testo"] == 0

    metric = payload["metriche"]["archi_verificati_contro_la_fonte"]
    assert metric["valore"] == 1
    assert metric["unita"] == "archi"
    assert metric["fonte"].endswith("verification.edges_verified_against_source")


def test_endpoint_without_a_resolver_publishes_zero_checked_not_a_false_claim():
    from api.routes.knowledge import _what_i_learned_payload

    kg, store = _verification_kg_for_surfaces()
    payload = _what_i_learned_payload(kg=kg, store=store)
    block = payload["evidenza"]["verifica_positiva"]
    assert block["archi_confrontati_con_la_fonte"] == 0
    assert block["archi_verificati_contro_la_fonte"] == 0
    assert payload["evidenza"]["verifica_contro_la_fonte_disponibile"] is False


def _render_with_resolver(resolver):
    from core.cognitive.knowledge_summarizer import (
        KnowledgeSummary,
        KnowledgeSummaryBuilder,
    )
    from core.knowledge_query_service import KnowledgeQueryService
    from tests.test_cosa_ho_appreso_semantic_closure import _non_empty_axes

    kg, store = _verification_kg_for_surfaces()
    axes = _non_empty_axes()
    axes["evidence"] = KnowledgeQueryService(
        knowledge_graph=kg, candidate_store=store,
    ).aggregate(source_resolver=resolver)["evidence"]
    return KnowledgeSummaryBuilder.build_cognitive(
        KnowledgeSummary(), state_axes=axes,
    )


def test_renderer_renders_positive_verification_when_text_is_available():
    text = _render_with_resolver(
        ec.resolver_from_file_parser(
            _parser(("doc.pdf",
                     "Intro. Python is a programming language. Fine."))
        )
    )
    positive = next(
        (ln for ln in text.splitlines()
         if ln.startswith("• Verifica positiva contro la fonte")),
        None,
    )
    assert positive is not None, text
    assert "1 archi con evidenza presente nel testo conservato" in positive
    assert "1 esatti" in positive
    assert "0 dopo la normalizzazione dichiarata" in positive
    unverifiable = next(
        (ln for ln in text.splitlines() if "NON verificabili" in ln), None
    )
    assert unverifiable is not None
    generated = next(
        (ln for ln in text.splitlines()
         if ln.startswith("• Prosa generata trovata nel testo conservato")),
        None,
    )
    assert generated is not None
    assert "0 (archi)" in generated
    assert "non disponibile sul corpus persistito" not in text


def test_renderer_keeps_the_honest_limitation_without_text():
    text = _render_with_resolver(None)
    assert "Verifica positiva contro la fonte" not in text
    assert "non disponibile sul corpus persistito" in text
    assert "NON è una prova di estrazione" in text


# ── 6. canonical cross-validation (a PIN, never a silent acceptance) ────────


def _canonical_digest():
    digest = hashlib.sha256()
    with CANONICAL.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load_canonical_with_parser():
    if not CANONICAL.exists():
        pytest.skip("no canonical in this checkout")
    digest = _canonical_digest()
    if digest != PINNED_CANONICAL_SHA256:
        pytest.skip(
            "canonical is not the recorded blob "
            f"({digest[:16]}… != {PINNED_CANONICAL_SHA256[:16]}…): re-measure "
            "the pin before trusting it (never accept a drifted blob silently)"
        )
    data = json.loads(CANONICAL.read_text(encoding="utf-8"))
    kg = data["knowledge_graph"]
    parser = {"files": (data.get("file_parser") or {}).get("files") or {}}
    return kg, parser


@pytest.mark.live_canonical
def test_canonical_cross_validation_of_the_classifier():
    """Decisive test: on the recorded canonical, the "no template" class IS
    verified against retained text, and the "generated" class NEVER is.

    Measured 2026-10-19 on ``b32c9a2d…``: 134 Alfabit edges checked (114
    generated + 20 no-template), 20/20 no-template verified (1 exact + 19 after
    normalization), 0/114 generated found in the document, 16 no-template
    edges unverifiable (their origins' text is not retained).
    """
    kg, parser = _load_canonical_with_parser()
    resolver = ec.resolver_from_file_parser(parser)

    without = ec.summary({"nodes": kg["nodes"], "edges": kg["edges"]}, None)
    with_text = ec.summary(
        {"nodes": kg["nodes"], "edges": kg["edges"]}, None,
        source_resolver=resolver,
    )

    plain = without["verification"]
    verified = with_text["verification"]

    # The classification does not change: only the VERIFICATION does.
    assert without["kg"]["edges_by_class"] == with_text["kg"]["edges_by_class"]

    assert plain["source_comparison_available"] is False
    assert verified["source_comparison_available"] is True
    # Re-measured 2026-12-17 on 6d73bc9c (31a ri-cert, F-09 D3).
    assert verified["retained_sources"] == 1
    assert verified["edges_checked_against_source"] == 187
    assert verified["extracted_checked"] == 74
    assert verified["extracted_verified_exact"] == 5
    assert verified["extracted_verified_normalized"] == 69
    assert verified["edges_verified_against_source"] == 74
    assert verified["extracted_unverifiable"] == 239
    assert verified["generated_checked"] == 113
    assert verified["generated_found_in_source"] == 0
    assert "declared normalization" in verified["reason"]


def test_the_verification_is_deterministic_with_the_same_inputs():
    kg, parser = _load_canonical_with_parser()
    resolver = ec.resolver_from_file_parser(parser)
    first = ec.summary({"nodes": kg["nodes"], "edges": kg["edges"]}, None,
                       source_resolver=resolver)
    second = ec.summary({"nodes": kg["nodes"], "edges": kg["edges"]}, None,
                        source_resolver=resolver)
    for key in ("verification", "kg", "linkage", "documents"):
        assert json.dumps(first[key], sort_keys=True, ensure_ascii=False) == (
            json.dumps(second[key], sort_keys=True, ensure_ascii=False)
        )
