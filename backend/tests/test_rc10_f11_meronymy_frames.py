"""RC-10 / FASE 1.1 — meronymy frames (batch 3a).

Purpose
-------
FASE 1.0 measured, on the DEV unit axis, 89 missing facts; after batch L
(locative) and batch 2 (creation) the largest *reachable* families left are
``meronymy`` and ``composition``.  The extractor had no rule for the Italian
partitive constructions that carry them:

* superlative + genitive — "Il Monte Bianco è la vetta più alta delle Alpi":
  the whole is the genitive head, the subject is the part;
* geographic genitive — "Il Giappone è un arcipelago dell'Asia orientale":
  a place classified by a geographic head noun belongs to the genitive whole;
* membership — "I polmoni fanno parte dell'apparato respiratorio";
* composition — "L'acqua è composta da idrogeno e ossigeno" (two parts).

Contract this module fixes (a future edit must not weaken it)

* every relation carries the *extracted sentence* as ``source_sentence`` — a
  generator-produced sentence is never evidence (RC-7);
* every frame is a **general grammar rule**, not a benchmark sentence match:
  every positive case below is authored for this test, outside the corpus;
* the predicate is declared in the explicit inventory (``RELATION_TAXONOMY``),
  never silently accepted by the validator;
* the **direction** is whole/part correctly: the genitive head is the whole,
  the subject is the part ("Monte Bianco part_of Alpi", never the reverse);
* a **lowercase** genitive head is *not* a partitive whole.  "Giove è il
  pianeta più grande del sistema solare" asserts a superlative property
  (``has_property``), not membership: emitting ``part_of sistema solare`` would
  fabricate a meronymy fact out of an intensity comparison;
* a genitive after a **non-geographic** head noun is not a partitive either:
  "La Gioconda è un dipinto di Leonardo" is a creation fact, not
  ``part_of Leonardo``.  The geographic head-noun lexicon is a *class*
  lexicon (general geography), never a list of corpus entities;
* the frames are **specific**: a sentence consumed by a frame can never be
  re-read by the copula branch as ``is_a`` on the whole predicate phrase
  ("è la vetta più alta delle Alpi" must not become a class name).
"""

from __future__ import annotations

import pytest

from core.enhanced_knowledge_graph import RELATION_TAXONOMY
from core.knowledge_extraction import RelationExtractor, _match_meronymy_frames


def _rels(sentence: str):
    """KG-admissible ``(subject, predicate, object)`` triples for one sentence.

    This is the full extractor, so it includes the canonical relation/concept
    gate: a pair the gate refuses never appears here.
    """
    return [
        (r.subject, r.predicate, r.object)
        for r in RelationExtractor().extract([sentence], [], [])
    ]


def _frames(sentence: str):
    """Frame-level triples, *before* the relation/concept gate.

    The two layers are asserted separately on purpose: a frame that emits the
    correct pair is schema evidence, while a pair that never reaches the KG is
    a gate question that must be declared, never counted as a capability gain.
    """
    return list(_match_meronymy_frames(sentence))


def _has(rels, subject: str, predicate: str, obj: str) -> bool:
    want = (subject.casefold(), predicate, obj.casefold())
    return any(
        (s.casefold(), p, o.casefold()) == want for s, p, o in rels
    )


# ---------------------------------------------------------------------------
# 1. Superlative + genitive → part_of (the genitive head is the whole)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "sentence, subject, whole",
    [
        ("Il Cervino è la vetta più alta delle Alpi.", "Cervino", "Alpi"),
        ("Il Kilimangiaro è la montagna più alta dell'Africa.",
         "Kilimangiaro", "Africa"),
        ("Il Po è il fiume più lungo d'Italia.", "Po", "Italia"),
        ("Roma è la città più grande d'Italia.", "Roma", "Italia"),
        ("La Groenlandia è l'isola più estesa dell'Atlantico.",
         "Groenlandia", "Atlantico"),
        ("Il Nilo è il fiume più lungo dell'Africa.", "Nilo", "Africa"),
        ("Il Vesuvio è il vulcano più famoso d'Europa.", "Vesuvio", "Europa"),
    ],
)
def test_superlative_genitive_yields_part_of(sentence, subject, whole):
    rels = _rels(sentence)
    assert _has(rels, subject, "part_of", whole), rels


