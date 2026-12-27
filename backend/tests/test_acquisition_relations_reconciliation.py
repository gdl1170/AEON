"""Reconciliation of the statement axis with the node axes.

Consolidation writes each KG edge with a ``validated:<candidate_id>`` rule. The
CXXX report otherwise shows two populations side by side — ``Validati`` (the
CandidateStore statement axis) and ``Acquisiti``/``Consolidati`` (the KG node
axes) — that do not sum and look contradictory (on the certified canonical:
203 validated statements vs 9 provenance-backed nodes). These tests pin the
additive, read-only counters that reconcile them:

  * ``consolidated_relations``              — KG edges carrying a validated rule
  * ``validated_candidates_consolidated``   — of those ids, how many are
                                              currently ``validated`` candidates

They are DERIVED cross-population readings: not a new acquisition bucket, not a
member of the mutually exclusive KG partition. Rendering them must not change
any existing count.
"""

import pytest

from core.cognitive.knowledge_summarizer import (
    KnowledgeSummary,
    KnowledgeSummaryBuilder,
)
from core.knowledge_query_service import KnowledgeQueryService


class _Node:
    def __init__(self, label, verified=False, sources=None, access_count=0):
        self.label = label
        self.verified = verified
        self.sources = list(sources or [])
        self.access_count = access_count
        self.facts = []


class _Edge:
    def __init__(self, source_id, target_id, rules=None):
        self.source_id = source_id
        self.target_id = target_id
        self.rules = list(rules or [])


class _Candidate:
    def __init__(self, cid, subject, state="pending"):
        self.id = cid
        self.subject = subject
        self.state = state
        self.source_hits = 1


class _FakeKG:
    def __init__(self):
        self.nodes = {}
        self.edges = []

    def add_node(self, label, verified=False, sources=None, access_count=0):
        nid = label.lower().strip()
        self.nodes[nid] = _Node(label, verified, sources, access_count)
        return nid


class _FakeCandidates:
    def __init__(self, items=None):
        self.items = list(items or [])

    def all(self):
        return self.items


def _service(kg, candidates):
    return KnowledgeQueryService(
        knowledge_graph=kg, candidate_store=_FakeCandidates(candidates),
    )


def _kg_with_relations():
    """1 verified + 1 provenanced + 1 bare node, and 3 edges: two validated
    (one of which points at a candidate that has since become pending) and one
    unruled."""
    kg = _FakeKG()
    kg.add_node("Gamma", verified=True, sources=["file:doc.md"])
    kg.add_node("Beta", access_count=3)
    kg.add_node("Sigma")
    kg.edges.append(_Edge("gamma", "beta", rules=["validated:c1"]))
    kg.edges.append(_Edge("beta", "sigma", rules=["validated:c2"]))
    kg.edges.append(_Edge("sigma", "gamma", rules=[]))
    return kg


def test_aggregate_counts_validated_relations_and_currently_validated_candidates():
    kg = _kg_with_relations()
    candidates = [
        _Candidate("c1", "Alpha", state="validated"),
        _Candidate("c2", "Beta", state="pending"),   # edge outlived the state
        _Candidate("c3", "Noise", state="rejected"),
    ]
    out = _service(kg, candidates).aggregate()

    # Two edges carry a validated rule (each counted once)...
    assert out["consolidated_relations"] == 2
    # ...but only one of the two referenced ids is still a validated candidate.
    assert out["validated_candidates_consolidated"] == 1

    # The existing axes are untouched by the new counters.
    assert out["validated"] == 1
    assert out["consolidated"] == 1
    assert out["acquired"] == 1
    assert out["signal"] == 1
    assert out["consolidation_level"] == pytest.approx(1 / 2)


def test_empty_graph_reports_honest_zero_relations():
    out = _service(_FakeKG(), []).aggregate()
    assert out["consolidated_relations"] == 0
    assert out["validated_candidates_consolidated"] == 0


def test_reconciliation_line_renders_with_declared_population():
    out = _service(_kg_with_relations(), [
        _Candidate("c1", "Alpha", state="validated"),
        _Candidate("c2", "Beta", state="pending"),
    ]).aggregate()
    text = KnowledgeSummaryBuilder.build_cognitive(
        KnowledgeSummary(), state_axes=out,
    )
    assert "• Relazioni consolidate: 2" in text
    assert "archi KG con evidenza di validazione, non nodi" in text
    assert "validati con relazione consolidata: 1 (candidati)" in text


def test_legacy_axes_without_the_counter_render_no_reconciliation_line():
    """A hand-built axes dict predating the counter must not sprout a line."""
    text = KnowledgeSummaryBuilder.build_cognitive(
        KnowledgeSummary(),
        state_axes={
            "signal": 1, "candidate": 1, "validated": 1,
            "acquired": 1, "consolidated": 1,
            "labels": {"signal": ["Sigma"]},
        },
    )
    assert "Relazioni consolidate" not in text
    assert "## Nodi KG senza evidenza di acquisizione" in text


def test_reconciliation_rendering_is_deterministic():
    out = _service(_kg_with_relations(), [
        _Candidate("c1", "Alpha", state="validated"),
        _Candidate("c2", "Beta", state="pending"),
    ]).aggregate()
    a = KnowledgeSummaryBuilder.build_cognitive(KnowledgeSummary(), state_axes=out)
    b = KnowledgeSummaryBuilder.build_cognitive(KnowledgeSummary(), state_axes=out)
    assert a == b
