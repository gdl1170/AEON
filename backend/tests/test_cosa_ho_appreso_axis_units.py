"""COSA HO APPRESO — axis unit/population contract.

Every rendered field must declare WHAT it counts (its population) and HOW it is
to be read: SNAPSHOT (state now), DELTA (per-run event), CENSUS (distinct types)
or RATE (a quotient).  This file pins that contract at the render level so the
report can never again present a per-run episodic 0 ("Concetti aggiunti") as if
it contradicted the graph snapshot ("Acquisiti") — two different populations.

Read-only: builds the render from synthetic axes/summaries, never touches a
store.
"""

from __future__ import annotations

import pytest

from tests.test_cosa_ho_appreso_semantic_contract import (
    _aggregate,
    _CandidateWithHits,
    _Evaluator,
    _kg,
    _Memory,
    _render,
    _summarizer,
)


def _full_axes():
    """Non-abstained axes with one node per KG bucket and one per state."""
    return _aggregate(
        candidates=[
            _CandidateWithHits("V1", state="validated"),
            _CandidateWithHits("P1", state="pending"),
            _CandidateWithHits("R1", state="rejected"),
            _CandidateWithHits("C1", state="conflicting"),
        ],
        kg=_kg(verified=["K1"], provenanced=["A1"], signals=["S1"]),
    )


# ── acquisition axes: SNAPSHOT + declared population ──────────────────────


def test_acquisition_section_declares_snapshot():
    text = _render(_full_axes())
    assert "## Assi di acquisizione" in text
    assert "istantanea" in text
    assert "non un delta" in text


@pytest.mark.parametrize(
    "label,population",
    [
        ("• Nodi KG senza evidenza di acquisizione:", "Nodi KG"),
        ("• Acquisiti:", "nodi KG"),
        ("• Consolidati:", "nodi KG"),
        ("• Candidati:", "CandidateStore"),
        ("• Validati:", "candidati"),
        ("• In attesa di validazione:", "candidati"),
        ("• Rifiutati:", "candidati"),
        ("• In conflitto:", "candidati"),
    ],
)
def test_every_acquisition_axis_declares_its_population(label, population):
    text = _render(_full_axes())
    line = next((ln for ln in text.splitlines() if ln.startswith(label)), None)
    assert line, f"axis line {label!r} not rendered"
    assert population in line, (
        f"{label!r} must declare its population {population!r}: {line!r}"
    )


# ── episodic window: DELTA, named as such, never a KG delta ───────────────


def test_episodic_fields_no_longer_claim_a_kg_delta():
    text = _render(_full_axes())
    assert "Concetti aggiunti" not in text
    assert "Relazioni create" not in text
    assert "finestra episodica" in text
    assert "non delta del grafo" in text


# ── categories: CENSUS, not a delta ───────────────────────────────────────


def test_categories_are_a_census_not_a_delta():
    text = _render(_full_axes())
    line = next((ln for ln in text.splitlines() if "Categorie" in ln), None)
    assert line and "census dei tipi" in line and "non un delta" in line


# ── rates: declared as quotients ──────────────────────────────────────────


def test_consolidation_level_is_a_rate_with_declared_formula():
    text = _render(_full_axes())
    line = next((ln for ln in text.splitlines() if ln.startswith("Livello consolidamento")), None)
    assert line, "consolidation level not rendered"
    assert "consolidati / (acquisiti + consolidati)" in line
    # 1 consolidated / (1 acquired + 1 consolidated) = 50%
    assert line.startswith("Livello consolidamento: 50%")


def test_internal_consistency_is_declared_as_a_heuristic_score():
    hist = [0.4, 0.4, 0.4, 0.4, 0.3]
    summary = _summarizer(memory=_Memory([]), evaluator=_Evaluator(hist)).summarize()
    text = _render(_full_axes(), summary)
    line = next((ln for ln in text.splitlines() if "Punteggio euristico" in ln), None)
    assert line and "lunghezza e confidenza" in line


# ── the two pipelines are two populations, not one ladder ─────────────────


def test_counts_are_two_disjoint_populations_not_one_ladder():
    axes = _full_axes()
    # KG buckets partition the graph; candidate states partition the store.
    assert axes["signal"] + axes["acquired"] + axes["consolidated"] == 3
    assert (
        axes["validated"] + axes["pending"] + axes["rejected"] + axes["conflicting"]
        == axes["candidate"]
    )
    # The candidate total may exceed the KG node total: different populations.
    assert axes["candidate"] == 4
    assert axes["signal"] + axes["acquired"] + axes["consolidated"] == 3


def test_render_numbers_match_the_axes_snapshot():
    axes = _full_axes()
    text = _render(axes)
    assert f"• Nodi KG senza evidenza di acquisizione: {axes['signal']}" in text
    assert f"• Acquisiti: {axes['acquired']}" in text
    assert f"• Consolidati: {axes['consolidated']}" in text
    assert f"• Candidati: {axes['candidate']}" in text


# ── bounded lists: a truncated sample must declare it ─────────────────────


def _axes_with_acquired(n):
    """Axes whose acquired axis holds ``n`` labelled nodes."""
    axes = _full_axes()
    axes["acquired"] = n
    axes.setdefault("labels", {})["acquired"] = [
        f"concetto acquisito {i}" for i in range(n)
    ]
    return axes


def test_truncated_axis_list_declares_its_sample_size():
    text = _render(_axes_with_acquired(9))
    # The list shows at most 8, but the heading must say so explicitly:
    # a reader can no longer see "8 bullets" under "Acquisiti: 9" as a bug.
    head = next(l for l in text.splitlines()
                if l.startswith("## Conoscenze acquisite"))
    # The heading also names the population: these are KG nodes carrying the
    # producer's TECHNICAL provenance, not a documentary acquisition.
    assert "— nodi KG con provenienza tecnica" in head
    assert "(mostrate 8 di 9)" in head


def test_untruncated_axis_list_declares_its_full_count():
    text = _render(_axes_with_acquired(3))
    head = next(l for l in text.splitlines() if "Conoscenze acquisite" in l)
    assert "— nodi KG con provenienza tecnica" in head
    assert head.endswith("(3)")
    assert "mostrate" not in head
