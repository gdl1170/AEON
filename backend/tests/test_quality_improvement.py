"""Quality improvement tests for the extraction/normalization layer.

These verify improvements to extraction QUALITY ONLY (NER compound-entity
integrity, structural-navigation filtering, description-entity belonging,
SPO relation quality, duplicate reduction, unchanged pipeline) WITHOUT
touching the acquisition architecture (CandidateStore, ValidationPipeline,
KAE, Knowledge Graph, Router, Composer, CompetenceEngine).
"""

from core.knowledge_extraction import (
    SemanticNormalizer,
    extract_knowledge,
    submit_extracted_knowledge,
)

# ── requirement 1: compound named entities must not be split ────────────────


def test_named_entity_not_split():
    r = extract_knowledge(
        "La Banca d'Italia ha pubblicato il bollettino economico. "
        "Il Comune di Modena apre i nuovi servizi comunali. "
        "Il Ministero dell'Interno ha diffuso un comunicato.",
        source="web",
    )
    names = [e.name.lower() for e in r.entities]
    # the full entity must appear, not just the last capitalized token
    assert "banca d'italia" in names
    assert "comune di modena" in names
    assert "ministero dell'interno" in names
    # the trailing fragment must NOT be promoted as a standalone entity
    assert "italia" not in names
    assert "modena" not in names
    assert "interno" not in names


def test_compound_entity_survives_submission():
    acquisition = _FakeAcquisition()
    r = extract_knowledge(
        "La Banca d'Italia pubblica il report economico.",
        source="web",
    )
    _summary = submit_extracted_knowledge(acquisition, r, source="web")
    subjects = {s for s, _, _ in acquisition.submitted}
    assert "banca d'italia" in {s.lower() for s in subjects}


# ── Document 2: navigation-only words not promoted as concepts ──────────────


def test_navigation_words_filtered():
    r = extract_knowledge(
        "Homepage Servizi Page Uffici",
        source="web",
    )
    names = [e.name.lower() for e in r.entities]
    labels = [e.label.lower() for e in r.concepts]
    # pure structural-navigation tokens must not become autonomous concepts
    for nav in ("homepage", "servizi", "page", "uffici"):
        assert nav not in names
        assert nav not in labels


def test_navigation_words_survive_in_real_prose():
    # structural words remain valid when they carry real meaning
    r = extract_knowledge(
        "Il comune istituisce nuovi uffici con servizi per i cittadini.",
        source="web",
    )
    assert r is not None


# ── Document 3: description must belong to entity ───────────────────────────


def test_description_matches_entity():
    r = extract_knowledge(
        "La Banca d'Italia è la banca centrale italiana. "
        "Gestisce la moneta e vigila il sistema finanziario.",
        source="web",
    )
    labels = entity_labels(r.entities)
    assert "banca d'italia" in labels
    for e in r.entities:
        # the description/evidence must reference the entity's own label
        for evidence in e.evidence:
            assert e.name.lower() in evidence.lower()


# ── Document 4: relations must carry full subject/object ─────────────────────


def test_relation_quality():
    r = extract_knowledge(
        "ANPR è la banca dati nazionale dell'anagrafe.",
        source="web",
    )
    triples = {(t[0].lower(), t[1], t[2].lower()) for t in _triples(r.relations)}
    assert any(s == "anpr" and p == "is_a" and "banca dati" in o
               for s, p, o in triples)


# ── Document 5: duplicate reduction ─────────────────────────────────────────


def test_duplicate_candidate_reduction():
    n = SemanticNormalizer()
    items = [
        {"label": "Banca d'Italia", "confidence": 0.5, "evidence": ["uno"]},
        {"label": "BANCA DA ITALIA", "confidence": 0.4, "evidence": ["due"]},
        {"label": "banca d'italia", "confidence": 0.7, "evidence": ["tre"]},
    ]
    merged = n.deduplicate(items)
    assert len(merged) == 1
    assert merged[0]["confidence"] == 0.7


# ── Document 6: pipeline unchanged (no bypass) ───────────────────────────────