def test_superlative_consumes_the_sentence_so_the_copula_cannot_re_read_it():
    """The classic failure: ``Monte Bianco is_a "vetta più alta delle Alpi"``."""
    rels = _rels("Il Monte Bianco è la vetta più alta delle Alpi.")
    assert _has(rels, "Monte Bianco", "part_of", "Alpi"), rels
    assert not any(p == "is_a" for _, p, _ in rels), rels


def test_superlative_direction_is_part_to_whole_never_inverted():
    rels = _rels("Il Gran Sasso è la vetta più alta degli Appennini.")
    assert _has(rels, "Gran Sasso", "part_of", "Appennini"), rels
    assert not _has(rels, "Appennini", "part_of", "Gran Sasso"), rels


# ---------------------------------------------------------------------------
# 2. A lowercase genitive head is NOT a partitive whole
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "sentence",
    [
        "Giove è il pianeta più grande del sistema solare.",
        "Il diamante è il minerale più duro del mondo minerale.",
        "Il Rinascimento è il periodo più fecondo della storia moderna.",
    ],
)
def test_lowercase_genitive_head_never_becomes_part_of(sentence):
    rels = _rels(sentence)
    assert not any(p == "part_of" for _, p, _ in rels), rels


def test_superlative_property_is_not_converted_into_meronymy():
    """``Giove`` has no meronymy fact; the fact is an intensity property."""
    rels = _rels("Giove è il pianeta più grande del sistema solare.")
    assert not _has(rels, "Giove", "part_of", "sistema solare"), rels
    assert not _has(rels, "Giove", "part_of", "sistema"), rels


# ---------------------------------------------------------------------------
# 3. Geographic genitive — the head noun must name a geographic class
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "sentence, subject, whole",
    [
        ("La Sicilia è una regione dell'Italia meridionale.", "Sicilia", "Italia"),
        ("Il Giappone è un arcipelago dell'Asia orientale.", "Giappone", "Asia"),
        ("Le Maldive sono un arcipelago dell'Oceano Indiano.",
         "Maldive", "Oceano Indiano"),
        ("La Provenza è una regione della Francia sud-orientale.",
         "Provenza", "Francia"),
        ("Il Peloponneso è una penisola della Grecia.", "Peloponneso", "Grecia"),
        ("Le Azzorre sono un arcipelago del Portogallo.", "Azzorre", "Portogallo"),
    ],
)
def test_geographic_genitive_yields_part_of(sentence, subject, whole):
    rels = _rels(sentence)
    assert _has(rels, subject, "part_of", whole), rels


def test_geographic_genitive_takes_the_leading_capitalised_run():
    rels = _rels("Il Giappone è un arcipelago dell'Asia orientale.")
    assert _has(rels, "Giappone", "part_of", "Asia"), rels
    assert not _has(rels, "Giappone", "part_of", "Asia orientale"), rels


@pytest.mark.parametrize(
    "sentence",
    [
        # A creator genitive is a creation fact, never a meronymy one.
        "La Gioconda è un dipinto di Leonardo.",
        "Il David è una scultura di Michelangelo.",
        "La Divina Commedia è un poema di Dante.",
        # A non-geographic class noun: an ordinary classification.
        "Il violino è uno strumento di legno.",
        "Il computer è una macchina di calcolo.",
    ],
)
def test_non_geographic_head_noun_never_becomes_part_of(sentence):
    rels = _rels(sentence)
    assert not any(p == "part_of" for _, p, _ in rels), rels


# ---------------------------------------------------------------------------
# 4. Membership: "fanno parte di"
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "sentence, subject, whole",
    [
        ("I polmoni fanno parte dell'apparato respiratorio.",
         "polmoni", "apparato respiratorio"),
        ("Il fegato fa parte dell'apparato digerente.",
         "fegato", "apparato digerente"),
        ("Le Alpi fanno parte della catena alpina.",
         "Alpi", "catena alpina"),
    ],
)
def test_membership_frame_yields_part_of(sentence, subject, whole):
    rels = _rels(sentence)
    assert _has(rels, subject, "part_of", whole), rels


def test_membership_keeps_the_whole_phrase_not_only_the_last_token():
    rels = _rels("I polmoni fanno parte dell'apparato respiratorio.")
    assert _has(rels, "polmoni", "part_of", "apparato respiratorio"), rels
    assert not _has(rels, "polmoni", "part_of", "respiratorio"), rels


