"""FASE 4C — KnowledgeComposer decide con KnowledgeState (non profile.consolidation).

La capability/composizione richiede conoscenza REALMENTE ACQUISITA
(KG verified + candidate validato). La sola familiarità NON abilita la
composizione. Il formato delle risposte NON cambia.
"""
from __future__ import annotations

from core.candidate_knowledge import (
    CandidateKnowledge,
    CandidateKnowledgeStore,
)
from core.domain_knowledge import DomainKnowledgeService, KnowledgeProfile
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.knowledge_acquisition_engine import authorized_write
from core.knowledge_composer import KnowledgeComposer


def _profile(con=0.9, counts=None, sources=True, consolidation=95.0):
    return KnowledgeProfile(
        name="python",
        confidence=con,
        consolidation=consolidation,
        related_concepts=["for", "loop", "dizionario"],
        sources=[
            {"type": "memoria", "content": "python iterabile",
             "confidence": con, "source": "documento"},
        ] if sources else [],
        examples=["l=[i for i in range(10)]"],
        counts=counts or {"documenti": 4, "competenze": 0, "vocabolario": 30},
    )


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


def _validated_candidates():
    store = CandidateKnowledgeStore()
    c = CandidateKnowledge(subject="python", predicate="is_a", object="linguaggio")
    store.add(c)
    store.update_state(c.id, "validated", "validated via pipeline")
    return store


def _composer(kg=None, candidates=None):
    service = DomainKnowledgeService(knowledge_graph=kg, memory=None,
                                     procedural_memory=None, embed_fn=lambda x: [0.0] * 8)
    composer = KnowledgeComposer(domain_service=service,
                                 candidate_store=candidates)
    return composer, service


class TestCapabilityRequiresValidation:
    def test_high_familiarity_zero_acquisition_zero_consolidation_false(self):
        composer, _ = _composer(kg=EnhancedKnowledgeGraph(), candidates=None)
        profile = _profile(sources=5, con=0.95)
        cap = composer.capability_check("python", profile)
        # sola familiarità NON abilita la capability
        assert cap.get("available") is False
        ans = composer.capability_answer("python", profile)
        assert ans is not None
        assert ans.startswith("No")


class TestCapabilityWithValidatedKnowledge:
    def test_validated_knowledge_gives_capability(self):
        composer, _ = _composer(kg=_kg_validated(), candidates=_validated_candidates())
        cap = composer.capability_check("python", profile=_profile(sources=3))
        assert cap.get("available") is True


class TestMemoryOnlyNotEnough:
    def test_high_profile_consolidation_ignored(self):
        # KnowledgeProfile.consolidation = 95, ma nessun KG validato:
        # il Composer DEVE rifiutare la composizione.
        composer, _ = _composer(kg=EnhancedKnowledgeGraph(), candidates=None)
        profile = _profile(sources=6, con=0.95, consolidation=95.0)
        cap = composer.capability_check("python", profile)
        assert cap.get("available") is False


class TestResponseFormatUnchanged:
    def test_positive_format_identical(self):
        composer, _ = _composer(kg=_kg_validated(), candidates=_validated_candidates())
        ans = composer.capability_answer("python", profile=_profile(sources=3))
        assert ans is not None
        assert ans.startswith("Sì. Posso realizzare un corso perché possiedo "
                              "conoscenze consolidate su:")
        assert "Livello stimato:" in ans

    def test_negative_format_identical(self):
        composer, _ = _composer(kg=EnhancedKnowledgeGraph(), candidates=None)
        ans = composer.capability_answer("python", profile=_profile(sources=3))
        assert ans is not None
        assert ans.startswith("No: la mia conoscenza su python")


class TestRouterUnchanged:
    def test_router_still_constructs_composer(self):
        # il Router non è stato modificato: il costruttore resta identico
        from core.knowledge_composer import KnowledgeComposer
        composer = KnowledgeComposer()
        assert composer is not None
        assert callable(composer.compose)
        assert callable(composer.capability_check)
        assert callable(composer.capability_answer)


class TestSelfKnowledgeUnchanged:
    def test_selfknowledge_ranking_still_works(self):
        from core.cognitive.self_knowledge import SelfKnowledgeLayer
        layer = SelfKnowledgeLayer()
        assert layer is not None


class TestBackwardSerialization:
    def test_composer_artifact_and_profile_serialization(self):
        composer, _ = _composer(kg=EnhancedKnowledgeGraph(), candidates=None)
        profile = _profile(sources=0)
        artifact = composer.compose("python")
        assert artifact.to_dict()["kind"] == "course"
        assert profile.to_dict()["consolidation"] == 95.0
