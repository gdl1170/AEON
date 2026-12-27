"""RC-7 / P1 — a generated description is never evidence.

Normative rule under test:

    a system-generated description is PRESENTATION, never PROOF.
    A relation can become knowledge only on evidence EXTRACTED from a source
    (a sentence the source really contains, with verifiable provenance).

What this module demonstrates (acceptance matrix of the P1 fix):

  1. a synthetic description cannot, on its own, produce a validated relation;
  2. text really extracted from a source still goes through the pipeline;
  3. a declared source without verifiable extracted text is not evidence;
  4. a candidate kept for traceability but without extracted evidence gets the
     contract outcome (``rejected``) and the reason ``no_extracted_evidence``;
  5. no ``validated:<candidate_id>`` edge is created for such a candidate;
  6. existing extraction/consolidation cases keep working (node provenance
     included);
  7. the write authority (INV-10/INV-11) is untouched: the producer cannot
     write the KG, and the whitelist contract is the frozen one;
  8. the same source processed repeatedly stays idempotent.

Isolation: fresh in-memory ``EnhancedKnowledgeGraph`` + ``KnowledgeAcquisitionEngine``
per test. No canonical write, no live KG write, no threshold change, no new KG
writer, no production file other than ``core/knowledge_extraction.py``.
"""

from __future__ import annotations

from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.knowledge_acquisition_engine import (
    KnowledgeAcquisitionEngine,
    is_write_authorized,
)
from core.knowledge_extraction import (
    NO_EXTRACTED_EVIDENCE_REASON,
    DescriptionGenerator,
    ExtractedConcept,
    ExtractedEntity,
    ExtractedRelation,
    ExtractionResult,
    GeneratedText,
    _extracted_evidence,
    extract_knowledge,
    submit_extracted_knowledge,
)

SOURCE = "file:rc7_note.md"


# ── helpers ─────────────────────────────────────────────────────────────────

def _guarded_kg() -> EnhancedKnowledgeGraph:
    kg = EnhancedKnowledgeGraph()
    kg.set_write_guard(is_write_authorized)
    return kg


def _kae(kg: EnhancedKnowledgeGraph) -> KnowledgeAcquisitionEngine:
    return KnowledgeAcquisitionEngine(knowledge_graph=kg)


def _validated_edges(kg: EnhancedKnowledgeGraph) -> list:
    return [
        e for e in kg.edges
        if any(str(r).startswith("validated:") for r in (e.rules or []))
    ]


def _pipeline(text: str, source: str = SOURCE):
    kg = _guarded_kg()
    kae = _kae(kg)
    result = extract_knowledge(text, source=source)
    summary = submit_extracted_knowledge(
        kae, result, source=source, confidence_bonus=0.2)
    return kg, kae, result, summary


def _unlinked_only(*labels: str) -> ExtractionResult:
    """An extraction result made only of unlinked concepts (no relation).

    This is exactly the shape that used to become knowledge on the strength of
    a generated description: the ``is_a`` typing is system-inferred, nothing in
    the source asserts it.
    """
    return ExtractionResult(
        concepts=[
            ExtractedConcept(label=label, category="Persone", confidence=0.95)
            for label in labels
        ],
        entities=[
            ExtractedEntity(name=label, type="Persone", confidence=0.9)
            for label in labels
        ],
        paragraphs=[f"{labels[0]} è un servizio di risoluzione."],
        source=SOURCE,
    )


# ── 1. the described rule ───────────────────────────────────────────────────

def test_generated_description_is_structurally_distinct_from_extracted_text():
    desc = DescriptionGenerator.describe(
        "Resolve", "Persone", ["Resolve è un servizio di risoluzione."])
    assert isinstance(desc, GeneratedText), (
        "a generated description must be a distinct type, so it can never be "
        "mistaken for extracted evidence"
    )
    assert isinstance(desc, str) and desc.startswith("Resolve")
    assert _extracted_evidence([desc]) == [], (
        "generated text must be dropped from evidence"
    )
    assert _extracted_evidence(["Resolve è un servizio di risoluzione."]) == [
        "Resolve è un servizio di risoluzione."]