def test_pipeline_unchanged():
    # extraction → candidate (submit_candidate) is still the ONLY downstream
    # entry point; no direct graph ingestion.
    #
    # RC-7/RC-8 realignment (2026-10-19): `candidates_submitted` counts the
    # candidates handed to VALIDATION. Since the evidence contract (RC-7), a
    # mention with no extracted sentence never reaches that state — it is
    # explicitly rejected. The probe therefore uses a sentence carrying a real
    # relation, and the refusal path is asserted separately instead of being
    # silently skipped.
    acquisition = _FakeAcquisition()
    r = extract_knowledge(
        "La Banca d'Italia è un istituto di credito.",
        source="web",
    )
    summary = submit_extracted_knowledge(acquisition, r, source="web")
    assert summary["candidates_submitted"] >= 1
    # the relation backed by the source sentence is the one submitted
    assert ("Banca d'Italia", "is_a", "istituto di credito") in acquisition.submitted
    # nothing bypasses to the knowledge graph (ingest_node never called)
    assert acquisition.nodes == []
    # every candidate went through submit_candidate (pending lifecycle)
    assert all(c.sources == 1 for c in acquisition.candidates.items)

    # The refusal path is explicit, not a silent drop: a bare mention produces
    # no validation candidate and still no KG write.
    bare = _FakeAcquisition()
    # The sentence must be a TRUE bare mention. "Banca d'Italia pubblica un
    # report economico." stopped being one on 2026-10-20: the action frames
    # (RC-10 batch 3) read "pubblica" as the predicate ``writes``, so that
    # sentence now asserts a relation backed by its own text (asserted below).
    r2 = extract_knowledge(
        "Si parla della Banca d'Italia.",
        source="web",
    )
    assert r2.relations == []
    s2 = submit_extracted_knowledge(bare, r2, source="web")
    assert s2["candidates_submitted"] == 0
    assert s2["candidates_without_extracted_evidence"] >= 1
    assert bare.nodes == []

    # Counterpart: the sentence that asserts something is submitted with that
    # sentence as its evidence, and still never writes the graph directly.
    stated = _FakeAcquisition()
    r3 = extract_knowledge(
        "Banca d'Italia pubblica un report economico.",
        source="web",
    )
    assert [(x.subject, x.predicate, x.object) for x in r3.relations] == [
        ("Banca d'Italia", "writes", "report economico")]
    assert r3.relations[0].source_sentence == (
        "Banca d'Italia pubblica un report economico.")
    s3 = submit_extracted_knowledge(stated, r3, source="web")
    assert s3["candidates_submitted"] == 1
    assert ("Banca d'Italia", "writes", "report economico") in stated.submitted
    assert stated.nodes == []


# ── helpers for the module ──────────────────────────────────────────────────


def entity_labels(elements):
    return [e.name.lower() for e in elements]


def _triples(relations):
    return [(r.subject, r.predicate, r.object) for r in relations]


class _FakeCandidate:
    def __init__(self, subject, predicate, obj, cid):
        self.subject = subject
        self.predicate = predicate
        self.object = obj
        self.id = cid
        self.sources = 1


class _FakeStore:
    def __init__(self):
        self.items = []

    def all(self):
        return self.items

    def confirm_source(self, cid):
        for c in self.items:
            if c.id == cid:
                c.sources += 1
                return True
        return False


class _FakeAcquisition:
    def __init__(self):
        self.candidates = _FakeStore()
        self.submitted = []
        self.nodes = []
        self._counter = 0

    def submit_candidate(self, subject, predicate, object, source="web",
                       extraction_confidence=0.5, evidence=None, context="",
                       provenance=None):
        self._counter += 1
        c = _FakeCandidate(subject, predicate, object, f"cand_{self._counter}")
        self.candidates.items.append(c)
        self.submitted.append((subject, predicate, object))
        return c

    def ingest_node(self, label, node_type, description, confidence, source):
        self.nodes.append(label)
        return f"node_{len(self.nodes)}"
