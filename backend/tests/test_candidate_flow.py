"""Candidate flow regression: submit_extracted_knowledge populates the
CandidateKnowledgeStore with provenance and does NOT touch the Knowledge Graph
until validation happens elsewhere (phase 1 repair).
"""
from __future__ import annotations

from core.candidate_knowledge import CandidateKnowledgeStore
from core.knowledge_extraction import (
    ExtractedConcept,
    ExtractedRelation,
    ExtractionResult,
    submit_extracted_knowledge,
)


class FakeKAE:
    def __init__(self):
        self.candidates = CandidateKnowledgeStore()
        self.ingest_node_calls = []
        self.ingest_edge_calls = []

    def submit_candidate(self, subject, predicate, object, source="default",
                         extraction_confidence=0.5, evidence=None, context="",
                         independent_sources=1, provenance=None):
        from core.candidate_knowledge import CandidateKnowledge
        cand = CandidateKnowledge(
            subject=subject, predicate=predicate, object=object, source=source,
            extraction_confidence=extraction_confidence,
            evidence=list(evidence or []), context=context,
            independent_sources=independent_sources,
            provenance=list(provenance or []),
        )
        self.candidates.add(cand)
        return cand

    def confirm_source(self, candidate_id):
        return self.candidates.confirm_source(candidate_id)

    def ingest_node(self, *args, **kwargs):
        self.ingest_node_calls.append((args, kwargs))

    def ingest_edge(self, *args, **kwargs):
        self.ingest_edge_calls.append((args, kwargs))


def test_unlinked_concept_candidate_carries_provenance():
    """RC-7 realignment (2026-10-19): traceability, not automatic validation.

    What this test is about — a concept reaches the CandidateKnowledgeStore
    carrying its source, context and provenance — is unchanged and still
    asserted verbatim. What RC-7 changed is the *state*: the ``is_a`` typing is
    inferred by the extractor and no source sentence asserts it, so the
    producer refuses it explicitly (``no_extracted_evidence``) instead of
    handing it to the validator. The old ``candidates_submitted == 1`` /
    ``state == "pending"`` pair encoded the superseded contract; it is
    replaced, never weakened, and the positive control below shows the same
    shape *with* a source sentence still crossing the boundary.
    """
    fake = FakeKAE()
    result = ExtractionResult(
        concepts=[ExtractedConcept(label="Neurali", category="rete",
                                   confidence=0.7)],
        relations=[],
        cleaned_text="Neurali",
    )
    summary = submit_extracted_knowledge(fake, result, source="doc:ia.pdf",
                                         context="doc caricato")

    # Traceability: the record exists and carries everything it carried before.
    cand = list(fake.candidates.all())[0]
    assert cand.context == "doc caricato"
    assert cand.provenance, "provenance must be present on the candidate"
    assert cand.source == "doc:ia.pdf"
    # No evidence existed for the inferred typing → explicit refusal.
    assert summary["nodes_ingested"] == 0
    assert summary["candidates_submitted"] == 0
    assert summary["candidate_ids"] == []
    assert summary["candidates_without_extracted_evidence"] == 1
    assert summary["no_extracted_evidence_ids"]
    assert cand.state == "rejected"
    assert cand.state_reason == "no_extracted_evidence"

    # Positive control: the SAME concept declared by a real sentence is
    # submitted, and still carries provenance — the original intent holds.
    positive = FakeKAE()
    assertive = ExtractionResult(
        concepts=[ExtractedConcept(label="Neurali", category="rete",
                                   confidence=0.7)],
        relations=[ExtractedRelation(
            subject="Neurali", predicate="is_a", object="rete",
            confidence=0.7,
            source_sentence="I Neurali sono una rete.",
        )],
        cleaned_text="I Neurali sono una rete.",
    )
    good = submit_extracted_knowledge(positive, assertive, source="doc:ia.pdf",
                                      context="doc caricato")
    assert good["candidates_submitted"] >= 1
    assert good["candidates_without_extracted_evidence"] == 0
    assert positive.ingest_node_calls == []
    assert positive.ingest_edge_calls == []


def test_duplicate_unlinked_concept_reinforces_not_duplicates():
    fake = FakeKAE()
    result = ExtractionResult(
        concepts=[ExtractedConcept(label="Python", category="linguaggio",
                                   confidence=0.8)],
        relations=[],
        cleaned_text="Python",
    )
    submit_extracted_knowledge(fake, result, source="doc1")
    submit_extracted_knowledge(fake, result, source="doc2")

    assert len(list(fake.candidates.all())) == 1   # deduplicated
    assert fake.ingest_node_calls == []


def test_relation_still_flows_through_candidate():
    fake = FakeKAE()
    from core.knowledge_extraction import ExtractedRelation
    result = ExtractionResult(
        concepts=[ExtractedConcept(label="Python", category="linguaggio",
                                   confidence=0.8)],
        relations=[ExtractedRelation(
            subject="Python", predicate="is_a",
            object="linguaggio di programmazione", confidence=0.8,
            source_sentence="Python e un linguaggio di programmazione.",
        )],
        cleaned_text="Python e un linguaggio di programmazione.",
    )
    summary = submit_extracted_knowledge(fake, result, source="doc")

    assert summary["candidates_submitted"] >= 1
    assert summary["nodes_ingested"] == 0
    assert fake.ingest_node_calls == []
    assert fake.ingest_edge_calls == []
