"""Definition axes contract (G1) + partition disjointness (G2).

These tests lock the MEANING of the ``COSA HO APPRESO`` acquisition axes as a
structural partition of the Knowledge Graph, using REAL ``GraphNode`` objects
whose ``label`` is their own id, so bucket membership can be asserted at the
level of *sets of ids* and not merely of labels:

    S = signal        nodes with NO acquisition evidence
    A = acquired      unverified nodes WITH acquisition evidence
    C = consolidated  nodes flagged ``verified``

G1 — the ``signal`` bucket is a STRUCTURAL category ("nodes with no acquisition
     evidence"), never a cognitive claim ("semantic signals"). Classification is
     driven by the contract markers (``verified`` + ``_node_has_provenance``),
     never by the node's label; the rendered heading/bullet must display the
     same population the producer counted.

G2 — ``S ∩ A = S ∩ C = A ∩ C = ∅`` and ``S ∪ A ∪ C = K`` (the whole node set);
     ``consolidation_level = |C| / (|A| + |C|)`` in [0, 1] with a NULL
     denominator handled as 0.0 (never an invented percentage).

A separate, opt-in read-only check against the real canonical lives in
``canonical_partition_check.py`` (NOT collected by pytest), so the ordinary
suite never depends on ``backend/state.json``.
"""

import numpy as np
import pytest

from core.cognitive.knowledge_summarizer import (
    KnowledgeSummary,
    KnowledgeSummaryBuilder,
)
from core.enhanced_knowledge_graph import GraphNode
from core.knowledge_query_service import (
    KnowledgeQueryService,
    _node_has_provenance,
)


class _RealKG:
    """Minimal read interface used by ``aggregate()`` (``nodes`` + ``_order``)."""

    def __init__(self, nodes):
        self.nodes = {n.id: n for n in nodes}
        self._order = [n.id for n in nodes]
        self.edges = []


def _node(nid, *, label=None, source="derived", sources=(), access=0,
          evidence=(), verified=False, fact_sources=None):
    n = GraphNode(
        id=nid, label=(label if label is not None else nid),
        node_type="concept", embedding=np.zeros(4),
        source=source, verified=verified,
    )
    n.sources = list(sources)
    n.access_count = access
    n.evidence_ids = list(evidence)
    if fact_sources is not None:
        n.add_fact(f"fact {nid}", sources=list(fact_sources))
    return n


def _buckets(nodes):
    axes = KnowledgeQueryService(knowledge_graph=_RealKG(nodes)).aggregate()
    return axes, (
        set(axes["labels"]["signal"]),
        set(axes["labels"]["acquired"]),
        set(axes["labels"]["consolidated"]),
    )


# ── G1 — structural category, contract-driven classification ──────────────

def test_signal_bucket_is_structural_not_label_driven():
    """A node whose label says 'semantic signal' but that carries acquisition
    evidence must be classified by the contract (acquired), not by its label."""
    nodes = [
        _node("n1", label="Signal", sources=["conversation"]),  # -> acquired
        _node("n2", label="Acquired", source="file:x"),         # -> signal
    ]
    axes = KnowledgeQueryService(knowledge_graph=_RealKG(nodes)).aggregate()
    assert axes["acquired"] == 1 and axes["signal"] == 1
    assert axes["labels"]["acquired"] == ["Signal"]
    assert axes["labels"]["signal"] == ["Acquired"]


def test_admission_origin_stamp_is_not_acquisition_evidence():
    """The bare ``source`` origin stamp is ADMISSION metadata: alone it must
    leave the node in ``signal`` (the canonical mis-report counted it as
    acquired and collapsed ``signal`` to zero)."""
    nodes = [
        _node("n1", source="file:python.md"),
        _node("n2", source="web:https://x"),
        _node("n3", source="derived"),
    ]
    axes, (S, A, C) = _buckets(nodes)
    assert S == {"n1", "n2", "n3"} and A == set() and C == set()


def test_displayed_signal_label_names_the_real_population():
    nodes = [_node("n1", source="file:x"), _node("n2", verified=True)]
    axes = KnowledgeQueryService(knowledge_graph=_RealKG(nodes)).aggregate()
    text = KnowledgeSummaryBuilder.build_cognitive(
        KnowledgeSummary(), state_axes=axes,
    )
    # heading and bullet both name the structural population and the count
    assert "## Nodi KG senza evidenza di acquisizione (1)" in text
    assert "• Nodi KG senza evidenza di acquisizione: 1" in text
    # the old ambiguous label is gone
    assert "Segnali semantici" not in text


# ── G2 — disjointness and completeness by node id ─────────────────────────

def test_partition_is_disjoint_and_complete_by_id():
    nodes = [
        _node("SigOne", source="file:x"),    # signal
        _node("SigTwo", source="derived"),   # signal
        _node("AcqOne", sources=["s"]),      # acquired
        _node("AcqTwo", access=2),           # acquired
        _node("ConOne", verified=True),      # consolidated
        _node("ConTwo", verified=True, sources=["s"]),  # verified wins
    ]
    axes, (S, A, C) = _buckets(nodes)
    K = {n.id for n in nodes}
    assert S == {"SigOne", "SigTwo"}
    assert A == {"AcqOne", "AcqTwo"}
    assert C == {"ConOne", "ConTwo"}
    assert S & A == set() and S & C == set() and A & C == set()
    assert S | A | C == K
    assert axes["signal"] + axes["acquired"] + axes["consolidated"] == len(K)


def test_consolidation_level_formula_and_null_denominator():
    nodes = [_node(f"c{i}", verified=True) for i in range(3)]
    nodes += [_node(f"a{i}", sources=["s"]) for i in range(9)]
    axes, _ = _buckets(nodes)
    assert axes["consolidated"] == 3 and axes["acquired"] == 9
    assert axes["consolidation_level"] == pytest.approx(3 / (9 + 3))
    assert axes["consolidation_level"] == pytest.approx(0.25)

    # NULL denominator: no learned subgraph -> 0.0, never a fabricated ratio
    only_signal = [_node("s1", source="derived"), _node("s2", source="file:x")]
    null_axes, _ = _buckets(only_signal)
    assert null_axes["acquired"] == 0 and null_axes["consolidated"] == 0
    assert null_axes["consolidation_level"] == 0.0
    empty_axes, _ = _buckets([])
    assert empty_axes["consolidation_level"] == 0.0
    assert 0.0 <= empty_axes["consolidation_level"] <= 1.0


def test_every_node_has_provenance_contract_is_authoritative():
    """The bucket decision is exactly ``verified`` then
    ``_node_has_provenance`` — asserted per node, so a change to either
    predicate that would silently re-bucket nodes fails here."""
    nodes = [
        _node("AlphaNode", sources=["x"]),
        _node("BetaNode", access=1),
        _node("GammaNode", evidence=["e"]),
        _node("DeltaNode", fact_sources=["f"]),
        _node("EpsilonNode", source="file:z"),
    ]
    _, (S, A, C) = _buckets(nodes)
    for n in nodes:
        if n.verified:
            assert n.id in C
        elif _node_has_provenance(n):
            assert n.id in A
        else:
            assert n.id in S