# ---------------------------------------------------------------------------
# 5. Composition: "è composta da X e Y"
#
# Asserts the FRAME level for ``acqua``: the canonical gate refuses lowercase
# single-mention nouns (``acqua`` 0.53, ``rame`` < 0.55 — a measured class (ii)
# defect that needs its own GO). The KG-level consequence is declared by its
# own tripwire below instead of being silently skipped.
# ---------------------------------------------------------------------------


def test_composition_frame_emits_one_part_per_coordinated_item():
    frames = _frames("L'acqua è composta da idrogeno e ossigeno.")
    assert ("acqua", "composed_of", "idrogeno") in frames, frames
    assert ("acqua", "composed_of", "ossigeno") in frames, frames


def test_composition_normalises_the_elided_article_on_the_subject():
    frames = _frames("L'acqua è composta da idrogeno e ossigeno.")
    subjects = {s.casefold() for s, p, _ in frames if p == "composed_of"}
    assert subjects == {"acqua"}, frames


def test_composition_frame_handles_a_comma_list():
    frames = _frames("Il bronzo è composto da rame, stagno e zinco.")
    for part in ("rame", "stagno", "zinco"):
        assert ("bronzo", "composed_of", part) in frames, frames


def test_composition_reaches_the_kg_when_both_endpoints_pass_the_gate():
    """``bronzo``/``stagno`` are admitted, so the pair is a real KG fact."""
    rels = _rels("Il bronzo è composto da rame, stagno e zinco.")
    assert _has(rels, "bronzo", "composed_of", "stagno"), rels
    assert _has(rels, "bronzo", "composed_of", "zinco"), rels


def test_composition_endpoints_refused_by_the_gate_are_declared_not_silent():
    """STRICT TRIPWIRE on gate defect class (ii).

    Batch-4 taught the gate that ``L'acqua`` is an occurrence of ``acqua``, so
    that composed pair now reaches the KG (reviewed 2026-10-31: M1 and P both
    rose). ``rame`` is still a lowercase single-mention noun below the 0.55
    concept threshold: its pair is emitted by the frame but never reaches the
    KG. When the gate changes again this test MUST fail, forcing a review.

    Reviewed 2026-12-04: a short noun ending in a vowel is now a word
    (tests/test_short_noun_stability.py), so ``rame`` reaches the KG. A
    generic noun ("sistema") is still refused: that is the tripwire now.
    """
    validator = RelationExtractor()._rv()
    sentence = "L'acqua è composta da idrogeno e ossigeno."
    assert validator.validate_triple("acqua", "composed_of", "idrogeno", sentence)[:2] == (True, "ok")
    sentence = "Il bronzo è composto da rame, stagno e zinco."
    assert validator.validate_triple("bronzo", "composed_of", "rame", sentence)[:2] == (True, "ok")
    assert ("bronzo", "composed_of", "rame") in _frames(sentence)
    sentence = "Il bronzo è composto da sistema e stagno."
    admitted, reason, _ = validator.validate_triple("bronzo", "composed_of", "sistema", sentence)
    assert not admitted
    assert "non valido" in reason


def test_composition_consumes_the_sentence_so_the_copula_cannot_re_read_it():
    frames = _frames("L'acqua è composta da idrogeno e ossigeno.")
    assert frames, frames
    assert not any(p == "is_a" for _, p, _ in frames), frames


def test_composition_is_not_read_as_creation():
    """``compost-`` names parts, never a maker (batch 2 already excludes it)."""
    frames = _frames("L'acqua è composta da idrogeno e ossigeno.")
    assert frames, frames
    assert not any(p == "created" for _, p, _ in frames), frames


# ---------------------------------------------------------------------------
# 6. Spatial container extension: genitive container heads
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "sentence, subject, whole",
    [
        ("L'Everest si trova nella catena dell'Himalaya.", "Everest", "Himalaya"),
        ("Il Monte Rosa si trova nel massiccio delle Alpi Pennine.",
         "Monte Rosa", "Alpi Pennine"),
        ("Il Cervino si trova nel gruppo delle Alpi Pennine.",
         "Cervino", "Alpi Pennine"),
    ],
)
def test_spatial_container_head_resolves_the_whole(sentence, subject, whole):
    rels = _rels(sentence)
    assert _has(rels, subject, "located_in", whole), rels


def test_spatial_container_does_not_over_resolve_an_ordinary_landmark():
    """``basilica`` is not a container head: the landmark keeps its name."""
    rels = _rels("La basilica di San Pietro si trova in Vaticano.")
    assert _has(rels, "basilica di San Pietro", "located_in", "Vaticano"), rels


