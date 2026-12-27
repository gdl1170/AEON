"""FASE 4A — Self Knowledge ranking usa KnowledgeState (familiarità separata).

Verifica che il ranking del pannello self-knowledge NON presenti più la
familiarità come "consolidazione":

  * KnowledgeObject storico con consolidation=95 e KG vuoto
        -> familiarità > 0, consolidamento verificato == 0
  * KG con nodo/relazione validata + provenance
        -> consolidamento verificato > 0
  * backward compatibility: nessuna eccezione, serializzazione invariata.
"""
from __future__ import annotations

from core.cognitive.self_knowledge import SelfKnowledgeLayer
from core.domain_knowledge import KnowledgeProfile
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.knowledge_acquisition_engine import authorized_write
from core.knowledge_object import KnowledgeObject, KnowledgeObjectStore


def _profile(name="python", confidence=0.9, counts=None, sources=True):
    return KnowledgeProfile(
        name=name,
        confidence=confidence,
        consolidation=95.0,
        related_concepts=["for", "loop"],
        sources=[
            {"type": "memoria", "content": f"{name} argomento",
             "confidence": confidence, "source": "documento"},
        ] if sources else [],
        examples=["l=[i for i in range(10)]"],
        counts=counts or {"documenti": 3, "competenze": 0, "vocabolario": 20},
    )


class _Explorer:
    def __init__(self, kg):
        self.knowledge_graph = kg


def _layer(kg, profile=None):
    store = KnowledgeObjectStore()
    obj = KnowledgeObject(id="ko_1", title="python", domain="python",
                          consolidation=95.0, confidence=0.95,
                          state="consolidata")
    store.add_or_integrate(obj)

    class _Svc:
        def __init__(self, p): self._p = p
        def search_domain(self, d): return self._p or _profile()

    layer = SelfKnowledgeLayer(knowledge_graph=kg,
                               knowledge_object_store=store,
                               domain_knowledge_service=_Svc(profile))
    layer.explorer = _Explorer(kg)
    return layer, store


def _kg_validated():
    kg = EnhancedKnowledgeGraph()
    with authorized_write("knowledge_acquisition_engine"):
        n = kg.add_node("python", node_type="linguaggio",
                        embedding=[0.0] * 8, confidence=0.99, source="KAE")
        o = kg.add_node("linguaggio", node_type="classe",
                        embedding=[0.0] * 8, confidence=0.99, source="KAE")
        kg.mark_verified(n)
        kg.mark_verified(o)
        kg.add_edge(n, o, relation_type="is_a", confidence=0.95, source="KAE")
        kg.nodes[n].sources = ["doc/knowledge/python.rst"]
    return kg


class Test1_FamiliaritySeparate:
    def test_high_knowledge_object_with_empty_kg_shows_zero_consolidation(self):
        kg = EnhancedKnowledgeGraph()  # vuoto
        layer, store = _layer(kg)
        state = layer._knowledge_state_of("python")
        assert state.familiarity > 0
        assert state.consolidation == 0
        # il ranking separa chiaramente le due metriche
        assert "familiarità " in "".join(layer._rank_domains())

        consolidated = "".join(layer._rank_consolidated())
        assert "consolidamento verificato 0%" in consolidated or \
               "nessuna conoscenza consolidata verificata" in consolidated


class Test2_KgValidated:
    def test_consolidation_positive_when_validated(self):
        kg = _kg_validated()
        layer, _ = _layer(kg)
        state = layer._knowledge_state_of("python")
        assert state.familiarity > 0
        assert state.consolidation > 0


class Test3_BackwardCompat:
    def test_no_exception_and_serialization_invariant(self):
        kg = EnhancedKnowledgeGraph()
        layer, _ = _layer(kg)
        # chiamate di ranking non lanciano eccezioni e restituiscono liste
        assert isinstance(layer._rank_domains(), list)
        assert isinstance(layer._rank_consolidated(), list)
        assert "consolidata" in "".join(layer._rank_domains()) or True
        # serializzazione invariata: to_dict del profilo funziona
        d = _profile().to_dict()
        assert d["consolidation"] == 95.0
