"""Candidate flow regression: submit_extracted_knowledge populates the
CandidateKnowledgeStore with provenance and does NOT touch the Knowledge Graph
until validation happens elsewhere (phase 1 repair).
"""
from __future__ import annotations

from core.candidate_knowledge import CandidateKnowledgeStore
from core.knowledge_extraction import (
    ExtractedConcept,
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
    fake = FakeKAE()
    result = ExtractionResult(
        concepts=[ExtractedConcept(label="Neurali", category="rete",
                                   confidence=0.7)],
        relations=[],
        cleaned_text="Neurali",
    )
    summary = submit_extracted_knowledge(fake, result, source="doc:ia.pdf",
                                         context="doc caricato")

    cand = list(fake.candidates.all())[0]
    assert summary["candidates_submitted"] == 1
    assert summary["nodes_ingested"] == 0
    assert cand.context == "doc caricato"
    assert cand.provenance, "provenance must be present on the candidate"
    assert cand.source == "doc:ia.pdf"
    assert cand.state == "pending"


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