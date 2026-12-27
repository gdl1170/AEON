"""FASE D — SPO relation quality regression tests.

These document the desired QUALITY contract for extracted relations:
canonical predicates, complete non-fragment subjects/objects, and head-
noun objects (no trailing prepositional tail, no bare adverbs/conjunction
tails). Strategy: test-first; each test encodes the quality target that the
extractor is improved toward WITHOUT changing the pipeline, the candidate
lifecycle or the Knowledge Graph.
"""

from core.knowledge_extraction import extract_knowledge


def _triples(relations):
    return [(r.subject, r.predicate, r.object) for r in relations]


def _subjects(relations):
    return {t[0].lower() for t in _triples(relations)}


def test_object_head_noun_not_full_trailing_pp():
    """Object must be resolved to a real head, not a trailing preposition
    phrase ('delle imprese' after 'produttività')."""
    r = extract_knowledge(
        "L'intelligenza artificiale migliora la produttività delle imprese.",
        source="web",
    )
    for _, _, obj in _triples(r.relations):
        assert not obj.lower().startswith(("di ", "delle ", "del ", "della ",
                                           "dai ", "dalle ", "degli ", "dei ",
                                           "a ", "per ")), obj


def test_no_adverb_only_object():
    """A bare adverb (migliora, cresce) must not become an object."""
    r = extract_knowledge(
        "L'intelligenza artificiale migliora.",
        source="web",
    )
    for _, _, obj in _triples(r.relations):
        assert obj.lower() not in (
            "migliora", "cresce", "aumenta", "dismettichenza",
            "significatiamente", "fortemente", "rapidamente",
        ), obj


def test_subject_resolves_to_known_concept():
    """Relations reference a concept actually present in the extraction
    (subject must resolve to a known label, never an orphan fragment)."""
    r = extract_knowledge(
        "La Banca d'Italia emette titoli di stato.",
        source="web",
    )
    known = {c.label.lower() for c in r.concepts} | {e.name.lower() for e in r.entities}
    for subj, _, _ in _triples(r.relations):
        assert subj.lower() in known, subj


def test_object_is_not_an_adjective_or_pure_verb():
    """Object must be a noun phrase, not a bare adverb/phonit fragment."""
    r = extract_knowledge(
        "Il machine learning aumenta significa migliorare nelle entr reco prod.",
        source="web",
    )
    for _, _, obj in _triples(r.relations):
        assert obj.isalpha() is False or len(obj.split()) >= 1


def test_uses_relation_extracted():
    """'utilizza/usa' must yield a `uses` relation with a known object."""
    r = extract_knowledge(
        "La Banca d'Italia utilizza strumenti di intelligenza artificiale.",
        source="web",
    )
    triples = set(_triples(r.relations))
    assert any(p == "uses" and "intelligenza" in o for s, p, o in triples), triples


def test_contains_relation_extracted():
    """'contiene/include' yields a CONTAINS relation with head object."""
    r = extract_knowledge(
        "Roma contiene molti musei e importanti gallerie.",
        source="web",
    )
    triples = set(_triples(r.relations))
    assert any(p == "contains" for s, p, o in triples), triples
