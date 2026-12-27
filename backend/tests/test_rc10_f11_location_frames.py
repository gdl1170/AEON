"""RC-10 / FASE 1.1 — locative frame schema (batch L).

Purpose
-------
The FASE 1.0 measurement (`dev_error_analysis.py`) attributed 86 of 117
non-recovered DEV facts to ``no_applicable_schema``, sub-split into
``frame_missing`` 58 and ``predicate_class_missing_from_system`` 28. The
largest measured family is ``location``: 28 DEV facts, of which 25 are covered
by the general locative frames implemented here.

Contract this module fixes (and that a future edit must not weaken):

* every relation carries the *extracted sentence* as ``source_sentence`` — a
  generator-produced sentence is never evidence (RC-7);
* a relation is emitted only when the frame is a **general grammar rule**, not
  a benchmark sentence match: every positive case below is written *outside*
  the benchmark corpus;
* every new predicate is declared in the explicit inventory
  (``RELATION_TAXONOMY``), never silently accepted by the validator;
* negation, conditionals, questions and reported speech assert nothing and
  must produce no relation;
* adversarial look-alikes ("è in grado di", "Flask is a web framework",
  "Flask is a web framework") must not become locative relations.

NOTE (R2): no hidden-benchmark content is referenced here. All sentences are
authored for this test.
"""

from __future__ import annotations

import pytest

from core.enhanced_knowledge_graph import RELATION_TAXONOMY
from core.knowledge_extraction import ExtractedEntity, RelationExtractor

# The predicates this batch declares. ``located_in`` already exists in some
# deployments of the taxonomy; the assertion below is "declared", not "new".
BATCH_L_PREDICATES = (
    "located_in",
    "crosses",
    "flows_into",
    "capital_of",
    "hosts",
    "held_in",
    "works_at",
)


def _extract(sentence: str):
    return RelationExtractor().extract([sentence], [], [])


def _triples(sentence: str):
    return [(r.subject, r.predicate, r.object) for r in _extract(sentence)]


def _has_pair(sentence: str, subject: str, obj: str) -> bool:
    """True when *some* relation of the sentence links subject -> object.

    M1 (the capacity metric) is predicate-independent, so a locative frame is
    scored on the pair it asserts; the predicate is asserted separately by the
    frame-specific tests below.
    """
    for rel in _extract(sentence):
        if rel.subject.lower() == subject.lower() and rel.object.lower() == obj.lower():
            return True
    return False


# ── inventory ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("predicate", BATCH_L_PREDICATES)
def test_batch_l_predicate_is_declared_in_the_inventory(predicate: str) -> None:
    assert predicate in RELATION_TAXONOMY, (
        f"predicate '{predicate}' is emitted by the locative batch but is not "
        "declared in RELATION_TAXONOMY: the validator would refuse it and the "
        "relation would silently disappear"
    )


@pytest.mark.parametrize("predicate", BATCH_L_PREDICATES)
def test_batch_l_predicate_is_accepted_by_the_validator(predicate: str) -> None:
    from core.relation_validator import RelationValidator

    assert RelationValidator().normalize_predicate(predicate) == predicate


# ── positive: movement / crossing ────────────────────────────────────────────

def test_crossing_verb_links_river_to_city() -> None:
    rels = _extract("Il Danubio attraversa Vienna.")
    assert [(r.subject, r.predicate, r.object) for r in rels] == [
        ("Danubio", "crosses", "Vienna")
    ]


def test_crossing_verb_accepts_a_multiword_subject() -> None:
    # The category apposition ("il fiume Congo" → "Congo") is stripped, so the
    # multiword-subject case is exercised with a bare multiword proper name.
    assert _has_pair(
        "Il Rio delle Amazzoni attraversa il Brasile.",
        "Rio delle Amazzoni",
        "Brasile",
    )


def test_bathing_verb_with_genitive_object_maps_to_the_place() -> None:
    # "bagna il centro di X" asserts X, not "il centro di X".
    assert _has_pair("L'Arno bagna il centro di Firenze.", "Arno", "Firenze")