def test_generated_description_alone_cannot_validate_a_relation():
    kg = _guarded_kg()
    kae = _kae(kg)
    summary = submit_extracted_knowledge(
        kae, _unlinked_only("Resolve"), source=SOURCE, confidence_bonus=0.2)

    assert summary["candidates_without_extracted_evidence"] == 1, summary
    assert summary["candidates_submitted"] == 0, summary
    assert summary["candidate_ids"] == [], (
        "a candidate without extracted evidence must not be handed to the "
        "validator"
    )
    rejected_id = summary["no_extracted_evidence_ids"][0]

    # The candidate is still traceable ...
    cand = kae.candidates.get(rejected_id)
    assert cand is not None
    # ... but it can never become validated knowledge.
    assert kae.validate_candidate(rejected_id) == "rejected"
    assert _validated_edges(kg) == []
    assert kg.find_node("Resolve") is None, "no KG node from a generated typing"


# ── 2. real extracted text keeps working ────────────────────────────────────

def test_extracted_sentence_still_validates_and_consolidates():
    kg, kae, result, summary = _pipeline(
        "Zephyrion è un linguaggio di programmazione.")
    assert result.relations, "the extractor found no relation"
    assert summary["candidates_without_extracted_evidence"] == 0, summary
    assert summary["candidate_ids"], summary

    states = [kae.validate_candidate(cid) for cid in summary["candidate_ids"]]
    assert "validated" in states, states

    edges = _validated_edges(kg)
    assert edges, "an extracted relation must still consolidate"
    # The evidence on the edge is the source sentence, not a generated text.
    evidence = edges[0].evidence or []
    assert evidence == ["Zephyrion è un linguaggio di programmazione."]
    assert not isinstance(evidence[0], GeneratedText)

    # Node-level provenance: the acquired concept is verified, not a bare signal.
    node = kg.find_node("Zephyrion")
    assert node is not None and node.verified is True
    assert node.sources


def test_supports_relation_with_extracted_sentence_still_works():
    kg, kae, result, summary = _pipeline(
        "Zephyrion supporta la programmazione orientata agli oggetti.")
    assert summary["candidates_without_extracted_evidence"] == 0, summary
    states = [kae.validate_candidate(cid) for cid in summary["candidate_ids"]]
    assert "validated" in states, states
    assert any(e.relation_type == "supports" for e in _validated_edges(kg))


# ── 3. declared source without verifiable extracted text ────────────────────

def test_declared_source_without_extracted_text_is_not_evidence():
    """A source label and a description do not add up to evidence."""
    kg = _guarded_kg()
    kae = _kae(kg)
    summary = submit_extracted_knowledge(
        kae, _unlinked_only("Nimbus"), source="web:https://example.org/x",
        confidence_bonus=0.2)
    assert summary["candidates_submitted"] == 0
    assert summary["candidates_without_extracted_evidence"] == 1
    rejected_id = summary["no_extracted_evidence_ids"][0]
    cand = kae.candidates.get(rejected_id)
    assert cand.source == "web:https://example.org/x"  # declared source kept
    assert cand.state == "rejected"
    assert _validated_edges(kg) == []


