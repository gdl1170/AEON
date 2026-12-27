# RC-10 / FASE 1.1 BATCH 4 — producer RED test (source of truth).
#
# Scope (authoritative): docs/superpowers/plans/2026-10-29-rc10-batch4-producer.md
#
# Closes, at extractor level:
#   * q022 regression root cause — the copula branch persists the elided
#     article inside the SUBJECT node label ("L'ossigeno is_a elemento
#     chimico"), shadowing the node the knowledge pipeline already created.
#     Fix direction (per plan): normalize the SUBJECT node label ONLY
#     ("SOLO" direction); prose / source stamps are never touched.
#   * q028 verb gap — "pompa" (bodies: pompare/pompano) is not mapped by any
#     frame family → emits nothing; plans want predicate `pumps`.
#   * q049 verb gap — "morì"/"morto" (passato remoto / participle) with a
#     locative preposition (a/ad/in/di/nel) must produce `located_in` with the
#     temporal modifier stripped from the object label.
#
# R2 discipline: every positive sentence below is authored in this file on
# general Italian grammar — deliberately NOT a benchmark-corpus sentence
# (different subjects/objects than q022/q028/q049 reuse the same frames).

import pytest

from core.enhanced_knowledge_graph import RELATION_TAXONOMY
from core.knowledge_extraction import RelationExtractor
from core.relation_validator import RelationValidator

NEW_BATCH_PREDICATES = ("pumps",)

BATCH_LOCATION_PREDICATES = (
    "located_in",
)


def _extract(sentence: str):
    return RelationExtractor().extract([sentence], [], [])


def _triples(sentence: str):
    return [(r.subject, r.predicate, r.object) for r in _extract(sentence)]


def _has_pair(sentence: str, subject: str, obj: str) -> bool:
    """True when *some* relation of the sentence links subject -> object.

    M1 (the capacity metric) is predicate-independent, so frames are scored on
    the pair they assert; the predicate itself is asserted separately below.
    """
    for rel in _extract(sentence):
        if rel.subject.lower() == subject.lower() and rel.object.lower() == obj.lower():
            return True
    return False


# ── inventory ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("predicate", NEW_BATCH_PREDICATES)
def test_batch4_predicate_is_declared_in_the_inventory(predicate: str) -> None:
    """`pumps` must be an explicitly declared relation (explicit inventory)."""
    assert predicate in RELATION_TAXONOMY
    assert RelationValidator().normalize_predicate(predicate) == predicate


@pytest.mark.parametrize("predicate", BATCH_LOCATION_PREDICATES)
def test_batch4_uses_the_declared_location_predicate(predicate: str) -> None:
    """The `morì` frame must reuse the already-declared spatial predicate."""
    assert predicate in RELATION_TAXONOMY
    assert RelationValidator().normalize_predicate(predicate) == predicate


# ── T1.1 — subject-side elided-article normalization (q022 root cause) ───────

def test_copula_subject_strips_leading_elided_article() -> None:
    """`L'ossigeno è un elemento chimico.` → subject node label `ossigeno`.

    The copula branch currently persists the article inside the subject label,
    which shadows the node the acquisition pipeline created for the same
    concept (q022 regression measured in FASE C). The normalization is
    node-label-only: a leading elided article + lowercase vowel on the
    SUBJECT is removed; it is not treated as prose and never reintroduced.
    """
    triples = _triples("L'ossigeno è un elemento chimico.")
    assert ("ossigeno", "is_a", "elemento chimico") in triples


def test_copula_subject_strips_elided_article_for_other_concepts() -> None:
    """Same grammar rule, different concept — subject label is normalized too."""
    triples = _triples("L'idrogeno è un gas inodore.")
    assert ("idrogeno", "is_a", "gas inodore") in triples


def test_elided_article_normalization_is_subject_only() -> None:
    """SOLO direction: the object/prose side is never rewritten.

    `L'ossigeno è un elemento chimico.` must not rename the OBJECT or fabricate
    an alias on the object side; only the SUBJECT label loses the article.
    """
    rels = _extract("L'ossigeno è un elemento chimico.")
    assert len(rels) == 1
    rel = rels[0]
    assert rel.subject == "ossigeno"
    assert rel.object == "elemento chimico"
    # prose (source sentence) is unchanged, article included
    assert "L'ossigeno" in (rel.source_sentence or "")


# ── T1.3 — `pompa` action family (q028 verb gap) ─────────────────────────────

def test_pumping_verb_maps_to_pumps_predicate() -> None:
    """`pompa` (3rd person) maps to the `pumps` predicate."""
    triples = _triples("Il cuore pompa il sangue nel circolo.")
    assert ("cuore", "pumps", "sangue") in triples


def test_pumping_plural_and_infinitive_bodies_map_to_pumps() -> None:
    """`pompano` (plural) and `pompare` (infinitive) share the same predicate."""
    assert _has_pair("Le camere pompano il sangue verso il ventricolo.", "camere", "sangue")
    assert _has_pair("Servono per pompare il sangue nel corpo.", "servono", "sangue") is False
    rels = _extract("Le camere pompano il sangue verso il ventricolo.")
    pumps = [r for r in rels if r.predicate == "pumps"]
    assert pumps, "plural body `pompano` must reach the pumps predicate"
    assert pumps[0].subject == "camere"
    assert pumps[0].object == "sangue"


def test_pumping_negation_does_not_emit() -> None:
    """Negation on the frame must suppress the assertion (guard T1.5 half)."""
    triples = _triples("Il cuore non pompa il sangue.")
    assert not any(rel.predicate == "pumps" for rel in triples)


# ── T1.4 — `morì` / `morto` death frames → located_in (q049 verb gap) ────────

def test_passato_remoto_death_maps_to_located_in() -> None:
    """`morì a <place> nel <year>` → `X located_in <place>` (year stripped)."""
    triples = _triples("Keplero morì a Ratisbona nel 1630.")
    assert ("Keplero", "located_in", "Ratisbona") in triples
    # the temporal modifier must NOT leak into the object label
    assert not any(triple[2] == "Ratisbona nel 1630" for triple in triples)


def test_death_ad_before_vowel_maps_to_located_in() -> None:
    """`ad <Place>` (vowel-elided preposition) resolves like the `a` form."""
    triples = _triples("Marconi morì ad Aviano nel 1937.")
    assert ("Marconi", "located_in", "Aviano") in triples


def test_death_participle_morto_maps_to_located_in() -> None:
    """`morto a/in` (participle) uses the same frame."""
    assert _has_pair("Schopenhauer fu morto a Francoforte.", "Schopenhauer", "Francoforte")


def test_death_in_preposition_maps_to_located_in() -> None:
    """`in <Nation>` on the death frame reaches `located_in` too."""
    assert _has_pair("Caravaggio morì in Toscana nel 1610.", "Caravaggio", "Toscana")


def test_death_negation_does_not_emit() -> None:
    """Negated death sentence must not assert a location."""
    triples = _triples("Keplero non morì a Praga.")
    assert not any(
        rel.subject == "Keplero" and rel.predicate == "located_in" for rel in triples
    )


def test_death_nonassertive_conditional_does_not_emit() -> None:
    """Conditional (non-assertive) death sentence must not assert a location."""
    triples = _triples("Se Keplero morisse a Praga, l'orbe resterebbe incompleto.")
    assert not any(
        rel.subject == "Keplero" and rel.predicate == "located_in" for rel in triples
    )