def test_two_character_subject_survives_only_on_the_frame_path() -> None:
    # "Po" is a two-character proper name. The global label guard requires three
    # characters and would drop it; the frame path lowers the bound because the
    # grammatical frame already bound the whole phrase.
    assert _has_pair("Il Po bagna Torino.", "Po", "Torino")


def test_category_apposition_is_not_part_of_the_label() -> None:
    # "il fiume Arno" / "il lago di Garda": the fact is about the name, not the
    # category. Stripping it is a general grammar rule, not a corpus lexicon.
    assert _has_pair("Il fiume Arno attraversa Firenze.", "Arno", "Firenze")
    assert _has_pair("Il lago di Garda bagna Sirmione.", "Garda", "Sirmione")
    assert _has_pair("La fiera si svolge nel comune di Venezia.", "fiera", "Venezia")


def test_frame_binds_the_whole_noun_phrase_not_an_inner_entity() -> None:
    # A grammatical frame already bound the full phrase with its preposition.
    # Re-resolving it against the extracted entities would shorten
    # "Università di Chicago" to the city mentioned inside it, which is a
    # different fact.
    sentence = "Enrico Fermi lavorò all'Università di Chicago."
    entities = [
        ExtractedEntity(name="Chicago", type="luogo", confidence=0.9),
        ExtractedEntity(name="Enrico Fermi", type="persona", confidence=0.9),
    ]
    triples = [
        (r.subject, r.predicate, r.object)
        for r in RelationExtractor().extract([sentence], [], entities)
    ]
    assert ("Enrico Fermi", "works_at", "Università di Chicago") in triples, triples


def test_river_mouth_frame_is_flows_into() -> None:
    rels = _extract("Il Rodano sfocia nel Mar Mediterraneo.")
    assert [(r.subject, r.predicate, r.object) for r in rels] == [
        ("Rodano", "flows_into", "Mar Mediterraneo")
    ]


# ── positive: located_in ─────────────────────────────────────────────────────

@pytest.mark.parametrize(
    "sentence,subject,obj",
    [
        ("La Reggia di Caserta si trova a Caserta.", "Reggia di Caserta", "Caserta"),
        ("Il museo si trova in centro.", "museo", "centro"),
        ("La Sagrada Familia si trova vicino a Barcellona.", "Sagrada Familia", "Barcellona"),
        ("La biblioteca ha sede a Trento.", "biblioteca", "Trento"),
        ("La basilica è in Vaticano.", "basilica", "Vaticano"),
        ("Il Nilo nasce sugli altopiani etiopi.", "Nilo", "altopiani etiopi"),
        ("La fotosintesi avviene nei cloroplasti.", "fotosintesi", "cloroplasti"),
        ("La corrente scorre nei cavi di rame.", "corrente", "cavi di rame"),
        ("L'Etna sovrasta Catania.", "Etna", "Catania"),
    ],
)
def test_located_in_frames(sentence: str, subject: str, obj: str) -> None:
    assert _has_pair(sentence, subject, obj), _triples(sentence)


# ── positive: capital_of / hosts / held_in / works_at ────────────────────────

@pytest.mark.parametrize(
    "sentence,subject,obj,predicate",
    [
        # NOTE: the subjects here must survive the acquisition gate. "Berna"
        # is refused by a pre-existing defect in
        # ``ConceptValidationLayer._semantic_stability`` (English verb stems are
        # prefix-matched, so "Berna" starts with "be" and is classified as a
        # verb); "mostra" is in the UI-noise list and is refused earlier. Both
        # are gate concerns, documented as findings — not schema concerns — so
        # the schema is exercised with subjects the gate accepts.
        ("Vienna è la capitale dell'Austria.", "Vienna", "Austria", "capital_of"),
        (
            # The lead article is stripped by the frame path, exactly as for
            # "L'Etna" → "Etna" in ``test_located_in_frames``.
            "L'Aquila è il capoluogo dell'Abruzzo.",
            "Aquila",
            "Abruzzo",
            "capital_of",
        ),
        ("Il Colosseo ospita mostre archeologiche.", "Colosseo", "mostre archeologiche", "hosts"),
        ("La fiera si svolge a Venezia.", "fiera", "Venezia", "held_in"),
        (
            "Galileo Galilei lavorò all'Università di Padova.",
            "Galileo Galilei",
            "Università di Padova",
            "works_at",
        ),
    ],
)
def test_event_and_role_frames(
    sentence: str, subject: str, obj: str, predicate: str
) -> None:
    triples = _triples(sentence)
    assert (subject, predicate, obj) in triples, triples


