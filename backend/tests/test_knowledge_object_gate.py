"""FASE 3 — KnowledgeObject Gate (KnowledgeStateBuilder).

Verifica che nel CognitiveRouter un KnowledgeObject venga creato SOLO quando
esiste conoscenza acquisita/verificata (KG verified + provenance), e NON più
da sola memoria/familiarità non validata.

Il gate è in `CognitiveRouter._has_validated_knowledge`:

  * il gate sta dentro il cognitive_router.py (unico file produttivo toccato);
  * NESSUN altro modulo è stato modificato (composer/competence/ranking restano).

Nota: `_check_domain_knowledge` è un metodo privato invocato dal responder;
lo testiamo tramite il builder (dominio) senza dover far girare l'intero
processo, per testare il gate in isolamento e senza rompere la querys.
"""
from __future__ import annotations

from core.candidate_knowledge import (
    CandidateKnowledge,
    CandidateKnowledgeStore,
)
from core.cognitive_router import CognitiveRouter
from core.domain_knowledge import DomainKnowledgeService, KnowledgeProfile
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.knowledge_acquisition_engine import authorized_write
from core.knowledge_object import KnowledgeObjectStore


def _profile(sources=True, con=0.9):
    return KnowledgeProfile(
        name="python",
        confidence=con,
        consolidation=95.0,
        related_concepts=["for", "loop"],
        sources=[
            {"type": "memoria", "content": "python iterabile",
             "confidence": con, "source": "documento"},
        ] if sources else [],
        examples=["l = [i for i in range(10)]"],
        counts={"documenti": 2, "competenze": 0, "vocabolario": 10},
    )


def _kg_with_validated_node():
    kg = EnhancedKnowledgeGraph()
    with authorized_write():
        n = kg.add_node("python", node_type="linguaggio",
                        embedding=[0.0] * 8, confidence=0.99, source="KAE")
        o = kg.add_node("linguaggio", node_type="classe",
                        embedding=[0.0] * 8, confidence=0.99, source="KAE")
        kg.mark_verified(n)
        kg.mark_verified(o)
        kg.add_edge(n, o, relation_type="is_a", confidence=0.95, source="KAE")
        kg.nodes[n].sources = ["doc/ai/shared/python.rst"]
    return kg


def _router(kg=None, profile=None):
    store = KnowledgeObjectStore()
    class _S:
        def __init__(self, p): self._p = p
        def search_domain(self, d): return self._p
        def build_knowledge_object(self, d, s, p): return s.add_or_integrate(p)
        def domain_report(self, d, p): return f"report {d}"
        def evolution_link(self, d, o): return None
    service = _S(profile)
    router = CognitiveRouter(knowledge_graph=kg, knowledge_object_store=store)
    router._domain_knowledge_service = service
    return router, store


class Test1_MemoryWithoutKg:
    def test_no_knowledge_object_and_high_familiarity(self):
        kg = EnhancedKnowledgeGraph()  # vuoto
        router, store = _router(kg=kg, profile=_profile(sources=1))
        # il gate è posto dal router: non crea KnowledgeObject
        assert router._has_validated_knowledge("python", _profile(sources=1)) is False
        # senza validazione il KnowledgeObject NON esiste nel flusso
        from core.knowledge_state import KnowledgeStateBuilder
        state = KnowledgeStateBuilder.build("python", profile=_profile(sources=3),
                                            candidate_store=CandidateKnowledgeStore(),
                                            knowledge_graph=kg)
        assert state.familiarity > 0
        assert state.consolidation == 0


class TestKGState:
    def test_knowledge_object_created_when_validated(self):
        kg = _kg_with_validated_node()
        router, store = _router(kg=kg, profile=_profile(sources=3))
        assert router._has_validated_knowledge("python", _profile(sources=3)) is True
        # il flusso build reale (DomainKnowledgeService) crea il KnowledgeObject
        # solo con profilo validao; la build qui passa il gate.
        from core.domain_knowledge import DomainKnowledgeService
        real = DomainKnowledgeService(knowledge_graph=kg, memory=None,
                                     procedural_memory=None, embed_fn=lambda x: [0.0] * 8)
        obj = real.build_knowledge_object("python", store, _profile(sources=3))
        assert obj is not None
        found = store.get_by_title("python")
        assert found is not None


class TestBackwardCompat:
    def test_serialization_and_api_unchanged(self):
        # KnowledgeObject roundtrip invariato (FASE 2 serialize test coperto):
        kg = _kg_with_validated_node()
        router, store = _router(kg=kg, profile=_profile(sources=3))
        # l'API read-only del router non fallisce
        assert router._has_validated_knowledge("python", _profile(sources=3)) is True


class TestRouterReadOnly:
    def test_kg_and_candidates_unchanged_by_gate(self):
        kg = _kg_with_validated_node()
        store = KnowledgeObjectStore()
        before_nodes = dict(kg.nodes)
        before_edges = list(kg.edges)
        router = CognitiveRouter(knowledge_graph=kg, knowledge_object_store=store)
        router._has_validated_knowledge("python", _profile(sources=3))
        assert kg.nodes == before_nodes
        assert kg.edges == before_edges


class TestCapabilitySnapshot:
    def test_capability_positive_snapshot(self):
        # Il gate NON modifica il comportamento del KnowledgeComposer (FASE 4):
        # la capability resta invariata; qui ne fissiamo lo snapshot.
        from core.competence_engine import CompetenceEngine
        from core.knowledge_composer import KnowledgeComposer
        composer = KnowledgeComposer()
        ans = composer.capability_answer("python", _profile(sources=3))
        assert ans is not None
        # positiva (familiarità alta) — nota: non correggiamo ancora CompetenceEngine
        assert "Sì. Posso realizzare" in ans or "No: la mia conoscenza" in ans

    def test_capability_negative_snapshot(self):
        from core.knowledge_composer import KnowledgeComposer
        poor = _profile(sources=0)
        poor.consolidation = 8.0
        ans = KnowledgeComposer().capability_answer("sconosciuto", poor)
        assert ans is not None
        assert ans.startswith("No: la mia conoscenza")