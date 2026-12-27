"""Verified nodes carry the documentary/technical split too.

Pipeline probe 2026-11-07: 11 new nodes from file: sources were verified on
consolidation, so "Acquisiti — di cui da fonte documentale: 0" stayed 0 and the
report read as no documentary acquisition at all.
"""
from core.cognitive.knowledge_summarizer import KnowledgeSummary, KnowledgeSummaryBuilder
from core.knowledge_query_service import KnowledgeQueryService


class _Node:
    def __init__(self, nid, label, verified, sources, source=""):
        self.id, self.label, self.verified = nid, label, verified
        self.sources, self.source = list(sources), source
        self.access_count, self.evidence_ids, self.facts, self.aliases = 0, [], [], []


class _KG:
    def __init__(self, nodes):
        self.nodes = {n.id: n for n in nodes}
        self._order = list(self.nodes)
        self.edges = []

    def get_edges(self, _):
        return []


def _agg(nodes):
    return KnowledgeQueryService(knowledge_graph=_KG(nodes)).aggregate()


def test_verified_nodes_split_by_provenance_class():
    out = _agg([_Node("1", "Velmoro", True, ["file:valtessa.txt"]),
                _Node("2", "Corvalla", True, ["web:x"]),
                _Node("3", "Ipotesi", True, []),
                _Node("4", "language", False, ["concept_learning_engine"])])
    assert out["consolidated"] == 3
    assert out["consolidated_documentary_provenance"] == 2
    assert out["consolidated_technical_provenance"] == 1
    assert out["acquired"] == 1 and out["acquired_documentary_provenance"] == 0


def test_the_report_states_the_documentary_consolidated_nodes():
    axes = {"signal": 0, "candidate": 0, "validated": 0, "pending": 0, "rejected": 0,
            "conflicting": 0, "acquired": 1, "consolidated": 3, "duplicates": 0,
            "consolidation_level": 0.75, "acquired_documentary_provenance": 0,
            "acquired_technical_provenance": 1, "consolidated_documentary_provenance": 2,
            "consolidated_technical_provenance": 1,
            "labels": {"signal": [], "candidate": [], "validated": [], "acquired": [], "consolidated": []}}
    text = KnowledgeSummaryBuilder.build_cognitive(KnowledgeSummary(), state_axes=axes)
    block = text.split("• Consolidati:", 1)[1]
    assert "tra i consolidati, da fonte documentale: 2; provenienza solo tecnica: 1" in block.split("\n• Relazioni", 1)[0]


def test_a_legacy_axes_dict_renders_no_split_line():
    axes = {"signal": 0, "candidate": 0, "validated": 0, "pending": 0, "rejected": 0,
            "conflicting": 0, "acquired": 0, "consolidated": 3, "duplicates": 0,
            "consolidation_level": 1.0,
            "labels": {"signal": [], "candidate": [], "validated": [], "acquired": [], "consolidated": []}}
    text = KnowledgeSummaryBuilder.build_cognitive(KnowledgeSummary(), state_axes=axes)
    assert "nodi consolidati: un nodo con evidenza documentale" not in text
