"""COSA HO APPRESO semantic closure — FIX A / B / C.

Three read-path/semantic defects locked here with REAL GraphNode instances (no
mocks that could pass vacuously):

FIX A — provenance contract of ``aggregate()``.
    The report labelled ``signal`` as "nodes without provenance", but the
    producer checked ``sources``/``access_count`` AND ``GraphNode.source``,
    treating the admission stamp ``source="file:..."``/``"web:..."`` as
    acquisition evidence. Every node the KAE admits carries a real origin, so
    the whole graph collapsed into ``acquired`` and ``signal`` dropped to
    zero — the 254-acquired report was reclassification, not knowledge. The
    origin stamp is ADMISSION metadata, not acquisition evidence;
    ``_node_has_provenance`` (evidence-backed markers only) is the
    authoritative contract and is exercised here case by case.

FIX B — the signal/acquired/consolidated partition and ``consolidation_level``.
    The three buckets must stay mutually exclusive and sum to the node count;
    ``consolidation_level = consolidated / (acquired + consolidated)`` in [0,1].

FIX C — internal consistency is the complement of the mean error over the last
    evaluated asks (window ``INTERNAL_CONSISTENCY_WINDOW``), and its rendered
    label names that population (it is NOT "recent strategies").
"""

import numpy as np
import pytest

from core.cognitive.knowledge_summarizer import (
    INTERNAL_CONSISTENCY_WINDOW,
    KnowledgeSummary,
    KnowledgeSummaryBuilder,
)
from core.enhanced_knowledge_graph import GraphNode
from core.knowledge_query_service import (
    KnowledgeQueryService,
    _node_has_provenance,
)

# ── real-graph fixtures ───────────────────────────────────────────────────


class _RealKG:
    """Minimal container of REAL GraphNode objects, shaped like the KG read
    interface used by ``aggregate()`` (``nodes`` + ``_order``)."""

    def __init__(self, nodes):
        self.nodes = {n.id: n for n in nodes}
        self._order = [n.id for n in nodes]
        self.edges = []


def _node(i, *, source="derived", sources=(), access=0, evidence=(),
          verified=False, fact_sources=None):
    n = GraphNode(
        id=f"n{i}", label=f"Concept {i}", node_type="concept",
        embedding=np.zeros(4), source=source, verified=verified,
    )
    n.sources = list(sources)
    n.access_count = access
    n.evidence_ids = list(evidence)
    if fact_sources is not None:
        n.add_fact(f"fact {i}", sources=list(fact_sources))
    return n


def _aggregate(nodes):
    svc = KnowledgeQueryService(knowledge_graph=_RealKG(nodes))
    return svc.aggregate()


def _axes(*nodes):
    return _aggregate(list(nodes))


def _non_empty_axes():
    return _aggregate([_node(0, verified=True)])


# ── FIX A — provenance contract ───────────────────────────────────────────


@pytest.mark.parametrize("kwargs,has_prov", [
    ({"source": "file:doc.md"}, False),
    ({"source": "web:https://x"}, False),
    ({"source": "derived", "sources": ["conversation"]}, True),
    ({"source": "derived", "access": 3}, True),
    ({"source": "derived", "evidence": ["doc:1"]}, True),
    ({"source": "derived", "fact_sources": ["doc:2"]}, True),
    ({"source": "derived"}, False),
    ({"source": ""}, False),
    ({"source": "derived", "sources": []}, False),
])
def test_node_has_provenance_contract(kwargs, has_prov):
    assert _node_has_provenance(_node(1, **kwargs)) is has_prov


def test_source_origin_alone_is_signal_not_acquired():
    """The origin stamp alone (``source="file:..."``) is ADMISSION metadata and
    must NOT move a node to ``acquired`` — otherwise every admitted node is
    "acquired" and ``signal`` collapses to zero (canonical mis-report 254)."""
    nodes = [_node(1, source="file:python.md"), _node(2, source="derived")]
    axes = _aggregate(nodes)
    assert axes["acquired"] == 0
    assert axes["signal"] == 2
    assert "Concept 1" in axes["labels"]["signal"]
    assert axes["labels"]["acquired"] == []


