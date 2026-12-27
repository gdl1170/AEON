"""FASE 9 — RED tests for the `COSA HO APPRESO` semantic repair.

Every test here asserts the CONTRACT (post-fix), not the current behaviour, so
each one is RED today and must be GREEN after the corresponding fix.

Provenance of each RED (measured in COSA_HO_APRESO_SEMANTIC_AUDIT.md):

  A  `Concetti non ancora consolidati` counts ``confidence < 0.5`` over the
     extractor output on episodic memory — it never counts un-consolidated
     knowledge. Producer kept, label must change.
  B  `Informazioni duplicate` (episodic dedupe) vs `Duplicati` (CandidateStore
     ``source_hits > 1``): two populations, same-sounding name.
  C  `discarded` has no authoritative producer and is rendered as a hard 0.
  D  the "error rate" is a ``Thought.content`` string, deduped on ``:.2f``, so
     a moving average accumulates permanent thoughts; it is not persisted.
  E  ``consolidation_level = consolidated / max(1, acquired)`` over two
     MUTUALLY EXCLUSIVE KG buckets -> 5.0 -> "500%".
  F  the coherence guard zeroes ``consolidated``, losing verified nodes from the
     KG partition.
  G  `Categorie sviluppate` is a static top-4 histogram of ``KG.node_type``,
     not an evolutionary delta.
  H  the internal-consistency metric must be a pure function of the persisted
     ``error_history`` and must not be counted as an open hypothesis.
"""

import numpy as np
import pytest

from core.cognitive.knowledge_summarizer import (
    KnowledgeSummarizer,
    KnowledgeSummary,
    KnowledgeSummaryBuilder,
)
from core.internal_thought_engine import InternalThoughtEngine
from core.knowledge_query_service import KnowledgeQueryService
from tests.test_knowledge_query_service import _Candidate, _FakeCandidates, _FakeKG

# ── fixtures ──────────────────────────────────────────────────────────────


class _CandidateWithHits(_Candidate):
    """_Candidate plus the ``source_hits`` field read by aggregate() line 304."""

    def __init__(self, subject, state="pending", source_hits=1):
        super().__init__(subject, state=state)
        self.source_hits = source_hits


class _TypedKG(_FakeKG):
    """_FakeKG whose nodes carry an explicit ``node_type`` (default 'concept')."""

    def add_node(self, label, verified=False, node_type="concept"):
        nid = super().add_node(label, verified=verified)
        self.nodes[nid].node_type = node_type
        return nid


def _kg(verified=(), provenanced=(), signals=(), types=None):
    kg = _TypedKG()
    for label in verified:
        kg.add_node(label, verified=True, node_type=(types or {}).get(label, "concept"))
    for label in provenanced:
        nid = kg.add_node(label, verified=False, node_type=(types or {}).get(label, "concept"))
        kg.nodes[nid].access_count = 3
    for label in signals:
        kg.add_node(label, verified=False, node_type=(types or {}).get(label, "concept"))
    return kg


def _aggregate(candidates=None, kg=None):
    svc = KnowledgeQueryService(
        knowledge_graph=kg,
        candidate_store=_FakeCandidates(candidates) if candidates is not None else None,
    )
    return svc.aggregate()


def _render(axes, summary=None):
    return KnowledgeSummaryBuilder.build_cognitive(
        summary if summary is not None else KnowledgeSummary(),
        state_axes=axes,
    )


class _Item:
    """Minimal episodic-memory item as read by ``_collect_experiences``."""

    def __init__(self, content, confidence=0.8, source="test", verified=False,
                 creation_time=1_000.0):
        self.content = content
        self.confidence = confidence
        self.source = source
        self.verified = verified
        self.creation_time = creation_time


class _Ephemeral:
    def __init__(self, items):
        self.items = list(items)


class _Consolidated:
    def __init__(self, items=()):
        self.items = {f"c{i}": it for i, it in enumerate(items)}


class _Memory:
    def __init__(self, items, consolidated=()):
        self.ephemeral = _Ephemeral(items)
        self.consolidated = _Consolidated(consolidated)


def _summarizer(memory=None, thought_engine=None, evaluator=None):
    kwargs = {"memory": memory, "thought_engine": thought_engine}
    if evaluator is not None:
        kwargs["evaluator"] = evaluator
    return KnowledgeSummarizer(**kwargs)


