"""FASE A — regression tests on noisy web-acquisition cases.

These tests document the CURRENT behavior of the acquisition pipeline on
structural/navigation noise that should never become knowledge:

    "Sito", "Page", "Comune", "Homepage", "Uffici", "Servizi"

Strategy: test-first. Each test encodes the desired quality contract; the
implementation is improved in a later phase (conservative filter) without
changing the pipeline, the candidate lifecycle or the Knowledge Graph.
"""

from core.knowledge_extraction import (
    SemanticNormalizer,
    extract_knowledge,
    is_noise_label,
)

# ── individual navigation tokens ─────────────────────────────────────────────


def test_nav_tokens_not_autonomous_concepts():
    """Standalone structural/navigation tokens must never become concepts."""
    for token in ("Sito", "Page", "Comune", "Homepage", "Uffici", "Servizi"):
        r = extract_knowledge(token, source="web")
        assert [c.label for c in r.concepts] == [], token
        assert [e.name for e in r.entities] == [], token


def test_nav_tokens_label_flagged_noise():
    """The label filter must recognize the navigation tokens directly."""
    for token in ("Sito", "Page", "Comune", "Homepage", "Uffici", "Servizi"):
        assert is_noise_label(token) is True, token


def test_nav_menu_line_produces_nothing():
    """A menu/breadcrumb line of pure navigation items yields no knowledge."""
    r = extract_knowledge(
        "Home | Servizi | Uffici | Contatti | Accedi | Newsletter",
        source="web",
    )
    assert r.concepts == []
    assert r.entities == []
    assert r.relations == []


# ── navigation words must survive in real prose ──────────────────────────────


def test_comune_in_real_prose_kept():
    """'Comune' inside a real institution name is meaningful and must stay."""
    r = extract_knowledge(
        "Il Comune di Modena gestisce i servizi pubblici per i cittadini.",
        source="web",
    )
    names = [e.name.lower() for e in r.entities]
    assert any("comune" in n for n in names)


def test_no_leading_preposition_on_entity():
    """A leading preposition ('Nel') must never prefix an entity name."""
    r = extract_knowledge(
        "Nel Comune di Roma i cittadini trovano gli uffici e i servizi.",
        source="web",
    )
    names = [e.name.lower() for e in r.entities]
    for n in names:
        assert not n.startswith("nel "), n


# ── conservative filter must not touch validated knowledge ──────────────────


def test_filter_does_not_drop_real_concepts():
    """Real, domain-bearing concepts survive the noise filter unchanged."""
    r = extract_knowledge(
        "L'intelligenza artificiale generativa migliora la produttività "
        "delle imprese e trasforma i processi produttivi.",
        source="web",
    )
    labels = [c.label.lower() for c in r.concepts]
    assert any("intelligenza artificiale" in l for l in labels)


# ── state separation: extraction never bypasses the pipeline ────────────────


