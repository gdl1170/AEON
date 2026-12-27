"""Concept lifecycle regression: unlinked concepts must reach the
CandidateKnowledgeStore, never the Knowledge Graph (phase 1 repair).

Verifies the invariant enforced in `submit_extracted_knowledge`:
  Extraction -> CandidateKnowledgeStore -> (Validation) -> KAE -> KG
Unlinked concepts/entities are submitted as pending `is_a` candidates and
produce NO direct Knowledge Graph write anywhere.
"""
from __future__ import annotations

from core.candidate_knowledge import CandidateKnowledgeStore
from core.knowledge_extraction import (
    ExtractedConcept,
    ExtractionResult,
    extract_knowledge,
    submit_extracted_knowledge,
)


class FakeKAE:
    """Lightweight KAE stand-in capturing the write contract.

    Records any direct `ingest_node`/`ingest_edge` calls so tests can assert
    the knowledge never bypasses the candidate store.
    """

    def __init__(self):
        self.candidates = CandidateKnowledgeStore()
        self.ingest_node_calls = []
        self.ingest_edge_calls = []

    def submit_candidate(self, subject, predicate, object, source="default",
                         extraction_confidence=0.5, evidence=None, context="",
                         independent_sources=1, provenance=None):
        from core.candidate_knowledge import CandidateKnowledge
        candidate = CandidateKnowledge(
            subject=subject,
            predicate=predicate,
            object=object,
            source=source,
            extraction_confidence=extraction_confidence,
            evidence=list(evidence or []),
            context=context,
            independent_sources=independent_sources,
            provenance=list(provenance or []),
        )
        self.candidates.add(candidate)
        return candidate

    def confirm_source(self, candidate_id):
        return self.candidates.confirm_source(candidate_id)

    def ingest_node(self, *args, **kwargs):
        self.ingest_node_calls.append((args, kwargs))

    def ingest_edge(self, *args, **kwargs):
        self.ingest_edge_calls.append((args, kwargs))


def _single_concept_result(label="Python", category="linguaggio", conf=0.8):
    return ExtractionResult(
        concepts=[ExtractedConcept(label=label, category=category,
                                   confidence=conf)],
        relations=[],
        cleaned_text=label,
    )


# Test A — concept without relation (single word)
def test_unlinked_concept_creates_candidate_not_kg_write():
    """RC-7 realignment (2026-10-19): traceability, not automatic validation.

    An unlinked concept still reaches the CandidateKnowledgeStore, but the
    typing (`is_a`) is inferred by the extractor and no source sentence asserts
    it, so the producer refuses it explicitly (`no_extracted_evidence`) instead
    of handing it to the validator. The "never the KG" invariant is unchanged
    and now asserted on both the refusal and the traceability side.
    """
    fake = FakeKAE()
    result = _single_concept_result()

    summary = submit_extracted_knowledge(fake, result, source="doc")

    assert summary["nodes_ingested"] == 0
    # never handed to validation: no candidate id crosses the KAE boundary
    assert summary["candidates_submitted"] == 0
    assert summary["candidate_ids"] == []
    assert summary["candidates_without_extracted_evidence"] == 1
    assert summary["no_extracted_evidence_ids"]      # explicit and auditable
    assert fake.ingest_node_calls == []              # no direct KG write
    assert fake.ingest_edge_calls == []              # no direct edge write
    assert len(list(fake.candidates.all())) == 1     # store populated
    cand = list(fake.candidates.all())[0]
    assert cand.state == "rejected"
    assert cand.state_reason == "no_extracted_evidence"
    assert cand.predicate == "is_a"
    assert cand.subject == "Python"


# Test A2 — current extractor behaviour is frozen (R1 canonical behaviour)
def test_current_extractor_single_word_frozen():
    """Document current (R1) behaviour: a known technology keyword is
    extracted as a `tecnologia` concept even as a single capitalized word
    (knowledge_extraction._KNOWN_LANGUAGES makes Python/Java/... real
    entities, not noise). Asserting the pre-R1 behaviour (zero concepts)
    is obsolete and contradicts the R1 audit decision."""
    result = extract_knowledge(
        "Python e un linguaggio di programmazione interpretato ad alto livello.",
        source="test",
    )
    assert len(result.concepts) >= 1
    assert any(c.label == "Python" and c.category == "Tecnologia"
               for c in result.concepts)


# Test B — multi-word concept (i.e. 'intelligenza artificiale')
def test_multiword_concept_reaches_candidate_without_bypass():
    """Every extracted concept is accounted for — submitted OR explicitly
    refused — and none of them is written to the KG.

    RC-7 realignment (2026-10-19): "represented in the store" is not the same
    as "handed to validation". The exact partition is asserted instead of a
    count that silently depended on inferred typings being promotable.
    """
    fake = FakeKAE()
    result = extract_knowledge(
        "L'intelligenza artificiale e una tecnologia.",
        source="doc",
    )
    # The extractor must have isolated at least one concept
    assert len(result.concepts) >= 1

    summary = submit_extracted_knowledge(fake, result, source="doc")

    assert summary["nodes_ingested"] == 0          # no bypass into KG
    assert fake.ingest_node_calls == []            # no direct write
    assert fake.ingest_edge_calls == []

    store_subjects = {c.subject for c in fake.candidates.all()}
    for concept in result.concepts:
        assert concept.label in store_subjects

    # Disjoint and complete: a concept is either submitted for validation or
    # refused with a reason — never both, never neither.
    submitted = set(summary["candidate_ids"])
    refused = set(summary["no_extracted_evidence_ids"])
    stored = {c.id for c in fake.candidates.all()}
    assert submitted.isdisjoint(refused)
    assert submitted | refused == stored
    assert all(
        c.state == "rejected" for c in fake.candidates.all() if c.id in refused
    )

    # Positive control: the same shape WITH a source sentence asserting the
    # relation does reach validation.
    positive = FakeKAE()
    good = extract_knowledge(
        "Python è un linguaggio di programmazione.",
        source="doc",
    )
    s = submit_extracted_knowledge(positive, good, source="doc")
    assert s["candidates_submitted"] >= 1
    assert s["candidate_ids"]
    assert positive.ingest_node_calls == []