def _non_empty_axes():
    """Axes that pass the ``state_has_knowledge`` gate.

    Every render assertion in this module must go through the FULL render path.
    ``_aggregate()`` with no candidates and no KG returns all-zero axes, which
    makes ``build_cognitive`` take the abstention early-return — and an
    assertion like ``"X" not in text`` then passes VACUOUSLY. Canaries that
    are green for that reason prove nothing, so they all use this instead.
    """
    return _aggregate(
        candidates=[_CandidateWithHits("K1", state="validated")],
        kg=_kg(signals=["S1"]),
    )


# ── RED-A ─────────────────────────────────────────────────────────────────


def test_red_a_incomplete_concepts_counts_confidence_not_consolidation():
    """RED-A: the producer counts ``confidence < 0.5``; the label claimed
    "not yet consolidated". The producer is kept — the label must not claim a
    consolidation metric it does not compute."""
    summarizer = _summarizer(memory=_Memory([_Item("Python e un linguaggio di programmazione")]))
    concepts = [
        {"label": "LowConf", "confidence": 0.3, "is_emergent": False},
        {"label": "HighConf", "confidence": 0.9, "is_emergent": False},
    ]

    evolution = summarizer._evolution([], concepts, [], [])

    # the real producer: only the sub-0.5 concept is counted
    assert evolution["incomplete_concepts"] == 1

    # ...and that is NOT a count of un-consolidated knowledge. The KG has none.
    axes = _aggregate(
        candidates=[_CandidateWithHits("A", state="validated")],
        kg=_kg(verified=["V1", "V2"]),
    )
    text = _render(axes, KnowledgeSummary(evolution=evolution))

    assert "Concetti non ancora consolidati" not in text, (
        "the label claims a consolidation metric; the producer counts "
        "extractor confidence below 0.5"
    )


def test_red_a_label_states_the_real_population():
    """RED-A: whatever replaces the label must name the episodic population,
    so a 0 can never be read as "nothing is pending"."""
    summarizer = _summarizer(memory=_Memory([_Item("Python e un linguaggio di programmazione")]))
    evolution = summarizer._evolution(
        [], [{"label": "A", "confidence": 0.1}], [], [],
    )
    text = _render(_non_empty_axes(), KnowledgeSummary(evolution=evolution))

    bullets = [ln.strip() for ln in text.splitlines() if ln.strip().startswith("•")]

    # no bullet may claim a consolidation metric for this count
    assert not [b for b in bullets if "consolidat" in b.lower() and b.lower().startswith(
        ("• concetti", "• concetto")
    )], f"a bullet still claims a consolidation metric: {bullets}"

    # the count must be reported by a bullet that names its real population
    assert any(
        k in b.lower() for b in bullets
        for k in ("episodic", "episodica", "memoria episodica", "estratt")
    ), f"the low-confidence bullet must qualify its population, got: {bullets}"


# ── RED-B ─────────────────────────────────────────────────────────────────


def test_red_b_episodic_duplicates_are_not_candidate_duplicates():
    """RED-B: ``Informazioni duplicate`` (episodic content dedupe) and
    ``Duplicati`` (CandidateStore ``source_hits > 1``) are different
    populations and must not be presented under confusable names."""
    candidates = [
        _CandidateWithHits(f"C{i}", state="pending", source_hits=3) for i in range(51)
    ]
    summarizer = _summarizer(memory=_Memory([_Item("Alpha e Beta sono correlati")]))
    evolution = summarizer._evolution(
        [_Item("Alpha e Beta sono correlati")], [], [], [],
    )

    axes = _aggregate(candidates=candidates, kg=_kg(signals=["S1"]))
    text = _render(axes, KnowledgeSummary(evolution=evolution))

    assert axes["duplicates"] == 51
    assert evolution["duplicates_removed"] == 0

    bullets = [ln.strip() for ln in text.splitlines() if ln.strip().startswith("•")]
    dup_bullets = [b for b in bullets if "uplicat" in b.lower()]

    assert len(dup_bullets) == 2, (
        f"expected exactly two duplicate axes, got {dup_bullets}"
    )
    # one is CandidateStore-scoped, one is episodic-memory-scoped: each must say
    # so, otherwise the same number reads as the same measurement
    assert any(
        k in b.lower() for b in dup_bullets
        for k in ("candidat", "candidate store", "candidate")
    ), f"the CandidateStore duplicate axis must name its population: {dup_bullets}"
    assert any(
        k in b.lower() for b in dup_bullets
        for k in ("episodic", "episodica", "memoria")
    ), f"the episodic duplicate axis must name its population: {dup_bullets}"


# ── RED-C ─────────────────────────────────────────────────────────────────


