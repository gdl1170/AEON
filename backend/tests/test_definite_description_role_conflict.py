"""Definite descriptions name ONE holder of a role.

"La capitale della Spagna è Madrid" asserts that the (single) capital of
Spain is Madrid. It used to be extracted as ``Spagna has Madrid``: ``has`` is
multi-valued, so a second source stating "La capitale della Spagna è
Barcellona" was accepted as compatible and both cities were consolidated as
the capital. Four registered nodes (src_7, lkr, lsl, web_source_cycle) failed
for this reason (cluster ``definite-description-contradiction``).

The fix has three parts, each tested here:

* extraction: the definite description emits the canonical ``capital_of``
  (city -> country), the same predicate as "Madrid è la capitale della
  Spagna", so one fact has one representation in the graph;
* semantics: ``capital_of`` is a unique-holder role — for one object, at most
  one subject at a time. Two distinct named holders over overlapping time are
  a demonstrated contradiction; the same holder, or a valid succession in
  time, is not;
* KAE: the consistency check also compares a candidate with the consolidated
  holders of the same role (edges keyed by the object), not only with edges
  keyed by its own subject.
"""
import pytest

from core.conflict_semantics import (
    ConflictVerdict,
    Proposition,
    assess_role_pair,
    is_unique_holder_predicate,
)
from core.knowledge_extraction import extract_knowledge


def _triples(text):
    return [(r.subject, r.predicate, r.object)
            for r in extract_knowledge(text).relations]


# ── extraction ───────────────────────────────────────────────────────────
def test_definite_description_extracts_capital_of_city_to_country():
    assert _triples("La capitale della Spagna è Madrid.") == [
        ("Madrid", "capital_of", "Spagna")]


def test_definite_description_multi_word_names():
    assert _triples("La capitale del Regno Unito è Londra.") == [
        ("Londra", "capital_of", "Regno Unito")]
    assert _triples("La capitale dell'Argentina è Buenos Aires.") == [
        ("Buenos Aires", "capital_of", "Argentina")]


def test_definite_description_without_apostrophe():
    # ASCII-normalised text loses the apostrophe: "dell India".
    assert _triples("La capitale dell Argentina è Buenos Aires.") == [
        ("Buenos Aires", "capital_of", "Argentina")]
    assert _triples("Roma è la capitale dell Italia.") == [
        ("Roma", "capital_of", "Italia")]


@pytest.mark.xfail(strict=True, reason=(
    "ConceptValidationLayer lists 'nuova'/'nuovo' in _NOISE_TOKENS, so a "
    "proper name opening with them ('Nuova Delhi', 'Nuova Zelanda') fails "
    "semantic stability and RelationValidator drops the triple. Separate "
    "defect, registered OPEN; this test flips when it is fixed."))
def test_names_opening_with_nuova_are_kept():
    assert _triples("La capitale dell'India è Nuova Delhi.") == [
        ("Nuova Delhi", "capital_of", "India")]


def test_both_word_orders_give_the_same_fact():
    assert _triples("Madrid è la capitale della Spagna.") == \
        _triples("La capitale della Spagna è Madrid.")


def test_negated_definite_description_asserts_nothing():
    assert all(p != "capital_of"
               for _, p, _ in _triples("La capitale della Spagna non è Barcellona."))


def test_definite_description_never_emits_has():
    assert all(p != "has"
               for _, p, _ in _triples("La capitale della Cina è Pechino."))


# ── semantics ────────────────────────────────────────────────────────────
def _holder(name, obj="Spagna", t=None):
    return Proposition(subject=name, predicate="capital_of", object=obj,
                       label=name, valid_from=t)


def test_capital_of_is_a_unique_holder_role():
    assert is_unique_holder_predicate("capital_of")
    assert not is_unique_holder_predicate("has")
    assert not is_unique_holder_predicate("is_a")
    assert not is_unique_holder_predicate("located_in")


def test_two_distinct_holders_conflict():
    a = assess_role_pair("Spagna", "capital_of", _holder("Madrid", t=1.0),
                         _holder("Barcellona", t=2.0))
    assert a.verdict is ConflictVerdict.CONFLICTING
    assert a.blocks_consolidation
    assert a.claim_a.label == "Madrid" and a.claim_b.label == "Barcellona"
    assert "Spagna" in a.reason


def test_same_holder_does_not_conflict():
    a = assess_role_pair("Spagna", "capital_of", _holder("Madrid", t=1.0),
                         _holder("madrid", t=2.0))
    assert a.verdict is ConflictVerdict.NO_CONFLICT


def test_valid_succession_does_not_conflict():
    old = Proposition(subject="Bonn", predicate="capital_of",
                      object="Germania", label="Bonn",
                      valid_from=1.0, valid_to=2.0)
    new = Proposition(subject="Berlino", predicate="capital_of",
                      object="Germania", label="Berlino", valid_from=3.0)
    a = assess_role_pair("Germania", "capital_of", old, new)
    assert a.verdict is ConflictVerdict.NO_CONFLICT


def test_role_pair_rejects_a_non_role_predicate():
    a = assess_role_pair("Spagna", "has", _holder("Madrid"), _holder("Bilbao"))
    assert a.verdict is ConflictVerdict.UNKNOWN
    assert not a.blocks_consolidation


# ── KAE end to end ───────────────────────────────────────────────────────
def _kae():
    from tests.test_source_continuum import _make_kae
    return _make_kae()


def _acquire(kae, sentence, origin):
    from core.knowledge_extraction import submit_extracted_knowledge
    res = extract_knowledge(sentence)
    # confidence_bonus=0.2 is the canonical file-pipeline value, the one
    # SourceContinuum and file_knowledge_pipeline submit with.
    summary = submit_extracted_knowledge(kae, res, source=origin,
                                         confidence_bonus=0.2)
    return [kae.validate_candidate(i) for i in summary["candidate_ids"]]


def test_kae_flags_a_second_capital_as_conflicting():
    kae = _kae()
    first = _acquire(kae, "La capitale della Spagna è Madrid.", "file:a.pdf")
    assert first == ["validated"]
    second = _acquire(kae, "La capitale della Spagna è Barcellona.", "file:b.pdf")
    assert second == ["conflicting"]
    edges = [e for e in kae._kg.edges if e.relation_type == "capital_of"]
    assert len(edges) == 1, "the consolidated capital must survive"


def test_both_word_orders_are_one_candidate_in_the_kae():
    from core.knowledge_extraction import submit_extracted_knowledge
    kae = _kae()
    first = submit_extracted_knowledge(
        kae, extract_knowledge("La capitale della Spagna è Madrid."),
        source="file:a.pdf", confidence_bonus=0.2)
    again = submit_extracted_knowledge(
        kae, extract_knowledge("Madrid è la capitale della Spagna."),
        source="file:c.pdf", confidence_bonus=0.2)
    assert again["candidates_submitted"] == 0
    assert again["duplicate_ids"] == first["candidate_ids"]


def test_kae_keeps_capitals_of_different_countries_apart():
    kae = _kae()
    _acquire(kae, "La capitale della Spagna è Madrid.", "file:a.pdf")
    other = _acquire(kae, "La capitale della Francia è Parigi.", "file:d.pdf")
    assert other == ["validated"]