def test_generated_text_passed_as_evidence_is_dropped_not_validated():
    """Even a caller that hands a description in as evidence cannot validate."""
    kg = _guarded_kg()
    kae = _kae(kg)
    summary = {
        "candidates_submitted": 0, "candidates_duplicated": 0,
        "candidates_without_extracted_evidence": 0,
        "no_extracted_evidence_ids": [], "candidate_ids": [],
        "duplicate_ids": [],
    }
    desc = DescriptionGenerator.describe("Aurora", "Persone", ["Aurora è un faro."])
    from core.knowledge_extraction import _submit_unlinked_node_candidate
    _submit_unlinked_node_candidate(
        kae, kae.candidates, summary,
        subject="Aurora", object="Persone", conf=0.95, source=SOURCE,
        context="", confidence_bonus=0.2, evidence=[desc],
    )
    assert summary["candidates_submitted"] == 0
    assert summary["candidates_without_extracted_evidence"] == 1
    cid = summary["no_extracted_evidence_ids"][0]
    assert kae.validate_candidate(cid) == "rejected"
    assert _validated_edges(kg) == []


# ── 4. the failure is explicit and semantically distinct ────────────────────

def test_insufficient_evidence_candidate_gets_the_contract_outcome():
    kg = _guarded_kg()
    kae = _kae(kg)
    summary = submit_extracted_knowledge(
        kae, _unlinked_only("Solace"), source=SOURCE, confidence_bonus=0.2)
    cid = summary["no_extracted_evidence_ids"][0]
    cand = kae.candidates.get(cid)

    assert cand.state == "rejected"
    assert cand.state_reason == NO_EXTRACTED_EVIDENCE_REASON == "no_extracted_evidence"
    # Traceability preserved: the triple and its source are still recorded.
    assert (cand.subject, cand.predicate) == ("Solace", "is_a")
    assert cand.source == SOURCE
    # The rejection is NOT a materialisation failure and not a confidence reject.
    assert cand.evidence == [] or cand.evidence is None
    # The store partition stays coherent (the candidate is counted as rejected).
    assert kae.candidates.rejected() >= 1


def test_materialisation_failure_is_still_distinct_from_epistemic_refusal():
    """A validated candidate whose KG write is refused keeps VALIDATED.

    The two outcomes must stay distinguishable: `rejected` +
    `no_extracted_evidence` means "not knowledge"; `validated` + no edge means
    "knowledge accepted, write refused".
    """
    kg = EnhancedKnowledgeGraph()
    kae = _kae(kg)
    # The KAE re-arms the canonical guard at construction (INV-11). Arm a
    # stricter guard afterwards: it simulates a KG that refuses THIS write, so
    # the materialisation-failure branch is exercised for real.
    kg.set_write_guard(lambda _op=None: False)
    from core.knowledge_extraction import ExtractedRelation
    result = ExtractionResult(
        relations=[ExtractedRelation(
            subject="Zephyrion", predicate="is_a",
            object="linguaggio di programmazione", confidence=0.65,
            evidence="Zephyrion è un linguaggio di programmazione.",
            source_sentence="Zephyrion è un linguaggio di programmazione.",
        )],
        paragraphs=["Zephyrion è un linguaggio di programmazione."],
        source=SOURCE,
    )
    summary = submit_extracted_knowledge(
        kae, result, source=SOURCE, confidence_bonus=0.2)
    assert summary["candidates_submitted"] == 1
    cid = summary["candidate_ids"][0]
    state = kae.validate_candidate(cid)
    assert state == "validated", state
    cand = kae.candidates.get(cid)
    assert cand.state_reason != NO_EXTRACTED_EVIDENCE_REASON
    assert _validated_edges(kg) == [], "the write guard must not be bypassed"


# ── 5. no validated edge without admissible evidence ────────────────────────

def test_no_validated_edge_for_candidates_without_admissible_evidence():
    kg = _guarded_kg()
    kae = _kae(kg)
    summary = submit_extracted_knowledge(
        kae, _unlinked_only("Resolve", "SQL"), source=SOURCE,
        confidence_bonus=0.2)
    assert summary["candidates_without_extracted_evidence"] == 2
    # Validate everything the producer handed over (nothing) and the rejected
    # ids explicitly: no edge may appear.
    for cid in summary["candidate_ids"]:
        kae.validate_candidate(cid)
    for cid in summary["no_extracted_evidence_ids"]:
        kae.validate_candidate(cid)
    assert _validated_edges(kg) == []
    assert kg.find_node("Resolve") is None
    assert kg.find_node("SQL") is None


