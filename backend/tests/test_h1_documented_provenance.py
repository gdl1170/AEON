"""H1 — documentary vs technical provenance (governed decision 2026-10-17, A).

Contract pinned here:

  * a KG node's provenance CLASS is read from ``sources`` (node level + fact
    level): a source shaped ``<class>:<origin>`` whose class is in
    ``DOCUMENTARY_SOURCE_CLASSES`` is a REAL EXTERNAL SOURCE; a bare identifier
    with no colon (``concept_learning_engine``) is the name of an internal
    producer, i.e. TECHNICAL provenance;
  * ``aggregate()`` reads the ACQUIRED bucket by that class WITHOUT changing the
    partition: ``acquired_documentary_provenance + acquired_technical_provenance
    == acquired``, and ``signal + acquired + consolidated`` still equals the node
    count;
  * the renderer discloses the split next to "Acquisiti", and renders nothing at
    all when the caller's axes dict predates the counters (legacy dicts) or when
    there is no acquired node to split.

The rule was MEASURED on the real canonical (``b32c9a2d…``): 9 acquired nodes,
all technical (``concept_learning_engine``), 0 documentary; the only documentary
nodes are the 3 verified ones. See
``quality_matrix.json::h1_documented_provenance_measurement_2026_10_17``.

No live datastore: the fakes are the ones used by
``tests/test_knowledge_query_service.py`` (reused, not re-scaffolded).
"""

from core.cognitive.knowledge_summarizer import (
    KnowledgeSummary,
    KnowledgeSummaryBuilder,
)
from core.knowledge_query_service import (
    DOCUMENTARY_SOURCE_CLASSES,
    KnowledgeQueryService,
    _node_has_documentary_provenance,
    _node_has_provenance,
    _source_class_token,
)
from tests.test_knowledge_query_service import (  # noqa: F401  (fake KG)
    _FakeKG,
)


def _aggregate(kg=None):
    return KnowledgeQueryService(knowledge_graph=kg, candidate_store=None).aggregate()


def _render(axes):
    return KnowledgeSummaryBuilder.build_cognitive(
        KnowledgeSummary(), state_axes=axes,
    )


def _acquired_node(kg, label, sources):
    """An unverified node carrying the given recorded provenance."""
    nid = kg.add_node(label, verified=False)
    kg.nodes[nid].sources = list(sources)
    return kg.nodes[nid]


def _verified_node(kg, label, sources):
    nid = kg.add_node(label, verified=True)
    kg.nodes[nid].sources = list(sources)
    return kg.nodes[nid]


# ── the rule: class token ────────────────────────────────────────────────


def test_class_token_reads_the_prefix_of_a_shaped_source():
    assert _source_class_token("file:doc.pdf") == "file"
    assert _source_class_token("web:https://example.org/a") == "web"
    assert _source_class_token("document:origin") == "document"


def test_class_token_is_empty_for_a_bare_identifier():
    """An internal producer name has no colon: it is not a class."""
    assert _source_class_token("concept_learning_engine") == ""
    assert _source_class_token("") == ""
    assert _source_class_token(None) == ""


def test_class_token_never_reads_a_path_as_a_class():
    """``a/b:c`` would be an origin, not a word-class: refuse it."""
    assert _source_class_token("a/b:c") == ""
    assert _source_class_token("with space:x") == ""
    assert _source_class_token(":origin") == ""


def test_documentary_classes_are_a_narrow_declared_set():
    assert "file" in DOCUMENTARY_SOURCE_CLASSES
    assert "web" in DOCUMENTARY_SOURCE_CLASSES
    # The rule understates on purpose: an unknown class is never documentary.
    assert "concept_learning_engine" not in DOCUMENTARY_SOURCE_CLASSES
    assert "audio" not in DOCUMENTARY_SOURCE_CLASSES


# ── the predicate ────────────────────────────────────────────────────────


def test_documentary_predicate_on_file_source():
    kg = _FakeKG()
    node = _acquired_node(kg, "Alpha", ["file:doc.pdf"])
    assert _node_has_documentary_provenance(node) is True


def test_technical_predicate_on_bare_producer_name():
    kg = _FakeKG()
    node = _acquired_node(kg, "Beta", ["concept_learning_engine"])
    assert _node_has_provenance(node) is True          # acquisition-backed …
    assert _node_has_documentary_provenance(node) is False  # … but not documented


def test_documentary_predicate_reads_fact_level_sources():
    kg = _FakeKG()
    node = _acquired_node(kg, "Gamma", [])

    class _Fact:
        sources = ["web:https://example.org"]

    node.facts = [_Fact()]
    assert _node_has_provenance(node) is True
    assert _node_has_documentary_provenance(node) is True


def test_unknown_class_token_is_not_documentary():
    """A class the governed list does not declare can only understate."""
    kg = _FakeKG()
    node = _acquired_node(kg, "Delta", ["audio:rec.wav"])
    assert _node_has_documentary_provenance(node) is False


# ── aggregate(): derived split, partition untouched ──────────────────────