def test_red_c_discarded_is_neither_an_axis_nor_a_vacuous_zero():
    """C1: ``discarded`` is removed from the aggregate contract, and the
    episodic measurement is never shown as a vacuous zero.

    Supersedes the previous RED-C, which asserted the dead key was present and
    zero. That assertion pinned a defect as if it were the contract. The RCA
    showed the key belongs to episodic memory, which ``aggregate()`` cannot
    observe, so the honest contract is *absence* plus a *gated* rendering of
    the only measurement that really exists.
    """
    kg = _kg(verified=["Gamma"], provenanced=["Beta"])
    axes = _aggregate(
        candidates=[
            _CandidateWithHits("Alpha", state="validated"),
            _CandidateWithHits("Noise", state="rejected"),
            _CandidateWithHits("Clash", state="conflicting"),
        ],
        kg=kg,
    )

    assert "discarded" not in axes, (
        "the axis is out of aggregate()'s domain and must not be re-added"
    )

    # With no episodic population there is nothing to discard, so nothing is
    # claimed: an absent population must not be rendered as a measured 0.
    assert "Scartati" not in _render(axes)


def test_red_c_documents_discarded_keeps_a_live_producer_and_a_declared_population():
    """C1: removing the axis must NOT remove the real measurement.

    ``documents_discarded`` has a genuine producer: ``_split_artifacts()``
    classifies episodic items and the artifacts it separates are what the
    count reports. C1 deletes the *ambiguous key*, not the datum.

    This drives the REAL production chain — episodic memory through
    ``KnowledgeSummarizer.summarize()`` into ``build_cognitive()`` — rather
    than hand-assigning the field, so it fails if either the producer or the
    rendering moves.
    """
    artifact = _Item("vedi https://example.com/prova-rca-del-discarded")
    usable = _Item(
        "Ultimate Raspberry e un computer a scheda singola basato su Linux."
    )

    # Real producer: one noise item, one kept item.
    ks = KnowledgeSummarizer(memory=_Memory([artifact, usable])).summarize()
    assert ks.documents_discarded == 1, (
        f"the episodic producer must still count the artifact: "
        f"{ks.documents_discarded}"
    )
    assert ks.covered_experiences == 1
    population = ks.documents_discarded + ks.covered_experiences
    assert population == 2, "the episodic population must be derivable"

    # Rendered, with the population declared so it cannot read as an axis.
    text = KnowledgeSummaryBuilder.build_cognitive(ks)
    line = [ln for ln in text.splitlines() if "Scartati" in ln]
    assert len(line) == 1, f"expected one declared discard line, got {line}"
    assert "2" in line[0], (
        f"the line must declare the episodic population it divides: {line[0]}"
    )
    assert "episodic" in line[0].lower() or "episodica" in line[0].lower(), (
        f"the line must name the episodic population: {line[0]}"
    )

    # Empty episodic population -> no line at all: an absent population must
    # never be reported as "zero discarded".
    empty = KnowledgeSummarizer(memory=_Memory([])).summarize()
    assert empty.documents_discarded == 0 and empty.covered_experiences == 0
    empty_text = KnowledgeSummaryBuilder.build_cognitive(empty)
    assert "Scartati" not in empty_text

    # Gate non-vacuity: the two populations must actually differ.
    assert ("Scartati" in text) != ("Scartati" in empty_text), (
        "the gate must be able to tell an empty episodic population from a "
        "populated one, otherwise it asserts nothing"
    )


# ── RED-D ─────────────────────────────────────────────────────────────────


def test_red_d_moving_average_does_not_accumulate_thoughts():
    """RED-D: the error metric was emitted as a ``Thought`` whose content
    embedded ``:.2f`` of a moving average. Every new value created a permanent
    new thought (dedupe was on the whole string)."""
    engine = InternalThoughtEngine(memory=None)

    emitted = 0
    for value in (0.34, 0.31, 0.42):
        engine._last_generation = 0.0
        engine.generate_thoughts(
            curiosity_score=0.5,
            knowledge_gaps=[],
            avg_confidence=0.9,
            error_rate=value,
            neuron_count=100,
        )
        emitted = len([t for t in engine.thoughts if t.content.startswith("Error rate at")])

    assert emitted == 0, (
        f"the internal-consistency metric must not be emitted as a Thought "
        f"(accumulated {emitted} session-local, non-persisted thoughts)"
    )


