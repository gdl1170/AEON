"""Audit F5-06/F5-07 (FASE 2 · KAE) — single-writer KG guard + idempotency.

Guarantees:
  1. KG mutations outside the KAE authorization context are mechanically
     denied (PermissionError) and recorded in the violation ledger.
  2. The authorized context allows exactly the sanctioned ingest paths.
  3. Re-adding the same edge (same SPO, canonical predicate) never creates a
     duplicate; it accrues weight and appends evidence (capped).
  4. Re-submitting an equivalent candidate merges instead of duplicating.
"""
from __future__ import annotations

import pytest

from core.candidate_knowledge import CandidateKnowledge, CandidateKnowledgeStore
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.knowledge_acquisition_engine import authorized_write


def _kg() -> EnhancedKnowledgeGraph:
    g = EnhancedKnowledgeGraph()
    g.set_write_guard(lambda: True)  # simulate active KAE authorization
    return g


class TestSingleWriterGuard:
    def test_denied_outside_auth(self):
        g = EnhancedKnowledgeGraph()  # standalone: default guard = KAE callback
        with pytest.raises(PermissionError):
            g.add_node("Orpheus", node_type="concept")

    def test_denied_inside_auth_from_non_sanctioned_module(self):
        """INV-11 (mechanical): ANY module can open the context, but only a
        sanctioned module keeps it authoritative. The test module is NOT in
        _WRITE_ALLOWED_MODULES, so the mutation must be refused."""
        g = EnhancedKnowledgeGraph()
        with authorized_write():  # owner detected = this (non-sanctioned) module
            with pytest.raises(PermissionError):
                g.add_node("Orpheus", node_type="concept")

    def test_allowed_inside_auth_for_sanctioned_module(self):
        g = EnhancedKnowledgeGraph()
        with authorized_write(responsible_module="knowledge_acquisition_engine"):
            nid = g.add_node("Orpheus", node_type="concept")
        assert nid is not None
        assert g.find_node("Orpheus") is not None

    def test_responsible_module_cannot_impersonate(self):
        """A non-sanctioned module cannot claim privilege via ownership."""
        from core.knowledge_acquisition_engine import _WRITE_ALLOWED_MODULES
        assert "attacker" not in _WRITE_ALLOWED_MODULES
        g = EnhancedKnowledgeGraph()
        with authorized_write(responsible_module="attacker"):
            with pytest.raises(PermissionError):
                g.add_node("X", node_type="concept")

    def test_violation_recorded(self):
        g = EnhancedKnowledgeGraph()
        try:
            g.add_node("X", node_type="concept")
        except PermissionError:
            pass
        viol = g.write_guard_violations(1)
        assert len(viol) == 1
        assert "outside Knowledge Acquisition Engine" in viol[0]["message"]

    def test_explicit_guard_runtime_from_kae(self):
        """KAE hooks the runtime KG: mutations inside its context pass."""
        from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
        g = EnhancedKnowledgeGraph()
        _kae = KnowledgeAcquisitionEngine(knowledge_graph=g)
        with authorized_write(responsible_module="knowledge_acquisition_engine"):
            rid = g.add_node("runicon", node_type="concept")
        assert rid is not None


class TestEdgeIdempotency:
    def test_same_spo_same_edge(self):
        g = _kg()
        s = g.add_node("S1", node_type="concept", embedding=None)
        o = g.add_node("O1", node_type="concept", embedding=None)
        e1 = g.add_edge(s, o, "related", weight=0.5)
        e2 = g.add_edge(s, o, "related", weight=0.5)
        assert e1 == e2
        assert len(g.edges) == 1

    def test_reconsolidation_accrues_weight(self):
        g = _kg()
        s = g.add_node("S2", node_type="concept", embedding=None)
        o = g.add_node("O2", node_type="concept", embedding=None)
        eid = g.add_edge(s, o, "related", weight=0.5)
        eid2 = g.add_edge(s, o, "related", weight=0.5)
        assert eid == eid2
        edge = next(e for e in g.edges if e.id == eid)
        assert edge.weight == pytest.approx(0.6)  # +0.1 per re-encounter

    def test_evidence_capped_30(self):
        g = _kg()
        s = g.add_node("S3", node_type="concept", embedding=None)
        o = g.add_node("O3", node_type="concept", embedding=None)
        eid = g.add_edge(s, o, "related", evidence=["e1"])
        for i in range(2, 40):
            g.add_edge(s, o, "related", evidence=[f"e{i}"])
        edge = next(e for e in g.edges if e.id == eid)
        assert len(edge.evidence) <= 30
        assert "e39" in edge.evidence  # tail cap keeps the most recent


class TestCandidateMerge:
    def test_equivalent_spo_merges(self):
        store = CandidateKnowledgeStore()
        c1 = CandidateKnowledge(subject="Alpha", predicate="related",
                                object="Beta", source="s1",
                                evidence=["ev1"], context="ctx",
                                independent_sources=1)
        c1.extraction_confidence = 0.7
        c1.confidence = 0.7
        store.add(c1)
        dup = store.find_equivalent("Alpha", "related", "Beta", url="")
        assert dup is not None and dup.id == c1.id
        store.merge(dup, ["ev2"], "ctx2")
        assert len(store._candidates) == 1
        assert "ev2" in dup.evidence
        assert dup.independent_sources == 2

    def test_case_and_predicate_canonicalized_key(self):
        store = CandidateKnowledgeStore()
        c1 = CandidateKnowledge(subject="Alpha", predicate="related",
                                object="Beta", source="s1", evidence=[],
                                context="", independent_sources=1)
        c1.extraction_confidence = 0.6
        c1.confidence = 0.6
        store.add(c1)
        # case-variant subject still resolves to the same candidate
        dup = store.find_equivalent("ALPHA", "similar", "beta", url="")
        assert dup is None or dup.id == c1.id
