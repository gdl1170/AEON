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
    fake = FakeKAE()
    result = _single_concept_result()

    summary = submit_extracted_knowledge(fake, result, source="doc")

    assert summary["nodes_ingested"] == 0
    assert summary["candidates_submitted"] == 1
    assert fake.ingest_node_calls == []           # no direct KG write
    assert fake.ingest_edge_calls == []           # no direct edge write
    assert len(list(fake.candidates.all())) == 1  # store populated
    cand = list(fake.candidates.all())[0]
    assert cand.state == "pending"
    assert cand.predicate == "is_a"
    assert cand.subject == "Python"


# Test A2 — current extractor behaviour is frozen (extractor untouched this phase)
def test_current_extractor_single_word_frozen():
    """Document current behaviour: single capitalized words are NOT extracted
    yet. Extractor changes are explicitly out of scope in phase 1."""
    result = extract_knowledge(
        "Python e un linguaggio di programmazione interpretato ad alto livello.",
        source="test",
    )
    assert len(result.concepts) == 0


# Test B — multi-word concept (i.e. 'intelligenza artificiale')
def test_multiword_concept_reaches_candidate_without_bypass():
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
    # every extracted concept must be represented in the store as a candidate
    assert summary["candidates_submitted"] >= len(result.concepts)
    store_subjects = {c.subject for c in fake.candidates.all()}
    for concept in result.concepts:
        assert concept.label in store_subjects