# ── 6. existing extraction/consolidation cases ─────────────────────────────

def test_relation_and_unlinked_concept_in_the_same_source():
    """A real relation validates; the unlinked fragment next to it does not."""
    kg = _guarded_kg()
    kae = _kae(kg)
    result = ExtractionResult(
        concepts=[ExtractedConcept(label="Resolve", category="Persone",
                                   confidence=0.95)],
        relations=[ExtractedRelation(
            subject="Zephyrion", predicate="is_a",
            object="linguaggio di programmazione", confidence=0.65,
            evidence="Zephyrion è un linguaggio di programmazione.",
            source_sentence="Zephyrion è un linguaggio di programmazione.",
        )],
        paragraphs=["Zephyrion è un linguaggio di programmazione."],
        source=SOURCE,
    )
    summary = submit_extracted_knowledge(
        kae, result, source=SOURCE, confidence_bonus=0.2)
    assert summary["candidates_submitted"] == 1
    assert summary["candidates_without_extracted_evidence"] == 1

    for cid in summary["candidate_ids"]:
        assert kae.validate_candidate(cid) == "validated"
    edges = _validated_edges(kg)
    assert len(edges) == 1
    assert kg.find_node("Resolve") is None


# ── 7. write authority untouched ────────────────────────────────────────────

def test_producer_cannot_write_the_kg_directly():
    """The producer records candidates; only the KAE may mutate the KG."""
    kg = _guarded_kg()
    kae = _kae(kg)
    before = (len(kg.nodes), len(kg.edges))
    submit_extracted_knowledge(kae, _unlinked_only("Solace"), source=SOURCE,
                               confidence_bonus=0.2)
    assert (len(kg.nodes), len(kg.edges)) == before


def test_kg_writer_whitelist_contract_is_the_frozen_one():
    from core.invariants_contract import EXPECTED_WRITE_ALLOWED_MODULES
    from core.knowledge_acquisition_engine import _WRITE_ALLOWED_MODULES
    assert set(_WRITE_ALLOWED_MODULES) == set(EXPECTED_WRITE_ALLOWED_MODULES), (
        "the writer whitelist must not change: no module was added by P1"
    )
    assert "knowledge_extraction.py" not in set(_WRITE_ALLOWED_MODULES)


# ── 8. idempotency ─────────────────────────────────────────────────────────

def test_repeated_source_is_idempotent_for_both_outcomes():
    text = "Zephyrion è un linguaggio di programmazione."
    kg, kae, result, first = _pipeline(text)
    for cid in first["candidate_ids"]:
        kae.validate_candidate(cid)
    edges_before = len(_validated_edges(kg))

    # A concept-only candidate (rejected) is also exercised for idempotency.
    submit_extracted_knowledge(
        kae, _unlinked_only("Resolve"), source=SOURCE, confidence_bonus=0.2)
    total_before = kae.candidates.total()

    second = submit_extracted_knowledge(
        kae, extract_knowledge(text, source=SOURCE), source=SOURCE,
        confidence_bonus=0.2)
    assert second["candidates_submitted"] == 0, (
        "re-processing the same source must not create new candidates"
    )
    assert second["candidates_duplicated"] >= 1

    third = submit_extracted_knowledge(
        kae, _unlinked_only("Resolve"), source=SOURCE, confidence_bonus=0.2)
    assert third["candidates_submitted"] == 0
    assert third["candidates_without_extracted_evidence"] == 0, (
        "an already-recorded candidate is reinforced, not re-rejected"
    )
    assert kae.candidates.total() == total_before, "no duplicate candidate"

    for cid in first["candidate_ids"]:
        kae.validate_candidate(cid)
    assert len(_validated_edges(kg)) == edges_before, "no duplicated edge"
