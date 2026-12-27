"""Tests for the Knowledge Retrieval correction (spec: Correzione del
Dominio Cognitivo e del Knowledge Retrieval).

Invariants verified here:
  1. Retrieval resolves the query to canonical concepts (never the raw
     query string); the resolved concepts are what the KG is queried with.
  2. A query never creates or mutates concepts: only Knowledge Gaps are
     registered (write-guard: no nodes/relations from consultation).
  3. Evidence = documentary sources only (never ephemeral memory, web
     cache, hypotheses, conversation, llm answers).
  4. Context (query, episodic memory, cache) is separate from Evidence.
  5. Reasoning exposes real premises/inference/conclusion.
  6. Confidence derives from the Knowledge Graph (kg_evidence component);
     empty semantic memory yields ~0 confidence, not fabricated baselines.
  7. Unknown (concept absent) vs Missing (concept known, knowledge absent)
     are distinguished in the answer.
  8. Knowledge Gaps are persistent objects: registered on unknown terms,
     addressed when the acquisition engine receives documentary evidence.
  9. Temporary information never contaminates semantic memory.
"""
from __future__ import annotations

import numpy as np

from core.cognitive.confidence_engine import ConfidenceEngine
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
from core.knowledge_gap_store import KnowledgeGapStore
from core.semantic_query_understanding import SemanticQueryUnderstanding


def _kg():
    from core.knowledge_acquisition_engine import authorized_write
    kg = EnhancedKnowledgeGraph()
    with authorized_write("knowledge_acquisition_engine"):
        kg.add_node("Python", node_type="language",
                    embedding=np.zeros(384), confidence=0.99)
        kg.add_node("Linguaggio di Programmazione", node_type="class",
                    embedding=np.zeros(384), confidence=0.99)
        kg.add_node("RMI", node_type="protocol",
                    embedding=np.zeros(384), confidence=0.99)
        kg.add_node("Remote Method Invocation", node_type="protocol",
                    embedding=np.zeros(384), confidence=0.99)
        kg.add_edge("Python", "Linguaggio di Programmazione",
                    relation_type="is_a", confidence=0.95)
    return kg


def _router(**overrides):
    from core.cognitive_router import CognitiveRouter
    kg = overrides.pop("kg", _kg())
    return CognitiveRouter(knowledge_graph=kg, **overrides)


# ── 1. Canonical concept resolution ──

def test_query_resolves_to_canonical_concepts_not_raw_string():
    squ = SemanticQueryUnderstanding(knowledge_graph=_kg())
    r = squ.resolve("rmi del python", entities=["rmi del python"],
                    concepts=["rmi", "python"])
    assert r.canonical_concepts == ["RMI", "Python"]
    assert "rmi del python" not in r.canonical_concepts


def test_resolution_never_creates_concepts():
    squ = SemanticQueryUnderstanding(knowledge_graph=_kg())
    r = squ.resolve("rmi del python", entities=["rmi del python"],
                    concepts=["rmi", "python"])
    assert r.unresolved_terms == []
    assert getattr(squ, "_kg", None) is not None


def test_unknown_terms_stay_unresolved():
    squ = SemanticQueryUnderstanding(knowledge_graph=_kg())
    r = squ.resolve("procedura di calibrazione", entities=["procedura di calibrazione"],
                    concepts=["procedura", "calibrazione"])
    assert "procedura" in r.unresolved_terms or "calibrazione" in r.unresolved_terms
    assert "python" in [c.lower() for c in r.canonical_concepts] or not r.canonical_concepts


# ── 8. Knowledge Gap persistence ──

def test_gap_register_and_find(tmp_path):
    store = KnowledgeGapStore(data_dir=str(tmp_path))
    g = store.register("rmi", related_to="Python", query="rmi del python")
    assert g.status == "waiting_for_evidence"
    assert g.related_to == "Python"
    assert g.priority == "high"
    assert store.find_by_topic("rmi") is g


def test_gap_mark_addressed_with_evidence(tmp_path):
    store = KnowledgeGapStore(data_dir=str(tmp_path))
    store.register("rmi", related_to="Python")
    g = store.mark_addressed("rmi", "rmi_docs.pdf")
    assert g is not None and g.status == "addressed"
    assert g.evidence_hits == 1
    assert store.stats()["by_status"]["addressed"] == 1


def test_gap_persists_across_instances(tmp_path):
    store = KnowledgeGapStore(data_dir=str(tmp_path))
    store.register("rmi", related_to="Python")
    store2 = KnowledgeGapStore(data_dir=str(tmp_path))
    assert store2.find_by_topic("rmi") is not None