def test_red_d_measurement_never_enters_the_hypotheses_axis():
    """RED-D: the metric must not reach ``Ipotesi aperte``.

    ``_hypotheses()`` reads the in-memory thought engine, so a stale
    measurement thought cannot survive a restart — the reachable contract is
    at the producer: driving the engine with a moving average must never put
    a measurement into the hypothesis axis, and the reported count must equal
    the number of hypothesis lines actually rendered.
    """
    engine = InternalThoughtEngine(memory=None)
    for value in (0.34, 0.31, 0.42, 0.29):
        engine._last_generation = 0.0
        engine.generate_thoughts(
            curiosity_score=0.5,
            knowledge_gaps=[],
            avg_confidence=0.9,
            error_rate=value,
            neuron_count=100,
        )

    summarizer = _summarizer(memory=_Memory([]), thought_engine=engine)
    hypotheses = summarizer._hypotheses()

    assert not [h for h in hypotheses if "error rate" in h["content"].lower()], (
        f"the internal-consistency metric leaked into the hypothesis axis: {hypotheses}"
    )

    summary = summarizer.summarize()
    text = _render(_non_empty_axes(), summary)

    rendered = [ln for ln in text.splitlines() if ln.strip().startswith("• Ipotesi:")]
    assert len(rendered) == len(summary.hypotheses), (
        "the reported hypothesis count must match the rendered lines"
    )
    open_line = [ln for ln in text.splitlines() if "Ipotesi aperte" in ln]
    if open_line:
        assert int(open_line[0].split(":")[-1].strip()) == len(rendered)


# ── RED-E ─────────────────────────────────────────────────────────────────


def test_red_e_consolidation_level_cannot_exceed_one():
    """RED-E: numerator and denominator were two MUTUALLY EXCLUSIVE KG buckets,
    so 5 verified / 1 acquired produced 5.0 -> '500%'."""
    kg = _kg(verified=[f"V{i}" for i in range(5)], provenanced=["A1"])
    axes = _aggregate(candidates=[_CandidateWithHits("K1", state="validated")], kg=kg)

    assert axes["consolidated"] == 5
    assert axes["acquired"] == 1
    assert axes["consolidation_level"] <= 1.0, (
        f"got {axes['consolidation_level']} -> renders as "
        f"{int(round(axes['consolidation_level'] * 100))}%"
    )


def test_red_e_consolidation_level_population_is_the_learned_subgraph():
    """RED-E: the level must be consolidated / (acquired + consolidated) — the
    learned KG subgraph, where both terms are KG buckets of one partition."""
    kg = _kg(verified=["V1", "V2", "V3"], provenanced=["A1", "A2", "A3", "A4", "A5", "A6",
                                                      "A7", "A8", "A9"])
    axes = _aggregate(candidates=[_CandidateWithHits("K1", state="validated")], kg=kg)

    assert axes["consolidation_level"] == pytest.approx(3 / 12, abs=5e-4)


def test_red_e_consolidation_level_boundaries():
    """RED-E: 0 and 1 must both be reachable, and neither may overflow."""
    kg_empty = _kg()
    a0 = _aggregate(candidates=[], kg=kg_empty)
    assert a0["consolidation_level"] == 0.0

    kg_all = _kg(verified=["V1", "V2"])
    a1 = _aggregate(candidates=[_CandidateWithHits("K1", state="validated")], kg=kg_all)
    assert a1["consolidated"] == 2
    assert a1["acquired"] == 0
    assert a1["consolidation_level"] == 1.0


# ── RED-F ─────────────────────────────────────────────────────────────────


def test_red_f_coherence_guard_preserves_the_kg_partition():
    """RED-F: the guard zeroed ``consolidated`` when ``validated == 0``, so
    verified nodes vanished from the KG partition (2 verified + 1 signal
    reported a total of 1)."""
    kg = _kg(verified=["V1", "V2"], signals=["S1"])
    axes = _aggregate(candidates=[], kg=kg)

    assert axes["consolidated"] == 2, "verified nodes must stay counted"
    assert (
        axes["signal"] + axes["acquired"] + axes["consolidated"] == len(kg.nodes)
    ), "the three KG buckets must partition the graph"


def test_g_partition_holds_when_guard_does_not_fire():
    """REGRESSION GUARD (not a RED): same partition, with a validated candidate
    so the old guard would not have fired. Proves the partition invariant is
    independent of the candidate state — RED-F is the case where it was not."""
    kg = _kg(verified=["V1", "V2"], provenanced=["A1"], signals=["S1"])
    axes = _aggregate(candidates=[_CandidateWithHits("K1", state="validated")], kg=kg)

    assert (
        axes["signal"] + axes["acquired"] + axes["consolidated"] == len(kg.nodes)
    )


# ── RED-G ─────────────────────────────────────────────────────────────────