def test_aggregate_splits_the_acquired_bucket_by_provenance_class():
    kg = _FakeKG()
    _acquired_node(kg, "language", ["concept_learning_engine"])
    _acquired_node(kg, "millions", ["concept_learning_engine"])
    _acquired_node(kg, "Alpha", ["file:doc.pdf"])
    _verified_node(kg, "Python", ["file:doc.pdf"])

    agg = _aggregate(kg)
    assert agg["acquired"] == 3
    assert agg["acquired_documentary_provenance"] == 1
    assert agg["acquired_technical_provenance"] == 2
    assert agg["acquired_technical_producers"] == ["concept_learning_engine"]
    # The partition is untouched by the derived reading.
    assert agg["signal"] == 0
    assert agg["consolidated"] == 1
    assert agg["signal"] + agg["acquired"] + agg["consolidated"] == 4


def test_aggregate_split_sums_to_acquired_by_construction():
    """The refinement can never disagree with its bucket."""
    kg = _FakeKG()
    for i in range(4):
        _acquired_node(kg, f"tech{i}", ["concept_learning_engine"])
    for i in range(3):
        _acquired_node(kg, f"doc{i}", [f"file:doc{i}.pdf"])
    _verified_node(kg, "Python", ["file:doc.pdf"])

    agg = _aggregate(kg)
    assert agg["acquired"] == 7
    assert (
        agg["acquired_documentary_provenance"]
        + agg["acquired_technical_provenance"]
        == agg["acquired"]
    )


def test_aggregate_without_kg_reports_zero_split_and_no_producer():
    agg = _aggregate(None)
    assert agg["acquired"] == 0
    assert agg["acquired_documentary_provenance"] == 0
    assert agg["acquired_technical_provenance"] == 0
    assert agg["acquired_technical_producers"] == []


def test_admission_stamp_alone_is_not_acquired_nor_documentary():
    """A node whose bare ``source`` is ``file:…`` but with NO ``sources`` entry
    stays a SIGNAL: the origin stamp is admission metadata, not provenance."""
    kg = _FakeKG()
    nid = kg.add_node("Epsilon", verified=False)
    kg.nodes[nid].source = "file:doc.pdf"      # admission stamp only

    agg = _aggregate(kg)
    assert agg["acquired"] == 0
    assert agg["acquired_documentary_provenance"] == 0
    assert agg["signal"] == 1


def test_verified_node_with_a_producer_name_stays_consolidated():
    """The split reads the ACQUIRED bucket only; a verified node is consolidated
    whatever its provenance class."""
    kg = _FakeKG()
    _verified_node(kg, "Omega", ["concept_learning_engine"])
    agg = _aggregate(kg)
    assert agg["consolidated"] == 1
    assert agg["acquired"] == 0
    assert agg["acquired_technical_provenance"] == 0


def test_producers_are_sorted_and_deduplicated():
    kg = _FakeKG()
    _acquired_node(kg, "a", ["engine_b", "engine_a"])
    _acquired_node(kg, "b", ["engine_a"])
    agg = _aggregate(kg)
    assert agg["acquired_technical_producers"] == ["engine_a", "engine_b"]


# ── render: additive disclosure ──────────────────────────────────────────


def test_render_discloses_the_documentary_split():
    kg = _FakeKG()
    _acquired_node(kg, "language", ["concept_learning_engine"])
    _acquired_node(kg, "Alpha", ["file:doc.pdf"])
    agg = _aggregate(kg)

    text = _render(agg)
    assert "• Acquisiti: 2" in text
    assert (
        "• di cui da fonte documentale: 1; provenienza solo tecnica: 1 "
        "[produttori: concept_learning_engine]" in text
    )


def test_render_omits_the_split_for_a_legacy_axes_dict():
    """Callers whose dict predates the counters render exactly as before."""
    axes = {
        "signal": 1, "candidate": 0, "validated": 0,
        "acquired": 1, "consolidated": 0, "duplicates": 0,
        "labels": {"signal": ["Epsilon"], "acquired": ["Alpha"]},
    }
    text = _render(axes)
    assert "• Acquisiti: 1" in text
    assert "di cui da fonte documentale" not in text


def test_render_omits_the_split_when_nothing_is_acquired():
    kg = _FakeKG()
    _verified_node(kg, "Python", ["file:doc.pdf"])
    agg = _aggregate(kg)

    text = _render(agg)
    assert "• Acquisiti: 0" in text
    assert "di cui da fonte documentale" not in text


# ── semantics of the real, measured canonical shape ──────────────────────


def test_the_measured_canonical_shape_reads_zero_documentary():
    """Reproduce the real canonical shape: 9 technical acquired nodes stamped by
    ``concept_learning_engine`` and 3 documentary verified nodes."""
    kg = _FakeKG()
    for label in ("language", "millions", "linguaggio", "programmazione"):
        _acquired_node(kg, label, ["concept_learning_engine"])
    _verified_node(kg, "Python", ["file:UR field manual.pdf"])

    agg = _aggregate(kg)
    assert agg["acquired"] == 4
    assert agg["acquired_documentary_provenance"] == 0
    assert agg["acquired_technical_provenance"] == 4
    assert agg["acquired_technical_producers"] == ["concept_learning_engine"]
    assert agg["consolidated"] == 1

    text = _render(agg)
    assert "• di cui da fonte documentale: 0; provenienza solo tecnica: 4" in text


def test_aggregate_is_deterministic_across_calls():
    kg = _FakeKG()
    _acquired_node(kg, "a", ["engine_b"])
    _acquired_node(kg, "b", ["file:x.pdf"])
    first = _aggregate(kg)
    second = _aggregate(kg)
    assert first == second
    assert first["acquired_technical_producers"] == ["engine_b"]
