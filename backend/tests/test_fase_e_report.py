"""FASE E — 'COSA HO APPRESO' report acquisition-axes regression tests.

The report must expose the three DISTINCT acquisition axes that the FASE A
groundwork reserved on ``KnowledgeSummary.evolution``:

    candidate (acquisito)  -> knowledge that entered the pipeline but is not
                              yet validated/consolidated
    validated              -> concepts/structure that passed validation
    consolidated           -> consolidated knowledge statements (the only
                              axis that feeds consolidated_knowledge)

Strategy: test-first; each test locks the report contract WITHOUT changing
the summarizer pipeline, the candidate lifecycle or the Knowledge Graph.
"""

from core.cognitive.knowledge_summarizer import (
    KnowledgeSummary,
    KnowledgeSummaryBuilder,
)


def _summary(**overrides):
    base = dict(
        new_concepts=[
            {"label": "intelligenza artificiale", "confidence": 0.6,
             "is_emergent": False},
            {"label": "reti neurali", "confidence": 0.45, "is_emergent": True},
        ],
        new_relations=[
            {"source": "intelligenza artificiale", "relation": "usa",
             "target": "reti neurali", "sources": 1},
        ],
        consolidated_knowledge=[
            {"statement": "L'intelligenza artificiale migliora la produttività.",
             "confidence": 0.7},
        ],
        evolution={
            "new_concepts": 2,
            "knowledge_consolidated": 1,
            "relations_created": 1,
            "relations_strengthened": 0,
            "duplicates_removed": 0,
        },
        consolidation_level=0.5,
    )
    base.update(overrides)
    return KnowledgeSummary(**base)


def test_to_dict_exposes_acquisition_axes():
    """The report payload must expose candidate/validated/consolidated as
    DISTINCT counts, never a single merged number."""
    d = _summary().to_dict()
    assert "acquisition" in d
    axes = d["acquisition"]
    assert {"candidate", "validated", "consolidated"} <= set(axes.keys())


def test_consolidated_axis_equals_statements():
    """The consolidated axis must equal the number of consolidated knowledge
    statements — never the total concept count."""
    d = _summary().to_dict()
    assert d["acquisition"]["consolidated"] == 1


def test_candidate_vs_validated_are_separate():
    """Emergent (unproven) concepts count as candidates, non-emergent as
    validated — and the two must never be merged into one number."""
    s = _summary()
    ax = s.to_dict()["acquisition"]
    candidate = sum(1 for c in s.new_concepts if c.get("is_emergent"))
    validated = sum(1 for c in s.new_concepts if not c.get("is_emergent"))
    assert ax["candidate"] == candidate
    assert ax["validated"] == validated
    assert ax["candidate"] + ax["validated"] == len(s.new_concepts)


def test_validated_axis_is_not_always_zero():
    ax = _summary().to_dict()["acquisition"]
    assert ax["validated"] >= 1


def test_build_renders_acquisition_section():
    """The COSA HO APPRESO cognitive render must show a dedicated acquisition
    section separating the axes with labels, headers included."""
    text = KnowledgeSummaryBuilder.build_cognitive(
        _summary()
    )
    assert "acquisizione" in text.lower()
    assert "candidat" in text.lower()
    assert "consolidat" in text.lower()


def test_build_does_not_merge_axes_counts():
    text = KnowledgeSummaryBuilder.build_cognitive(
        _summary(consolidated_knowledge=[])
    )
    assert "0" in text  # consolidated = 0 must be visible as its own axis


def test_to_dict_exposes_full_ladder_axes():
    """The report must expose the full status ladder axes:
    signal/candidate/validated/acquired/consolidated plus duplicates and
    discarded — each as a distinct count."""
    d = _summary().to_dict()
    axes = d["acquisition"]
    expected = {"signal", "candidate", "validated", "acquired",
                "consolidated", "duplicates", "discarded"}
    assert expected <= set(axes.keys())


def test_consolidated_never_inflated_by_non_kg_items():
    """Never report non-KG items as consolidated: the consolidated axis is
    the consolidated statements only, never candidates or signals."""
    s = _summary()
    ax = s.to_dict()["acquisition"]
    assert ax["consolidated"] == len(s.consolidated_knowledge)
    assert ax["consolidated"] < len(s.new_concepts)


def test_acquired_distinct_from_candidate():
    """acquired (learned in graph, not consolidated) is its own axis, never
    merged into candidate or validated."""
    d = _summary().to_dict()["acquisition"]
    assert "acquired" in d
    assert d["acquired"] >= 0


def test_build_renders_new_ladder_axes():
    text = KnowledgeSummaryBuilder.build_cognitive(_summary())
    low = text.lower()
    assert "segnali" in low
    assert "acquisiti" in low
    assert "duplicati" in low
    assert "scartati" in low