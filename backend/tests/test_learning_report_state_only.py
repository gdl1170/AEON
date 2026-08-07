"""COSA HO APPRESO report — 'knowledge state only' consumer tests.

The report must read its consolidation/validation/acquisition axes EXCLUSIVELY
from KnowledgeState/KnowledgeQueryService, never from SemanticMemory or
KnowledgeObject.consolidation. These tests lock that contract:

  1. Memory-derived consolidated items are ignored when the KnowledgeState
     has no validation/acquisition/consolidation.
  2. A candidate store full of in-flight candidates never turns into
     'Conoscenze consolidate' when validated_count == 0.
  3. Only KG-verified (validated + acquired) knowledge renders the
     'Conoscenze consolidate' section.
"""

from core.cognitive.knowledge_summarizer import (
    KnowledgeSummary,
    KnowledgeSummaryBuilder,
)
from core.knowledge_query_service import KnowledgeQueryService


class _Node:
    def __init__(self, nid, label, verified=False, sources=None, access_count=0):
        self.id = nid
        self.label = label
        self.verified = verified
        self.sources = sources or []
        self.access_count = access_count


class _KG:
    def __init__(self, nodes):
        self.nodes = {n.id: n for n in nodes}
        self._order = [n.id for n in nodes]
        self._node_index = {n.label.lower(): n.id for n in nodes}


class _Candidate:
    def __init__(self, cid, subject, state="pending"):
        self.id = cid
        self.subject = subject
        self.state = state


class _Store:
    def __init__(self, candidates):
        self._items = candidates

    def all(self):
        return self._items


def _summary(consolidated_knowledge=None):
    return KnowledgeSummary(
        new_concepts=[
            {"label": "intelligenza artificiale", "confidence": 0.6,
             "is_emergent": False},
            {"label": "reti neurali", "confidence": 0.45, "is_emergent": True},
        ],
        new_relations=[
            {"source": "intelligenza artificiale", "relation": "usa",
             "target": "reti neurali", "sources": 1},
        ],
        consolidated_knowledge=consolidated_knowledge or [],
        evolution={
            "new_concepts": 2,
            "knowledge_consolidated": len(consolidated_knowledge or []),
            "relations_created": 1,
            "relations_strengthened": 0,
            "duplicates_removed": 0,
        },
        consolidation_level=0.5,
    )


def _memory_consolidated_statements():
    # Statements sitting in SemanticMemory but with NO KnowledgeState backing.
    return [
        {"statement": "La relatività è verificata dalla memoria.",
         "confidence": 0.9, "verified": True},
    ]


def test_learning_report_uses_knowledge_state_only():
    """SemanticMemory has 10 consolidated items but KnowledgeState has no
    validation/acquisition/consolidation; the report must NOT present the
    memory-derived statements as consolidated."""
    store = _Store([
        _Candidate("p1", "meccanica quantistica"),
        _Candidate("p2", "fisica nucleare"),
        _Candidate("p3", "povertà assistenziale"),
        _Candidate("p4", "mediatore giudiziario"),
        _Candidate("p5", "chimica organica"),
        _Candidate("p6", "fisica relativistica"),
        _Candidate("p7", "termodinamica"),
        _Candidate("p8", "meccanica fluida"),
        _Candidate("p9", "elettromagnetismo"),
        _Candidate("p10", "fisica statistica"),
    ])
    state_axes = KnowledgeQueryService(
        knowledge_graph=None, candidate_store=store,
    ).aggregate()

    text = KnowledgeSummaryBuilder.build_cognitive(
        _summary(consolidated_knowledge=_memory_consolidated_statements()),
        state_axes=state_axes,
    )
    assert "## Conoscenze consolidate" not in text
    assert "consolidato" not in text.lower()
    assert "## Candidati estratti" in text
    assert "## Conoscenze acquisite" not in text


def test_no_false_consolidated_learning():
    """12 in-flight candidates with validated_count == 0 must render
    Candidati = 12, Validati = 0, Consolidati = 0."""
    store = KnowledgeQueryService(
        knowledge_graph=None,
        candidate_store=_Store([
            _Candidate(f"c{i}", f"argomento {i}") for i in range(12)
        ]),
    )
    state_axes = store.aggregate()

    text = KnowledgeSummaryBuilder.build_cognitive(
        _summary(consolidated_knowledge=[]),
        state_axes=state_axes,
    )
    assert "Candidati: 12" in text
    assert "Validati: 0" in text
    assert "Consolidati: 0" in text
    assert "## Conoscenze consolidate" not in text


def test_validated_learning_report():
    """A KG with verified (validated + provenance) nodes yields the
    consolidated section with tagged consolidated findings."""
    kg = _KG([
        _Node("n1", "intelligenza artificiale", verified=True,
              access_count=3),
        _Node("n2", "reti neurali", verified=True, sources=["conversation"]),
        _Node("n3", "tennis", verified=False, sources=["apprendimento"]),
    ])
    store = _Store([
        _Candidate("c1", "hangar", state="validated"),
        _Candidate("c2", "museo"),
    ])
    state_axes = KnowledgeQueryService(
        knowledge_graph=kg, candidate_store=store,
    ).aggregate()

    text = KnowledgeSummaryBuilder.build_cognitive(
        _summary(), state_axes=state_axes,
    )
    assert "## Conoscenze consolidate" in text
    assert "Conoscenze validate" in text
    assert "Conoscenze acquisite" in text
    assert "intelligenza artificiale" in text
    assert "hangar" in text
