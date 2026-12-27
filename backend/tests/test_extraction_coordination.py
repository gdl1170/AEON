"""Coordination, elided articles and trailing place phrases in the producer.

Measured on a fresh document (2026-12-04):
  "Il Po attraversa Torino e sfocia nel mare Adriatico." -> Po crosses "Torino e sfocia nel mare Adriatico"
  "Il Velmora nasce dai monti Kestrel e sfocia nel mare Ardico." -> nothing
  "La Francia produce vino e formaggio." -> one node "vino e formaggio"
  "Anna è un'insegnante." -> Anna is_a "un'insegnante"
  "Il ponte attraversa il fiume a Firenze." -> ponte crosses "fiume a Firenze"
Each conjunct is stated by the sentence, so each becomes its own relation,
and the evidence stays the sentence as written in the source.
"""
import pytest

from core.knowledge_extraction import extract_knowledge


def _rels(text):
    return [(r.subject, r.predicate, r.object, r.source_sentence)
            for r in extract_knowledge(text).relations]


def _pairs(text):
    return {(s, p, o) for s, p, o, _ in _rels(text)}


def test_coordinated_clauses_give_one_relation_each():
    s = "Il Po attraversa Torino e sfocia nel mare Adriatico."
    pairs = _pairs(s)
    assert ("Po", "crosses", "Torino") in pairs
    assert any(p == "flows_into" and "Adriatico" in o for _, p, o in pairs)
    assert not any("sfocia" in o for _, _, o in pairs)


def test_second_clause_is_read_even_when_the_first_has_no_frame():
    s = "Il Velmora nasce dai monti Kestrel e sfocia nel mare Ardico."
    rels = _rels(s)
    assert any(p == "flows_into" and subj == "Velmora" and "Ardico" in o
               for subj, p, o, _ in rels)


def test_evidence_is_the_sentence_as_written():
    s = "Il Po attraversa Torino e sfocia nel mare Adriatico."
    for _, _, _, ev in _rels(s):
        assert ev == s


def test_negated_first_clause_is_still_not_asserted():
    pairs = _pairs("Il Po non attraversa Roma e sfocia nel mare Adriatico.")
    assert not any(p == "crosses" for _, p, _ in pairs)


@pytest.mark.parametrize("sentence,subject,predicate,objects", [
    ("La Francia produce vino e formaggio.", "Francia", "produces", {"vino", "formaggio"}),
    ("Leonardo dipinse la Gioconda e l'Ultima Cena.", "Leonardo", "created",
     {"Gioconda", "Ultima Cena"}),
    ("La Norvalia produce grano, lana e orzo.", "Norvalia", "produces",
     {"grano", "lana", "orzo"}),
])
def test_coordinated_objects_become_separate_relations(sentence, subject, predicate, objects):
    got = {o for s, p, o in _pairs(sentence) if s == subject and p == predicate}
    assert got == objects


def test_a_title_with_e_is_one_object():
    got = {o for s, p, o in _pairs("Tolstoj scrisse Guerra e Pace.") if p == "created"}
    assert got == {"Guerra e Pace"}


@pytest.mark.parametrize("sentence,obj", [
    ("Anna è un'insegnante.", "insegnante"),
    ("Ilaria Montebruno è un'ingegnera.", "ingegnera"),
])
def test_elided_indefinite_article_is_not_part_of_the_label(sentence, obj):
    objs = {o for _, p, o in _pairs(sentence) if p == "is_a"}
    assert objs == {obj}


@pytest.mark.parametrize("sentence,obj", [
    ("Il ponte attraversa il fiume a Firenze.", "fiume"),
    ("Il ponte di Arven attraversa il Velmora a Tirsenna.", "Velmora"),
])
def test_trailing_place_is_not_part_of_the_crossed_object(sentence, obj):
    objs = {o for _, p, o in _pairs(sentence) if p == "crosses"}
    assert objs == {obj}


@pytest.mark.parametrize("sentence,subject,obj", [
    ("Il Velmora è utilizzato per l'irrigazione dei campi.", "Velmora", "irrigazione dei campi"),
    ("Il martello serve a piantare chiodi.", "martello", "piantare chiodi"),
])
def test_purpose_of_use_is_extracted(sentence, subject, obj):
    assert (subject, "used_for", obj) in _pairs(sentence)


def test_negated_purpose_is_not_extracted():
    assert not any(p == "used_for" for _, p, _ in
                   _pairs("Il Velmora non è utilizzato per l'irrigazione dei campi."))
