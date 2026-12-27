"""Canaries for the P0 read-path fix: /ask "cosa hai appreso?" must render the
real acquisition state (validated/acquired/consolidated) even when the
EvolutionaryMemory-derived summary is structurally empty, and must abstain only
when the authoritative state axes are genuinely empty.

Invariant under test (proven on the certified 22nd blob):
    labels[X] ⊆ counts[X] for every axis X in kwargs order
    counts are authoritative; labels are presentation-only.
    bool(labels) alone must NEVER gate knowledge rendering.

Canaries:
  #1  empty summary + real state_axes(render)   -> sections rendered   (RED pre-fix)
  #2  empty summary + empty state_axes          -> verbatim abstention  (GREEN always)
  #3  summary empty + counts 0 + labels != []   -> abstention + StateAxesIncoherent
  #4  consolidated>0 with validated=0/acq=0     -> consolidated NOT rendered
"""

import logging

from core.cognitive.knowledge_summarizer import (
    KnowledgeSummary,
    KnowledgeSummaryBuilder,
)

ABSTENTION = (
    "Non ho ancora abbastanza conoscenze consolidate per "
    "costruire una sintesi affidabile."
)


def _real_state_axes() -> dict:
    """Shape observed on the certified 22nd blob (labels ⊆ counts)."""
    return {
        "signal": 2,
        "candidate": 2,
        "validated": 2,
        "acquired": 1,
        "consolidated": 1,
        "pending": 1,
        "rejected": 2,
        "conflicting": 1,
        "duplicates": 3,
        "labels": {
            "signal": ["Sigma"],
            "candidate": ["Lambda"],
            "validated": ["Alpha", "Beta"],
            "acquired": ["Gamma"],
            "consolidated": ["Delta"],
        },
    }


def test_canary_1_state_axes_rendered_on_empty_summary():
    """Empty episodic summary, but the state axes carry real knowledge.

    Pre-fix the early return on concepts/relations/knowledge swallows the
    authoritative state and emits the abstention. Post-fix the sections and
    the acquisition-axes block are rendered from state_axes.
    """
    text = KnowledgeSummaryBuilder.build_cognitive(
        KnowledgeSummary(),
        state_axes=_real_state_axes(),
    )
    assert ABSTENTION not in text
    assert "## Conoscenze validate" in text
    assert "• Alpha" in text and "• Beta" in text
    assert "## Conoscenze acquisite" in text
    assert "• Gamma" in text
    assert "## Conoscenze consolidate" in text
    assert "• Delta" in text
    assert "• Nodi KG senza evidenza di acquisizione: 2" in text
    assert "• Validati: 2" in text
    assert "• Acquisiti: 1" in text
    assert "• Consolidati: 1" in text


def test_canary_2_verbatim_abstention_when_truly_empty():
    """No concepts, no relations, no knowledge AND empty authoritative axes:
    the abstention must stay verbatim (honest "nothing consolidated yet")."""
    text = KnowledgeSummaryBuilder.build_cognitive(
        KnowledgeSummary(),
        state_axes={},
    )
    assert ABSTENTION in text
    assert "## Conoscenze validate" not in text
    assert "## Conoscenze acquisite" not in text
    assert "## Conoscenze consolidate" not in text


def test_canary_3_labels_without_counts_abstains_with_warning(caplog):
    """Labels present but every count zero is an incoherent state: counts are
    authoritative, so the render must abstain AND log StateAxesIncoherent."""
    with caplog.at_level(logging.WARNING, logger="aeon.knowledge_summarizer"):
        text = KnowledgeSummaryBuilder.build_cognitive(
            KnowledgeSummary(),
            state_axes={
                "signal": 0,
                "candidate": 0,
                "validated": 0,
                "acquired": 0,
                "consolidated": 0,
                "labels": {
                    "validated": ["Alpha"],
                    "acquired": ["Gamma"],
                },
            },
        )
    assert ABSTENTION in text
    warnings = [
        r.getMessage()
        for r in caplog.records
        if r.getMessage().startswith("StateAxesIncoherent")
    ]
    assert warnings, "expected a StateAxesIncoherent warning"


def test_canary_4_consolidated_never_without_validated_and_acquired():
    """consolidated>0 with validated=0 and acquired=0 is epistemically
    impossible (coherence rule): the consolidated section must NOT render even
    though other axes (signal) provide knowledge to display."""
    text = KnowledgeSummaryBuilder.build_cognitive(
        KnowledgeSummary(),
        state_axes={
            "signal": 1,
            "candidate": 0,
            "validated": 0,
            "acquired": 0,
            "consolidated": 3,
            "labels": {
                "signal": ["Sigma"],
                "consolidated": ["Delta1", "Delta2", "Delta3"],
            },
        },
    )
    assert ABSTENTION not in text
    assert "## Nodi KG senza evidenza di acquisizione" in text
    assert "## Conoscenze consolidate" not in text
