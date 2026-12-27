"""Sample lists name each subject once; an empty episodic window says so.

Report 2026-11-07: "Candidati estratti (mostrate 8 di 251)" listed
"Ultimate Raspberry" three times (three candidates, one subject), and
"Concetti estratti a bassa confidenza: 0" / "Duplicati in memoria episodica: 0"
were zeros of an empty EvolutionaryMemory window, read as measurements.
"""
from core.cognitive.knowledge_summarizer import KnowledgeSummary, KnowledgeSummaryBuilder


def _axes(**labels):
    return {
        "signal": 243, "candidate": 251, "pending": 17, "rejected": 31, "conflicting": 0,
        "validated": 203, "acquired": 9, "consolidated": 3, "duplicates": 51,
        "consolidation_level": 0.25,
        "labels": {"signal": [], "candidate": [], "validated": [], "acquired": [],
                   "consolidated": [], **labels},
    }


def _render(axes, **kw):
    return KnowledgeSummaryBuilder.build_cognitive(KnowledgeSummary(**kw), state_axes=axes)


def _section(text, title):
    return text.split(f"## {title}", 1)[1].split("\n## ", 1)[0]


def test_a_subject_appears_once_in_the_sample():
    cands = ["Ultimate Raspberry", "sistema operativo", "Python", "Ultimate Raspberry",
             "ultimate raspberry", "Linux"]
    sec = _section(_render(_axes(candidate=cands)), "Candidati estratti")
    bullets = [l for l in sec.splitlines() if l.startswith("• ")]
    assert bullets == ["• Ultimate Raspberry", "• sistema operativo", "• Python", "• Linux"]


def test_the_candidate_headings_declare_the_subject_listing():
    text = _render(_axes(candidate=["Python"], validated=["Python"]))
    assert "## Candidati estratti — candidati del CandidateStore, elencati per soggetto distinto" in text
    assert ("## Conoscenze validate — candidati del CandidateStore, non nodi del KG; "
            "elencati per soggetto distinto") in text


def test_the_sample_still_counts_the_whole_population():
    cands = [f"c{i}" for i in range(20)] + ["c1"] * 5
    assert "(mostrate 8 di 251)" in _render(_axes(candidate=cands))


def test_an_empty_window_marks_the_episodic_zeros():
    limits = _section(_render(_axes(signal=["x"])), "Limiti attuali")
    assert "bassa confidenza (<50%, memoria episodica): 0 (finestra vuota" in limits
    assert "Duplicati in memoria episodica (dedupe dei contenuti): 0 (finestra vuota" in limits


def test_a_populated_window_shows_a_plain_measure():
    limits = _section(_render(_axes(signal=["x"]), covered_experiences=4), "Limiti attuali")
    assert "finestra vuota" not in limits
