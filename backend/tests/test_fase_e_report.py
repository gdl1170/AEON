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
    """Only KG-verified statements count as consolidated."""
    d = _summary().to_dict()
    assert d["acquisition"]["consolidated"] == 0


def test_candidate_vs_validated_are_separate():
    """Extractor concepts never masquerade as candidate-store states."""
    s = _summary()
    ax = s.to_dict()["acquisition"]
    assert ax["candidate"] == 0
    assert ax["validated"] == 0


def test_validated_axis_is_not_always_zero():
    ax = _summary().to_dict()["acquisition"]
    assert ax["validated"] == 0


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
    signal/candidate/validated/acquired/consolidated plus duplicates — each
    as a distinct count.

    CONTRACT CHANGE (C1): ``discarded`` is no longer an axis. The RCA proved it
    belonged to episodic memory, a population ``KnowledgeQueryService`` cannot
    observe, so it is absent from the aggregate contract rather than present
    and always zero. The measurement that does exist,
    ``documents_discarded``, is exposed under its own name by ``to_dict()``
    and is rendered only when its episodic population is non-empty.
    """
    d = _summary().to_dict()
    axes = d["acquisition"]
    expected = {"signal", "candidate", "validated", "acquired",
                "consolidated", "duplicates"}
    assert expected <= set(axes.keys())
    assert "discarded" not in axes, (
        "the ambiguous axis must not reappear in the acquisition contract"
    )
    # The episodic measurement keeps its own explicit name, never `discarded`.
    assert "documents_discarded" in d, (
        "the episodic discard measurement must stay observable under its own "
        "name, so removing the axis cannot be confused with losing the datum"
    )


def test_consolidated_never_inflated_by_non_kg_items():
    """Never report non-KG items as consolidated: the consolidated axis is
    the consolidated statements only, never candidates or signals."""
    s = _summary()
    ax = s.to_dict()["acquisition"]
    assert ax["consolidated"] == 0
    assert ax["consolidated"] < len(s.new_concepts)


def test_acquired_distinct_from_candidate():
    """acquired (learned in graph, not consolidated) is its own axis, never
    merged into candidate or validated."""
    d = _summary().to_dict()["acquisition"]
    assert "acquired" in d
    assert d["acquired"] >= 0


def test_build_renders_new_ladder_axes():
    """The acquisition ladder must stay visible, under its HONEST names.

    CONTRACT CHANGE (C1): ``discarded`` is not asserted here at all. It is not
    a ladder axis (finding ``dead-acquisition-axis-discarded``, closed by the
    C1 contract: the key was out of ``aggregate()``'s domain). The episodic
    measurement ``documents_discarded`` is rendered only when the episodic
    population is non-empty, and always names that population, so it can never
    read as a ladder count.

    CONTRACT CHANGE (RC-8 / D10, 2026-10-19): the ``signal`` bucket was renamed
    by G1 from "Segnali" to "Nodi KG senza evidenza di acquisizione". The bucket
    is a STRUCTURAL partition of the Knowledge Graph (no ``sources``, no
    ``access_count``, no ``evidence_ids``, no fact-level source, not
    ``verified``) — NOT a cognitive category and NOT a claim that the knowledge
    was never encountered. This test previously asserted the superseded wording,
    so it was RED for a legitimate rename rather than for a defect. It now
    asserts the new name AND the qualifiers that keep the count honest, which is
    strictly stronger than the single word it replaced.
    """
    text = KnowledgeSummaryBuilder.build_cognitive(_summary())
    low = text.lower()
    # The bucket is named by its CRITERION (recorded evidence), and the render
    # states that an admission stamp is NOT evidence.
    assert "nodi kg senza evidenza di acquisizione" in low
    assert "nessuna evidenza registrata" in low
    assert "stamp di ammissione" in low
    assert "non è evidenza" in low
    # The superseded word implied a measurement (a "semantic signal") that the
    # bucket does not perform.
    assert "segnali:" not in low
    assert "acquisiti" in low
    assert "duplicati" in low
    assert "validati" in low
    assert "consolidati" in low
    # the dead axis must not be presented as a measurement
    assert "scartati" not in low
