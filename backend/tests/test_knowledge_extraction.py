"""Semantic knowledge extraction pipeline tests.

Web content must be distilled into real entities, concepts and SPO
relations with provenance — never opaque fragments. These tests verify
the canonical extraction pipeline: cleaning, entity/concept typing,
relation extraction, provenance and the CandidateKnowledge submit path
with deduplication (requirements 6 and 7).
"""

from core.knowledge_extraction import (
    EXTRACTOR_VERSION,
    SemanticNormalizer,
    build_provenance,
    clean_web_content,
    extract_knowledge,
    submit_extracted_knowledge,
)
from core.knowledge_facts import Provenance


def _names(items):
    return [getattr(i, "name", None) or i.get("name") for i in items]


def _triples(relations):
    return [(r.subject, r.predicate, r.object) for r in relations]


class _FakeCandidate:
    def __init__(self, subject, predicate, obj, cid, provenance=None,
                 evidence=None):
        self.subject = subject
        self.predicate = predicate
        self.object = obj
        self.id = cid
        self.sources = 1
        self.provenance = list(provenance or [])
        self.evidence = list(evidence or [])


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
                         extraction_confidence=0.5, evidence=None,
                         context="", provenance=None):
        self._counter += 1
        c = _FakeCandidate(subject, predicate, object,
                           f"cand_{self._counter}",
                           provenance=provenance, evidence=evidence)
        self.candidates.items.append(c)
        self.submitted.append((subject, predicate, object))
        return c

    def ingest_node(self, label, node_type, description, confidence,
                    source):
        self.nodes.append(label)
        return f"node_{len(self.nodes)}"


def test_extracts_dior_relation_without_fragments():
    r = extract_knowledge(
        "Jonathan Anderson è il nuovo direttore creativo di Dior. "
        "Trump annuncia la ripresa dei negoziati con l'Iran.",
        source="web:IT:repubblica",
        url="https://repubblica.it/x",
    )
    triples = _triples(r.relations)
    assert ("Jonathan Anderson", "associated_with", "Dior") in triples
    assert r.relations[0].evidence
    names = [e.name.lower() for e in r.entities]
    assert "jonathan anderson" in names
    assert "dior" in names
    assert "iran" in names
    for e in r.entities:
        assert e.type in {"persona", "azienda", "luogo", "organizzazione",
                          "evento", "tecnologia", "entità"}


def test_article_lead_is_not_a_relation_subject():
    r = extract_knowledge(
        "Alla guida di Dior, la nuova campagna di marketing vede il ritorno "
        "dello stilista Galliano. Dior guida la nuova campagna di marketing.",
        source="web:IT:repubblica",
    )
    assert r.relations == []
    names = [e.name.lower() for e in r.entities]
    assert "dior" in names
    assert all(not name.startswith("alla ") for name in names)


def test_clean_web_content_strips_html_and_boilerplate():
    html = ("<html><head><script>x=1</script></head><body>"
            "<nav>Home</nav><p>Ceuta è una enclave spagnola.</p>"
            "<footer>Copyright © 2026 RTI Tutti i diritti riservati</footer>"
            "</body></html>")
    clean, paragraphs = clean_web_content(html)
    assert "Ceuta è una enclave spagnola." in clean
    assert paragraphs == ["Ceuta è una enclave spagnola."]
    assert "cookie" not in clean.lower()
    assert "http" not in clean.lower()


def test_empty_content_yields_empty_result():
    r = extract_knowledge("", source="web:IT:ansa")
    assert r.relations == []
    assert r.concepts == []
    assert r.entities == []
    assert r.source == "web:IT:ansa"


def test_extractor_version_reported():
    r = extract_knowledge("Jonathan Anderson dirige Dior.", source="web")
    assert r.extractor_version == EXTRACTOR_VERSION == "2.0.0"
    assert r.to_dict()["extractor_version"] == EXTRACTOR_VERSION


def test_build_provenance_carries_source_url_and_version():
    p = build_provenance(
        source="web:IT:repubblica",
        url="https://repubblica.it/x",
        excerpt="Jonathan Anderson è il nuovo direttore creativo di Dior.",
    )
    assert isinstance(p, Provenance)
    assert p.source == "web:IT:repubblica"
    assert p.url == "https://repubblica.it/x"
    assert p.document_version == EXTRACTOR_VERSION
    assert "Anderson" in p.excerpt


def test_submit_extracted_knowledge_submits_candidates():
    acquisition = _FakeAcquisition()
    r = extract_knowledge(
        "Jonathan Anderson è il nuovo direttore creativo di Dior.",
        source="web:IT:repubblica",
        url="https://repubblica.it/x",
    )
    summary = submit_extracted_knowledge(acquisition, r, source="web:IT:repubblica")
    assert summary["candidates_submitted"] == 1
    assert len(summary["candidate_ids"]) == 1
    assert ("Jonathan Anderson", "associated_with", "Dior") in acquisition.submitted
    candidate = acquisition.candidates.items[0]
    assert candidate.sources == 1
    assert candidate.provenance[0].source == "web:IT:repubblica"


def test_submit_extracted_knowledge_deduplicates():
    acquisition = _FakeAcquisition()
    r = extract_knowledge(
        "Jonathan Anderson è il nuovo direttore creativo di Dior.",
        source="web:IT:repubblica",
    )
    first = submit_extracted_knowledge(acquisition, r, source="web:IT:repubblica")
    assert first["candidates_submitted"] == 1
    second = submit_extracted_knowledge(acquisition, r, source="web:IT:ansa")
    assert second["candidates_submitted"] == 0
    assert second["candidates_duplicated"] == 1
    assert len(acquisition.candidates.items) == 1
    assert acquisition.candidates.items[0].sources == 2


def test_submit_without_acquisition_is_safe():
    r = extract_knowledge(
        "Jonathan Anderson è il nuovo direttore creativo di Dior.",
        source="web",
    )
    summary = submit_extracted_knowledge(None, r, source="web")
    assert summary["candidates_submitted"] == 0
    assert summary["candidate_ids"] == []


def test_semantic_normalizer_unifies_aliases():
    n = SemanticNormalizer()
    assert n.canonical("IA") == "Artificial Intelligence"
    assert n.canonical("intelligenza artificiale") == "Artificial Intelligence"
    assert n.canonical("usa") == "Stati Uniti"
    assert n.canonical("Dior") == "Dior"


def test_semantic_normalizer_deduplicates():
    n = SemanticNormalizer()
    items = [
        {"label": "intelligenza artificiale", "confidence": 0.5,
         "category": "Tecnologia", "evidence": ["a"]},
        {"label": "IA", "confidence": 0.7, "category": "Tecnologia",
         "evidence": ["b"]},
    ]
    merged = n.deduplicate(items)
    assert len(merged) == 1
    assert merged[0]["label"] == "Artificial Intelligence"
    assert merged[0]["confidence"] == 0.7
    assert set(merged[0]["evidence"]) == {"a", "b"}
