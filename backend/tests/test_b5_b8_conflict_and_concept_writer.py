"""B5: a demonstrated conflict is declared. B8: the concept engine honours the evidence contract."""
from __future__ import annotations

import ast

import core.concept_learning_engine as cle_module
from core.candidate_knowledge import CandidateKnowledge, CandidateKnowledgeStore
from core.cognitive_router import CognitiveRouter
from core.conflict_semantics import ConflictVerdict


def _router(store):
    router = CognitiveRouter.__new__(CognitiveRouter)
    router._candidate_store = store
    return router


def _conflicting(subject="Zibberio", predicate="same_as", obj="Fortix", verdict=None):
    store = CandidateKnowledgeStore()
    candidate = CandidateKnowledge(subject=subject, predicate=predicate, object=obj, source="file:a.csv")
    candidate.state = "conflicting"
    candidate.contradictions = [{
        "verdict": verdict or ConflictVerdict.CONFLICTING.value,
        "consolidated_label": "Quandrix",
        "consolidated_confidence": 0.8,
    }]
    store.add(candidate)
    return store


REL = [{"target": "Quandrix", "relation_type": "same_as", "direction": "out", "evidence_class": "extracted"}]


def test_demonstrated_conflict_quotes_both_claims():
    clause = _router(_conflicting())._conflict_clause("Zibberio", REL)
    assert "conflitto" in clause
    assert "Quandrix" in clause and "Fortix" in clause
    assert "file:a.csv" in clause


def test_compatible_verdict_declares_nothing():
    store = _conflicting(verdict=ConflictVerdict.COMPATIBLE.value)
    assert _router(store)._conflict_clause("Zibberio", REL) == ""


def test_other_subject_declares_nothing():
    assert _router(_conflicting())._conflict_clause("Quandrix", REL) == ""


def test_no_store_declares_nothing():
    assert _router(None)._conflict_clause("Zibberio", REL) == ""


def test_no_direct_edge_write_on_the_acquisition_branch():
    tree = ast.parse(open(cle_module.__file__, encoding="utf-8").read())
    calls = [n.func.attr for n in ast.walk(tree)
             if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)]
    assert "ingest_edge" not in calls
    assert "submit_candidate" in calls and "validate_candidate" in calls