def test_evidence_ids_and_fact_sources_are_provenance():
    nodes = [
        _node(1, evidence=["e1"]),
        _node(2, fact_sources=["doc:2"]),
        _node(3, source="derived"),
    ]
    axes = _aggregate(nodes)
    assert axes["acquired"] == 2
    assert axes["signal"] == 1


class _LegacyMockNode:
    """The shape used by the pre-existing ``_FakeKG`` in the report tests:
    it has NO ``source``/``evidence_ids``/``facts`` attributes at all."""

    def __init__(self, label, verified=False):
        self.label = label
        self.verified = verified
        self.sources = []
        self.access_count = 0
        self.conversation_uses = 0


def test_legacy_mock_node_without_source_is_still_a_signal():
    """Backwards compatibility: a node missing the new provenance attributes
    stays a signal, so FIX A is not a blanket reclassification."""
    assert _node_has_provenance(_LegacyMockNode("Python")) is False

    class _LegacyKG:
        def __init__(self, nodes):
            self.nodes = {n.label.lower(): n for n in nodes}
            self._order = [n.label.lower() for n in nodes]
            self.edges = []

    axes = KnowledgeQueryService(
        knowledge_graph=_LegacyKG([_LegacyMockNode("Python")]),
    ).aggregate()
    assert axes["signal"] == 1
    assert axes["acquired"] == 0


def test_canonical_shaped_graph_recomputes_the_partition():
    """Mirror the certified canonical shape (245 source-origin-only + 9
    evidence-backed + 3 verified = 257): after FIX A the partition reads
    signal 245 / acquired 9 / consolidated 3 — a source-origin stamp alone is
    NOT acquisition evidence (the 254 claim was reclassification)."""
    nodes = [_node(i, source="file:x.md") for i in range(245)]
    nodes += [_node(1000 + i, sources=["conversation"]) for i in range(9)]
    nodes += [_node(2000 + i, verified=True) for i in range(3)]
    axes = _aggregate(nodes)
    total = sum(axes[k] for k in ("signal", "acquired", "consolidated"))
    assert total == 257
    assert axes["signal"] == 245
    assert axes["acquired"] == 9
    assert axes["consolidated"] == 3
    # 3 / (9 + 3)
    assert axes["consolidation_level"] == pytest.approx(0.25)


def test_acquired_count_and_list_are_one_population_never_reusing_signals():
    """The reported symptom end-to-end: the count and the list must come from
    the SAME aggregate() population, and source-origin-only nodes (the old
    'Segnali semantici' list) must NEVER reappear as acquired entries."""
    nodes = [
        _node(1, source="file:doc.md"),          # admission stamp only -> signal
        _node(2, source="file:doc.md"),          # admission stamp only -> signal
        _node(3, sources=["conversation"]),      # evidence -> acquired
        _node(4, sources=["conversation"]),      # evidence -> acquired
        _node(5, verified=True, sources=["c"]),  # verified -> consolidated
    ]
    axes = _aggregate(nodes)

    # count and list come from the same population, by construction
    assert axes["acquired"] == 2
    assert set(axes["labels"]["acquired"]) == {"Concept 3", "Concept 4"}
    assert axes["signal"] == 2
    assert set(axes["labels"]["signal"]) == {"Concept 1", "Concept 2"}
    assert {
        "Concept 1", "Concept 2", "Concept 3", "Concept 4", "Concept 5",
    } == (set(axes["labels"]["signal"])
          | set(axes["labels"]["acquired"])
          | set(axes["labels"]["consolidated"]))

    text = KnowledgeSummaryBuilder.build_cognitive(
        KnowledgeSummary(), state_axes=axes,
    )
    # renderer: count line, acquired section and signal section agree
    assert "• Acquisiti: 2" in text
    head = next(
        l for l in text.splitlines() if l.startswith("## Conoscenze acquisite")
    )
    assert "— nodi KG con provenienza tecnica" in head
    assert head.endswith("(2)")
    acquired_section = text.split("## Conoscenze acquisite", 1)[1]
    assert "Concept 3" in acquired_section
    assert "Concept 4" in acquired_section
    # the source-origin-only nodes appear ONLY in the signal section
    signal_section = text.split(
        "## Nodi KG senza evidenza di acquisizione", 1
    )[1].split("## Candidati estratti", 1)[0]
    assert "Concept 1" in signal_section and "Concept 2" in signal_section
    assert "Concept 1" not in acquired_section
    assert "Concept 2" not in acquired_section