def test_extraction_only_produces_candidates_not_kg_writes():
    """Acquisition states are separated: extracted knowledge is 'acquisito',
    consolidation happens only through CandidateStore → ValidationPipeline
    → KAE → KG (verified). No direct KG write from extraction."""
    from core.knowledge_extraction import submit_extracted_knowledge

    class _C:
        def __init__(self, s, p, o, i):
            self.subject, self.predicate, self.object, self.id = s, p, o, i

    class _S:
        def __init__(self):
            self.items = []

        def all(self):
            return self.items

    class _A:
        def __init__(self):
            self.candidates = _S()

        def submit_candidate(self, subject, predicate, object, source="web",
                             extraction_confidence=0.5, evidence=None,
                             context="", provenance=None):
            c = _C(subject, predicate, object, f"c{len(self.candidates.items)}")
            self.candidates.items.append(c)
            return c

    # RC-7/RC-8 realignment (2026-10-19): only a relation carrying EXTRACTED
    # evidence is handed to validation. A mention-only sentence is rejected
    # explicitly, so the probe carries a real relation and the refusal path is
    # asserted on its own instead of being silently skipped.
    a = _A()
    r = extract_knowledge(
        "Il Comune di Modena è un ente locale.",
        source="web",
    )
    summary = submit_extracted_knowledge(a, r, source="web")
    assert summary["candidates_submitted"] >= 1
    # every item landed in the candidate store (acquisito), nothing was written
    # directly to a Knowledge Graph.
    assert a.candidates.items
    assert any(c.predicate == "is_a" for c in a.candidates.items)

    # Structural guard, not a promise: the producer has no KG entry point at
    # all, so no path through it can write the graph directly.
    import inspect

    from core import knowledge_extraction as _ke
    _src = inspect.getsource(_ke)
    assert ".ingest_node(" not in _src
    assert ".ingest_edge(" not in _src

    # Mention-only content: explicit refusal, still no graph write.
    b = _A()
    # A TRUE bare mention. "Il Comune di Modena pubblica il bilancio annuale."
    # stopped being one on 2026-10-20: the action frames (RC-10 batch 3) read
    # "pubblica" as the predicate ``writes`` (asserted below).
    r2 = extract_knowledge(
        "Si parla del Comune di Modena.",
        source="web",
    )
    assert r2.relations == []
    s2 = submit_extracted_knowledge(b, r2, source="web")
    assert s2["candidates_submitted"] == 0
    assert s2["candidates_without_extracted_evidence"] >= 1

    # Counterpart: the asserted relation is submitted as a candidate, with the
    # sentence as evidence — still a candidate, never a direct graph write.
    c = _A()
    r3 = extract_knowledge(
        "Il Comune di Modena pubblica il bilancio annuale.",
        source="web",
    )
    assert [(x.subject, x.predicate, x.object) for x in r3.relations] == [
        ("Comune di Modena", "writes", "bilancio annuale")]
    s3 = submit_extracted_knowledge(c, r3, source="web")
    assert s3["candidates_submitted"] == 1
    assert any(k.predicate == "writes" for k in c.candidates.items)


# ── normalization groundwork for dedup (FASE C will strengthen) ─────────────


def test_html_entities_are_not_distinct_labels():
    """HTML-encoded labels must normalize to the same key as plain text."""
    n = SemanticNormalizer()
    assert n.key("Economia &amp; Finanza") == n.key("Economia & Finanza")


def test_case_whitespace_dedup_merge():
    """Equivalent concepts differing only in case/whitespace collapse."""
    n = SemanticNormalizer()
    merged = n.deduplicate([
        {"label": "Comune di Roma", "confidence": 0.8, "evidence": ["a"]},
        {"label": "comune  di  roma", "confidence": 0.7, "evidence": ["b"]},
    ])
    assert len(merged) == 1
    assert merged[0]["label"] == "Comune di Roma"


# ── report precision groundwork (FASE E will separate counts) ───────────────


def test_report_has_distinct_acquisition_axes():
    """The COSA HO APPRESO report must separate candidate vs validated vs
    consolidation axes (documented, enforced later in FASE E)."""
    import core.cognitive.knowledge_summarizer as ks
    bucket = ks.KnowledgeSummary(
        new_concepts=[{"label": "x"}],
        new_relations=[{"source": "a", "relation": "b", "target": "c"}],
        consolidated_knowledge=[{"statement": "s"}],
        evolution={
            "new_concepts": 1,
            "knowledge_consolidated": 1,
            "relations_created": 1,
            "relations_strengthened": 0,
            "duplicates_removed": 0,
        },
        consolidation_level=0.5,
    )
    # The report source model must keep the distinct acquisition axes that
    # FASE E will split into: candidate / validated / consolidation.
    d = bucket.to_dict()
    assert d["evolution"]["new_concepts"] == 1
    assert d["consolidation_level"] == 0.5