# ---------------------------------------------------------------------------
# 7. Non-assertive sentences assert nothing (guards shared with batch L/2)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "sentence",
    [
        "Il Monte Bianco non è la vetta più alta delle Alpi.",
        "Il Monte Bianco è la vetta più alta delle Alpi?",
        "Se il Monte Bianco fosse la vetta più alta delle Alpi, sarebbe famoso.",
        "Secondo la guida, il Monte Bianco è la vetta più alta delle Alpi.",
        "I polmoni non fanno parte dell'apparato respiratorio.",
        "L'acqua è composta da idrogeno e ossigeno?",
        "Il Giappone è un arcipelago dell'Asia orientale?",
    ],
)
def test_non_assertive_sentence_asserts_no_meronymy(sentence):
    # Assert the guard *where the decision is made*. The full extractor can hide
    # a leaked frame behind the concept/relation gate, so an end-to-end-only
    # assertion would stay green with the negation guard disabled — measured:
    # removing the guard left this test green until the frame layer was
    # asserted (canary CA5).
    frames = _frames(sentence)
    assert not any(
        p in ("part_of", "composed_of") for _, p, _ in frames
    ), f"frame emitted on a non-assertive sentence: {frames}"

    rels = _rels(sentence)
    assert not any(
        p in ("part_of", "composed_of") for _, p, _ in rels
    ), rels


# ---------------------------------------------------------------------------
# 8. Declared inventory (never a silent predicate)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("predicate", ["part_of", "contains", "composed_of"])
def test_predicate_is_declared_in_the_explicit_inventory(predicate):
    assert predicate in RELATION_TAXONOMY


def test_no_frame_emits_an_undeclared_predicate():
    sentences = [
        "Il Cervino è la vetta più alta delle Alpi.",
        "La Sicilia è una regione dell'Italia meridionale.",
        "I polmoni fanno parte dell'apparato respiratorio.",
        "L'acqua è composta da idrogeno e ossigeno.",
        "Il DNA contiene le informazioni genetiche.",
        "L'Everest si trova nella catena dell'Himalaya.",
    ]
    emitted = set()
    for sentence in sentences:
        for _, predicate, _ in _rels(sentence):
            emitted.add(predicate)
    assert emitted, "the probe must exercise at least one predicate"
    assert emitted <= set(RELATION_TAXONOMY), emitted - set(RELATION_TAXONOMY)


# ---------------------------------------------------------------------------
# 9. Evidence contract (RC-7): the sentence itself is the evidence
# ---------------------------------------------------------------------------


def test_every_relation_carries_the_extracted_sentence_as_evidence():
    sentence = "Il Cervino è la vetta più alta delle Alpi."
    for relation in RelationExtractor().extract([sentence], [], []):
        assert relation.evidence == sentence
        assert relation.source_sentence == sentence


# ---------------------------------------------------------------------------
# 10. No regression on the schemas already kept
# ---------------------------------------------------------------------------


def test_locative_frames_still_fire():
    rels = _rels("Il Nilo attraversa l'Egitto.")
    assert _has(rels, "Nilo", "crosses", "Egitto"), rels


def test_capital_of_still_fires():
    rels = _rels("Parigi è la capitale della Francia.")
    assert _has(rels, "Parigi", "capital_of", "Francia"), rels


def test_creation_frames_still_fire():
    rels = _rels("La Gioconda fu dipinta da Leonardo.")
    assert _has(rels, "Leonardo", "created", "Gioconda"), rels


def test_containment_verb_still_fires():
    rels = _rels("Il DNA contiene le informazioni genetiche.")
    assert _has(rels, "DNA", "contains", "informazioni genetiche"), rels


# ---------------------------------------------------------------------------
# 11. Determinism at the published granularity
# ---------------------------------------------------------------------------


def test_extraction_is_repeatable_for_the_meronymy_frames():
    sentences = [
        "Il Cervino è la vetta più alta delle Alpi.",
        "La Sicilia è una regione dell'Italia meridionale.",
        "I polmoni fanno parte dell'apparato respiratorio.",
        "L'acqua è composta da idrogeno e ossigeno.",
    ]
    first = [tuple(_rels(s)) for s in sentences]
    second = [tuple(_rels(s)) for s in sentences]
    assert first == second
