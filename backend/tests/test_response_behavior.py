"""FASE 0/4C — Comportamento delle response router/composer.

Baseline router + formato Composer:

  * `KnowledgeComposer.capability_answer`: formato "Sì. Posso realizzare..."
    / "No: la mia conoscenza..." — da FASE 4C la decisione dipende da
    KnowledgeState (KG validated), non più dalla sola memoria;
  * il percorso di query (modalità query) NON modifica lo stato del sistema.
"""
# Esecuzione di test che non voglia installare la vera engine/model → isolation
from __future__ import annotations

import pytest

import numpy as np


class TestKnowledgeObjectFileStable:
    """Il file non deve cambiare struttura tra una esecuzione e l'altra."""

    def test_file_importable(self):
        import importlib.util
        from core.knowledge_composer import KnowledgeComposer
        spec = importlib.util.find_spec("core.knowledge_composer")
        assert spec is not None
        assert KnowledgeComposer is not None


def test_capability_answer_positive_when_validated():
    """FASE 4C: la capability richiede conoscenza REALLY acquisita (KG
    verified + candidate validato). Il formato 'Sì. Posso realizzare...'
    resta identico; è cambiato SOLO il criterio decisionale."""
    from core.competence_engine import CompetenceEngine
    from core.domain_knowledge import DomainKnowledgeService, KnowledgeProfile
    from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
    from core.knowledge_acquisition_engine import authorized_write
    from core.knowledge_composer import KnowledgeComposer
    from core.candidate_knowledge import (
        CandidateKnowledge,
        CandidateKnowledgeStore,
    )

    kg = EnhancedKnowledgeGraph()
    with authorized_write():
        n = kg.add_node("python", node_type="linguaggio",
                        embedding=[0.0] * 8, confidence=0.99, source="KAE")
        o = kg.add_node("linguaggio", node_type="classe",
                        embedding=[0.0] * 8, confidence=0.99, source="KAE")
        kg.mark_verified(n)
        kg.mark_verified(o)
        kg.add_edge(n, o, relation_type="is_a", confidence=0.95, source="KAE")
        kg.nodes[n].sources = ["doc/knowledge/python.rst"]
    candidates = CandidateKnowledgeStore()
    c = CandidateKnowledge(subject="python", predicate="is_a", object="linguaggio")
    candidates.add(c)
    candidates.update_state(c.id, "validated", "validated")

    profile = KnowledgeProfile(
        name="python",
        confidence=0.9,
        consolidation=90.0,
        related_concepts=["for", "dizionario", "loop"],
        relations=[{"source": "a", "relation": "concatena", "target": "b"}],
        sources=[{"type": "procedura", "content": "p", "confidence": 0.8}],
        examples=["l=[i for i in range(10)]"],
        definition="posso scrivere codice",
    )
    service = DomainKnowledgeService(knowledge_graph=kg, memory=None,
                                     procedural_memory=None, embed_fn=lambda x: [0.0] * 8)
    composer = KnowledgeComposer(domain_service=service,
                                 competence_engine=CompetenceEngine(),
                                 candidate_store=candidates)
    answer = composer.capability_answer("python", profile)
    assert answer is not None
    assert answer.startswith("Sì. Posso realizzare") or \
           "Sì. Posso realizzare" in answer
    assert "Livello stimato" in answer


def test_capability_answer_honest_refusal_on_poor_profile():
    from core.knowledge_composer import KnowledgeComposer
    from core.domain_knowledge import KnowledgeProfile

    poor = KnowledgeProfile(
        name="sconosciuto",
        confidence=0.1,
        consolidation=8.0,
        related_concepts=[], relations=[], examples=[], definition="",
    )
    composer = KnowledgeComposer()
    answer = composer.capability_answer("sconosciuto", poor)
    assert answer is not None
    assert answer.startswith("No: la mia conoscenza")


def test_cognitive_router_query_does_not_write_graph(tmp_path):
    """Il routing (mode='query') NON deve mutare il KnowledgeGraph né la
    CandidateStore: free tt del response path (solo letture)."""
    from core.cognitive_router import CognitiveRouter
    import numpy as np

    router = CognitiveRouter()
    emb = np.zeros(384)

    # snapshot del KG (se presente) e della candidate store non deve cambiare
    kg_before = len(router._kg.nodes) if router._kg is not None else None
    result = router.process("cosa conosci di python?", emb, mode="query")
    # nessun errore; il percorso resta in sola lettura
    if kg_before is not None:
        assert len(router._kg.nodes) == kg_before
    assert result is not None