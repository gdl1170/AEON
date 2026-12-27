"""FASE 2 — KnowledgeStateBuilder (adapter only).

Verifica che l'adapter produca le quattro metriche SEPARATE a partire da
fonti che replicano la catena Extraction -> CandidateStore -> Validation
-> KAE -> KG, ed è rigorosamente read-only.

Baseline attesa (separazione familiarity != consolidation):
  * solo memoria             -> familiarity>0, acquisition==0, consolidation==0
  * candidato pending        -> validation<1,     consolidation==0
  * KG validated             -> acquisition>0,    consolidation>0
  * KnowledgeObject.consolidation==95 NON deve influenzare il KnowledgeState
  * nessuna scrittura su KG/CandidateStore durante la build
"""
from __future__ import annotations

from core.candidate_knowledge import (
    CandidateKnowledge,
    CandidateKnowledgeStore,
)
from core.domain_knowledge import KnowledgeProfile
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.knowledge_acquisition_engine import authorized_write
from core.knowledge_object import KnowledgeObject, KnowledgeObjectStore
from core.knowledge_state import KnowledgeStateBuilder


def _profile(counts=None, sources=None, examples=None, con=0.9):
    return KnowledgeProfile(
        name="python",
        confidence=con,
        consolidation=95.0,
        related_concepts=["for", "loop"],
        sources=sources or [
            {"type": "memoria", "content": "python iterabile",
             "confidence": 0.9, "source": "documento"},
        ],
        examples=examples or ["l = [i for i in range(10)]"],
        counts=counts or {"documenti": 2, "competenze": 0, "vocabolario": 10},
    )


class TestOne_MemoryWithoutValidation:
    def test_familiarity_positive_others_zero(self):
        state = KnowledgeStateBuilder.build("python", profile=_profile(), knowledge_graph=EnhancedKnowledgeGraph())
        assert state.familiarity > 0
        assert state.acquisition == 0
        assert state.validation == 0
        assert state.consolidation == 0


class TestTwo_PendingCandidate:
    def test_validation_less_than_one_and_no_consolidation(self):
        store = CandidateKnowledgeStore()
        store.add(CandidateKnowledge(subject="python", predicate="is_a", object="linguaggio"))
        state = KnowledgeStateBuilder.build("python", profile=_profile(),
                                            candidate_store=store,
                                            knowledge_graph=EnhancedKnowledgeGraph())
        assert state.validation < 1.0
        assert state.consolidation == 0


class TestThree_ValidatedGraph:
    def test_acquisition_and_consolidation_positive(self):
        kg = EnhancedKnowledgeGraph()
        with authorized_write("knowledge_acquisition_engine"):
            n = kg.add_node("python", node_type="linguaggio",
                            embedding=[0.0] * 8, confidence=0.99, source="KAE")
            o = kg.add_node("linguaggio", node_type="classe",
                            embedding=[0.0] * 8, confidence=0.99, source="KAE")
            kg.mark_verified(n)
            kg.mark_verified(o)
            kg.add_edge(n, o, relation_type="is_a",
                        confidence=0.95, source="KAE")
            kg.nodes[n].sources = ["doc/ai/shared/python.rst"]
        state = KnowledgeStateBuilder.build("python", profile=_profile(),
                                            candidate_store=CandidateKnowledgeStore(),
                                            knowledge_graph=kg)
        assert state.acquisition > 0
        assert state.consolidation > 0


class TestFour_KnowledgeObjectIsolation:
    def test_knowledge_object_consolidation_ignored(self):
        obj = KnowledgeObject(
            id="ko_test", title="python", domain="python",
            consolidation=95.0, confidence=0.99, state="consolidata",
        )
        store = KnowledgeObjectStore()
        store.add_or_integrate(obj)
        # nessun KG: il builder NON deve leggere il KnowledgeObject
        state = KnowledgeStateBuilder.build("python", profile=_profile(),
                                            knowledge_graph=EnhancedKnowledgeGraph())
        assert state.consolidation == 0


class TestFive_ReadOnly:
    def test_kg_and_candidates_unchanged(self):
        kg = EnhancedKnowledgeGraph()
        with authorized_write("knowledge_acquisition_engine"):
            a = kg.add_node("a", node_type="c", embedding=[0.0] * 8, source="x")
            kg.mark_verified(a)
        n_before = dict(kg.nodes)
        e_before = list(kg.edges)
        store = CandidateKnowledgeStore()
        store.add(CandidateKnowledge(subject="a", predicate="r", object="b"))
        c_before = store.all()
        KnowledgeStateBuilder.build("a",
                                   profile=_profile(),
                                   candidate_store=store,
                                   knowledge_graph=kg)
        assert kg.nodes == n_before
        assert kg.edges == e_before
        assert store.all() == c_before
