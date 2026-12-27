import sys

sys.path.insert(0, '.')

import numpy as np

from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.knowledge_acquisition_engine import authorized_write
from core.knowledge_consolidation import (
    CANDIDATE_MAX,
    SHORT_TERM_MAX,
    KnowledgeConsolidationSystem,
    MemoryTier,
)


def _graph_with(conf: float):
    g = EnhancedKnowledgeGraph()
    with authorized_write("knowledge_acquisition_engine"):
        g.add_node("Python", node_type="language", embedding=np.zeros(8), confidence=conf)
    return g


class TestTiers:
    def test_tier_mapping(self):
        c = KnowledgeConsolidationSystem()
        assert c.tier_for(0.2) == MemoryTier.CANDIDATE
        assert c.tier_for(0.49) == MemoryTier.CANDIDATE
        assert c.tier_for(0.5) == MemoryTier.SHORT_TERM
        assert c.tier_for(0.65) == MemoryTier.SHORT_TERM
        assert c.tier_for(0.8) == MemoryTier.SHORT_TERM
        assert c.tier_for(0.81) == MemoryTier.LONG_TERM

    def test_confidence_only_tier(self):
        c = KnowledgeConsolidationSystem()
        assert c.tier_for(c.score(confidence=0.4)) == MemoryTier.CANDIDATE
        assert c.tier_for(c.score(confidence=0.7)) == MemoryTier.SHORT_TERM

    def test_high_confidence_without_confirmation_is_short_term(self):
        c = KnowledgeConsolidationSystem()
        assert c.score(confidence=0.9) <= SHORT_TERM_MAX


class TestBoost:
    def test_sources_uses_connections_verification_grow_score(self):
        c = KnowledgeConsolidationSystem()
        g = _graph_with(0.9)
        n = g.find_node("Python")
        base = c.update_node(n, g)
        assert base == MemoryTier.SHORT_TERM
        for i in range(3):
            c.boost(n, g, source=f"src{i}.md")
        with authorized_write("knowledge_acquisition_engine"):
            for i in range(12):
                g.record_usage(n.id)
            g.add_edge(n.id, g.add_node("Funzione", embedding=np.zeros(8)), "has")
            g.mark_verified(n.id)
        final = c.update_node(n, g)
        assert final == MemoryTier.LONG_TERM
        assert n.consolidation_score > CANDIDATE_MAX

    def test_score_bounds(self):
        c = KnowledgeConsolidationSystem()
        assert c.score(confidence=2.0, sources=99) <= 1.0
        assert c.score(confidence=-1.0) >= 0.0


class TestStats:
    def test_tier_stats(self):
        c = KnowledgeConsolidationSystem()
        g = EnhancedKnowledgeGraph()
        with authorized_write("knowledge_acquisition_engine"):
            g.add_node("A", embedding=np.zeros(8), confidence=0.3)
            g.add_node("B", embedding=np.zeros(8), confidence=0.7)
            g.add_node("C", embedding=np.zeros(8), confidence=0.95)
            for nid, node in list(g.nodes.items()):
                c.update_node(node, g)
            for i in range(3):
                c.boost(g.find_node("C"), g, source=f"s{i}.md")
            g.add_edge(g.find_node("C").id, g.add_node("D", embedding=np.zeros(8), confidence=0.9), "has")
            c.update_node(g.find_node("C"), g)
            c.update_node(g.find_node("D"), g)
        stats = c.tier_stats(g)
        assert stats["candidate"] == 1
        assert stats["short_term"] == 2
        assert stats["long_term"] == 1
        summary = c.summary(g)
        assert summary["total_concepts"] == 4