def test_red_g_categories_are_a_census_not_a_delta():
    """RED-G: `Categorie sviluppate` counted the top-4 ``node_type``
    histogram of the whole graph, so it read 1 on a graph where nothing was
    developed."""
    kg = _TypedKG()
    for i in range(257):
        kg.add_node(f"N{i}", verified=False)
    axes = _aggregate(
        candidates=[_CandidateWithHits("K1", state="validated")], kg=kg,
    )
    text = _render(
        axes,
        KnowledgeSummary(
            evolution={"new_concepts": 0, "relations_created": 0},
            categories=[{"label": "concept", "count": 257}],
        ),
    )

    assert "Categorie sviluppate" not in text, (
        "a static node_type histogram is a census, not an evolutionary delta"
    )
    census = [
        ln for ln in text.splitlines() if "Categorie" in ln or "categorie" in ln
    ]
    assert census, "the census must still be reported, under its real name"
    assert any(
        k in census[0].lower() for k in ("distribuzione", "distribution", "tipi", "census")
    ), f"expected a census label, got: {census[0]}"


def test_g_census_is_stable_across_zero_delta():
    """REGRESSION GUARD (not a RED): the census value must not move when no
    evolution happened, and must be reported on its own axis."""
    sa = KnowledgeSummary(
        evolution={"new_concepts": 0, "relations_created": 0},
        categories=[{"label": "concept", "count": 10}],
    )
    sb = KnowledgeSummary(
        evolution={"new_concepts": 0, "relations_created": 0},
        categories=[{"label": "concept", "count": 10}],
    )

    assert "Categorie sviluppate" not in _render(_non_empty_axes(), sa)
    assert "Categorie sviluppate" not in _render(_non_empty_axes(), sb)
    assert _render(_non_empty_axes(), sa) == _render(_non_empty_axes(), sb)


# ── RED-H ─────────────────────────────────────────────────────────────────


class _Evaluator:
    def __init__(self, error_history):
        self.error_history = list(error_history)
        self.doubt_history = []


def test_red_h_internal_consistency_is_a_pure_function_of_error_history():
    """RED-H: the metric must be derived from the persisted evaluator history,
    identically for the same input, with no dependency on thoughts."""
    hist = [0.34919999, 0.36749999, 0.36749999, 0.36749999, 0.24]
    summarizer = _summarizer(memory=_Memory([]), evaluator=_Evaluator(hist))
    summary = summarizer.summarize()

    assert summary.internal_consistency is not None
    assert summary.internal_consistency == pytest.approx(1.0 - np.mean(hist), abs=5e-4)
    assert 0.0 <= summary.internal_consistency <= 1.0

    # identical input -> identical output, independent of any thought state
    again = _summarizer(memory=_Memory([]), evaluator=_Evaluator(hist)).summarize()
    assert again.internal_consistency == summary.internal_consistency


def test_red_h_absent_history_is_not_rendered_as_zero():
    """RED-H: no ``error_history`` means no measurement, not a 0."""
    summarizer = _summarizer(memory=_Memory([]), evaluator=_Evaluator([]))
    summary = summarizer.summarize()

    assert summary.internal_consistency is None
    text = _render(_non_empty_axes(), summary)
    assert "Punteggio euristico" not in text


def test_red_h_metric_does_not_count_as_an_open_hypothesis():
    """RED-H: the metric must not feed `Ipotesi aperte`."""
    hist = [0.34919999, 0.36749999, 0.36749999, 0.36749999, 0.24]
    summarizer = _summarizer(memory=_Memory([]), evaluator=_Evaluator(hist))
    text = _render(_non_empty_axes(), summarizer.summarize())

    hypotheses_open = [
        ln for ln in text.splitlines() if "Ipotesi aperte" in ln
    ]
    if hypotheses_open:
        assert hypotheses_open[0].split(":")[-1].strip() == "0", (
            "the internal-consistency metric must not be an open hypothesis"
        )
    assert "Error rate at" not in text


def test_red_h_rendered_label_matches_the_formula():
    """RED-H: the rendered line must report the complement of the heuristic
    error sample, over the same window the producer uses."""
    hist = [0.34919999, 0.36749999, 0.36749999, 0.36749999, 0.24]
    summarizer = _summarizer(memory=_Memory([]), evaluator=_Evaluator(hist))
    text = _render(_non_empty_axes(), summarizer.summarize())

    line = [ln for ln in text.splitlines() if "Punteggio euristico" in ln]
    assert line, "the metric must be reported on its own axis"
    pct = int(line[0].split(":")[-1].strip().rstrip("%"))
    expected = int(round((1.0 - np.mean(hist)) * 100))
    assert pct == expected