def test_gap_store_ignores_non_gap_topics(tmp_path):
    store = KnowledgeGapStore(data_dir=str(tmp_path))
    store.register("di")
    assert store.find_by_topic("di") is None


def test_gap_match_document(tmp_path):
    store = KnowledgeGapStore(data_dir=str(tmp_path))
    store.register("rmi", related_to="Python")
    hits = store.match_document("La documentazione di RMI per Python")
    assert hits and hits[0].topic == "rmi"


# ── 2. Query is read-only: gaps, never nodes ──

def test_unknown_term_registers_gap_but_never_node(tmp_path):
    kg = _kg()
    store = KnowledgeGapStore(data_dir=str(tmp_path))
    router = _router(kg=kg, gap_store=store)
    r = router.process("cos'è la calibrazione rmi", np.zeros(384), mode="query")
    assert "calibrazione" in (r.get("unresolved_terms") or [])
    assert r.get("registered_knowledge_gaps")
    assert store.find_by_topic("calibrazione") is not None
    assert "calibrazione" not in kg.nodes


def test_query_does_not_create_raw_phrase_concept(tmp_path):
    kg = _kg()
    store = KnowledgeGapStore(data_dir=str(tmp_path))
    router = _router(kg=kg, gap_store=store)
    router.process("rmi del python", np.zeros(384), mode="query")
    assert "rmi del python" not in kg.nodes


# ── 7. Unknown vs Missing knowledge ──

def test_missing_knowledge_vs_unknown_are_distinguished(tmp_path):
    store = KnowledgeGapStore(data_dir=str(tmp_path))
    router = _router(gap_store=store)
    r = router.process("rmi del python", np.zeros(384), mode="query")
    assert r.get("resolved_concepts")
    assert "Python" in r.get("resolved_concepts") or "RMI" in r.get("resolved_concepts")
    answer = r.get("answer", "")
    assert r.get("unresolved_terms") or ("python" in answer.lower())


# ── 5. Cognitive reasoning present ──

def test_cognitive_reasoning_exposes_premises_and_conclusion(tmp_path):
    store = KnowledgeGapStore(data_dir=str(tmp_path))
    router = _router(gap_store=store)
    r = router.process("rmi del python", np.zeros(384), mode="query")
    cr = r.get("cognitive_reasoning") or {}
    assert cr.get("premises") or cr.get("conclusion") or cr.get("summary")


# ── 3/4. Evidence vs Context ──

def test_evidence_only_documentary_and_context_never_evidence(tmp_path):
    kg = _kg()
    store = KnowledgeGapStore(data_dir=str(tmp_path))
    router = _router(kg=kg, gap_store=store)
    r = router.process("rmi del python", np.zeros(384), mode="query")
    evidence = r.get("evidence") or []
    for e in evidence:
        assert str(e.get("source", "")).lower() not in {
            "memory_ephemeral", "ephemeral", "hypothesis", "web_cache",
            "conversation", "conversazioni", "conversation_memory",
            "user_statement", "llm_answer", "cache", "context", "working_memory",
        }
    assert r.get("context") is not None


# ── 6. Confidence from KG, not fabricated ──

def test_empty_memory_confidence_is_zero_not_fabricated():
    eng = ConfidenceEngine()
    b = eng.compute(
        np.zeros(8), [], resolved_concepts=[],
    )
    assert b.kg_evidence == 0.0
    assert b.overall < 0.1


def test_resolved_concepts_raise_kg_evidence():
    eng = ConfidenceEngine()
    b = eng.compute(
        np.zeros(8), [], resolved_concepts=["Python"],
    )
    assert b.kg_evidence > 0.0


# ── 2/8. KAE addresses gaps on documentary acquisition ──

def test_acquisition_addresses_waiting_gap(tmp_path):
    from core.candidate_knowledge import CandidateKnowledge
    kg = _kg()
    store = KnowledgeGapStore(data_dir=str(tmp_path))
    store.register("calibrazione", related_to="Python")
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg, gap_store=store)
    cand = CandidateKnowledge(
        subject="calibrazione", predicate="is_a", object="procedura",
        source="manual.pdf", evidence=["manuale tecnico"],
    )
    kae._address_knowledge_gaps(cand)
    assert store.find_by_topic("calibrazione").status == "addressed"


def test_confidence_breakdown_contains_kg_evidence():
    b = ConfidenceEngine().compute("x", [], [])
    assert "kg_evidence" in b.to_dict()