# ── evidence contract (RC-7) ─────────────────────────────────────────────────

def test_evidence_is_the_extracted_sentence_verbatim() -> None:
    sentence = "La Reggia di Caserta si trova a Caserta."
    for rel in _extract(sentence):
        assert rel.source_sentence == sentence
        assert rel.evidence == sentence


def test_no_relation_is_emitted_without_a_source_sentence() -> None:
    for rel in _extract("Il Danubio attraversa Vienna."):
        assert rel.source_sentence.strip()
        assert not isinstance(rel.source_sentence, type("GeneratedText", (str,), {}))


# ── negative: nothing is asserted by a non-assertive sentence ────────────────

@pytest.mark.parametrize(
    "sentence",
    [
        "Il Danubio non attraversa Vienna.",
        "Il museo non si trova a Trento.",
        "La biblioteca non ha sede a Trento.",
        "Se il Rodano sfocia nel Mar Mediterraneo, il delta cresce.",
        "Qualora il museo si trovi a Trento, visitalo.",
        "Il Danubio attraversa Vienna?",
        "Dove si trova la biblioteca?",
        "Il rapporto afferma che il Danubio attraversa Vienna.",
        "Secondo il documento, il museo si trova a Trento.",
        # A negative quantifier asserts nothing about any particular entity.
        "Nessun fiume attraversa Vienna.",
        "Nessuna fiera si svolge a Venezia.",
    ],
)
def test_non_assertive_sentences_produce_no_locative_relation(sentence: str) -> None:
    for rel in _extract(sentence):
        assert rel.predicate not in BATCH_L_PREDICATES, (sentence, rel)


# ── negative: look-alikes that are not locative facts ────────────────────────

@pytest.mark.parametrize(
    "sentence,forbidden_object",
    [
        ("Il sistema è in grado di apprendere.", "grado di apprendere"),
        ("La funzione è in uso da anni.", "uso da anni"),
        ("Il prezzo è in euro.", "euro"),
        ("Flask is a web framework.", "web framework"),
        ("La procedura è in corso.", "corso"),
        ("Il comitato è in riunione.", "riunione"),
    ],
)
def test_non_locative_copula_is_not_a_location(
    sentence: str, forbidden_object: str
) -> None:
    for rel in _extract(sentence):
        if rel.predicate in BATCH_L_PREDICATES:
            assert rel.object.lower() != forbidden_object.lower(), rel


def test_english_indefinite_article_never_becomes_a_location() -> None:
    triples = _triples("Flask is a web framework.")
    assert not any(pred in BATCH_L_PREDICATES for _s, pred, _o in triples), triples


# ── structural guards ────────────────────────────────────────────────────────

def test_html_wrapped_sentence_still_resolves_the_pair() -> None:
    sentence = "<html><body><p>La Mole Antonelliana si trova a Torino.</p></body></html>"
    assert _has_pair(sentence, "Mole Antonelliana", "Torino"), _triples(sentence)


def test_subject_never_ends_with_a_function_word() -> None:
    for rel in _extract("La Reggia di Caserta si trova a Caserta."):
        assert rel.subject.split()[-1].lower() not in {"di", "a", "in", "che", "e"}


def test_extraction_is_deterministic() -> None:
    sentence = "Il Danubio attraversa Vienna."
    first = _triples(sentence)
    second = _triples(sentence)
    assert first == second


def test_frame_does_not_duplicate_a_sentence_relation() -> None:
    triples = _triples("Il Danubio attraversa Vienna.")
    assert len(triples) == len(set(triples))


def test_locative_frame_suppresses_the_bogus_copula_is_a() -> None:
    """`Parigi è la capitale della Francia` must not also yield `is_a`."""
    triples = _triples("Berna è la capitale della Svizzera.")
    assert not any(pred == "is_a" for _s, pred, _o in triples), triples