# ── FIX B — partition + level ─────────────────────────────────────────────


def test_partition_is_mutually_exclusive_and_complete():
    nodes = (
        [_node(1, verified=True, sources=["s"])]   # verified wins
        + [_node(2, sources=["s"])]                 # acquired (evidence-backed)
        + [_node(3, source="derived")]              # signal
    )
    axes = _aggregate(nodes)
    assert axes["consolidated"] == 1
    assert axes["acquired"] == 1
    assert axes["signal"] == 1
    assert sum(axes[k] for k in ("signal", "acquired", "consolidated")) == 3
    # a verified node must NOT also appear in acquired/signal labels
    assert "Concept 1" in axes["labels"]["consolidated"]
    assert "Concept 1" not in axes["labels"]["acquired"]
    assert "Concept 1" not in axes["labels"]["signal"]


def test_consolidation_level_formula():
    nodes = (
        [_node(1, verified=True), _node(2, verified=True),
         _node(3, verified=True)]
        + [_node(10 + i, sources=["s"]) for i in range(9)]
    )
    axes = _aggregate(nodes)
    assert axes["consolidated"] == 3
    assert axes["acquired"] == 9
    assert axes["consolidation_level"] == pytest.approx(0.25)
    assert 0.0 <= axes["consolidation_level"] <= 1.0


def test_consolidation_level_is_zero_without_learned_subgraph():
    axes = _aggregate([_node(1, source="derived")])
    assert axes["acquired"] == 0
    assert axes["consolidated"] == 0
    assert axes["consolidation_level"] == 0.0


# ── FIX C — internal consistency ──────────────────────────────────────────


class _Evaluator:
    def __init__(self, error_history):
        self.error_history = list(error_history)
        self.doubt_history = []


def test_internal_consistency_reconstructs_the_canonical_value():
    hist = [0.34919999, 0.36749999, 0.36749999, 0.36749999, 0.24]
    summary = KnowledgeSummary(evaluator=_Evaluator(hist))
    assert summary.internal_consistency == pytest.approx(1.0 - np.mean(hist),
                                                         abs=5e-4)
    assert int(round(summary.internal_consistency * 100)) == 66


def test_internal_consistency_uses_only_the_last_window():
    hist = [1.0] * 5 + [0.0] * INTERNAL_CONSISTENCY_WINDOW
    summary = KnowledgeSummary(evaluator=_Evaluator(hist))
    # only the last INTERNAL_CONSISTENCY_WINDOW entries (all 0.0) count
    assert summary.internal_consistency == pytest.approx(1.0)


def test_internal_consistency_absent_is_none_not_zero():
    assert KnowledgeSummary(evaluator=_Evaluator([])).internal_consistency is None
    assert KnowledgeSummary().internal_consistency is None


def test_rendered_label_names_the_real_population():
    hist = [0.34919999, 0.36749999, 0.36749999, 0.36749999, 0.24]
    summary = KnowledgeSummary(evaluator=_Evaluator(hist))
    text = KnowledgeSummaryBuilder.build_cognitive(
        summary, state_axes=_non_empty_axes(),
    )
    line = [ln for ln in text.splitlines() if "Punteggio euristico" in ln]
    assert line, "the metric must be reported on its own axis"
    assert "strategie" not in line[0].lower()
    assert "lunghezza" in line[0].lower() and "confidenza" in line[0].lower()
    assert f"ultime {INTERNAL_CONSISTENCY_WINDOW} risposte valutate" in line[0]
    pct = int(line[0].split(":")[-1].strip().rstrip("%"))
    assert pct == int(round((1.0 - np.mean(hist)) * 100))


def test_absent_measurement_is_not_rendered():
    text = KnowledgeSummaryBuilder.build_cognitive(
        KnowledgeSummary(), state_axes=_non_empty_axes(),
    )
    assert "Punteggio euristico" not in text
