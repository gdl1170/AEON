"""RC-10 / FASE 1.1 — creation frame schema (batch 2).

Purpose
-------
The FASE 1.0 measurement attributed 86 of 117 non-recovered DEV facts to
``no_applicable_schema``. After batch L (locative) the next largest measured
family of *reachable* facts with no frame at all is ``creation``: 11 DEV facts,
of which 9 are not recovered by any schema. The extractor had no rule for the
Italian verbs of making (``dipinse``, ``scrisse``, ``scolpì``, ``compose``,
``inventò``, ``costruì``, ``fondò``, ``creò``, ``progettò``, ``realizzò``,
``disegnò``, ``firmò``) nor for the passive construction
(``fu dipinta da X``) that inverts the arguments.

Contract this module fixes (and that a future edit must not weaken):

* every relation carries the *extracted sentence* as ``source_sentence`` — a
  generator-produced sentence is never evidence (RC-7);
* every frame is a **general grammar rule**, not a benchmark sentence match:
  every positive case below is authored for this test, outside the corpus;
* the predicate is declared in the explicit inventory (``RELATION_TAXONOMY``),
  never silently accepted by the validator;
* the passive construction inverts the arguments: the agent is the creator, the
  work is the created thing. Getting the direction wrong is a false fact even
  when both labels are right;
* negation, conditionals, questions and reported speech assert nothing;
* adversarial look-alikes must not become creation relations — above all
  ``è composto da`` / ``è composta da``, which is **composition**, not creation,
  and ``da`` phrases that are temporal or instrumental rather than agentive.

NOTE (R2): no hidden-benchmark content is referenced here. All sentences are
authored for this test.
"""

from __future__ import annotations

import pytest

from core.enhanced_knowledge_graph import RELATION_TAXONOMY
from core.knowledge_extraction import RelationExtractor

# The predicate this batch declares. It is a single predicate on purpose: M1
# (the capacity metric) is predicate-independent, and one predicate keeps the
# inventory small and the dominant-predicate share bounded.
BATCH_2_PREDICATES = ("created",)


def _extract(sentence: str):
    return RelationExtractor().extract([sentence], [], [])


def _triples(sentence: str):
    return [(r.subject, r.predicate, r.object) for r in _extract(sentence)]


def _created(sentence: str):
    return [(r.subject, r.object) for r in _extract(sentence)
            if r.predicate == "created"]


def _has_created(sentence: str, subject: str, obj: str) -> bool:
    """True when a ``created`` relation links subject -> object."""
    for s, o in _created(sentence):
        if s.lower() == subject.lower() and o.lower() == obj.lower():
            return True
    return False


# ── inventory ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("predicate", BATCH_2_PREDICATES)
def test_batch_2_predicate_is_declared_in_the_inventory(predicate: str) -> None:
    assert predicate in RELATION_TAXONOMY, (
        f"predicate '{predicate}' is emitted by the creation batch but is not "
        "declared in RELATION_TAXONOMY: the validator would refuse it and the "
        "relation would silently disappear"
    )


@pytest.mark.parametrize("predicate", BATCH_2_PREDICATES)
def test_batch_2_predicate_is_accepted_by_the_validator(predicate: str) -> None:
    from core.relation_validator import RelationValidator

    assert RelationValidator().is_valid_predicate(predicate)


# ── positive: active voice, subject = creator ─────────────────────────────────

@pytest.mark.parametrize("sentence,subject,obj", [
    ("Giotto dipinse la Cappella degli Scrovegni.",
     "Giotto", "Cappella degli Scrovegni"),
    ("Dante Alighieri scrisse la Divina Commedia.",
     "Dante Alighieri", "Divina Commedia"),
    # NOTE: ``Donatello scolpì il San Giorgio.`` is covered separately, at
    # frame level (``test_frame_emits_even_when_the_gate_refuses_the_label``):
    # the concept gate refuses the label ``Donatello`` for a *pre-existing*
    # defect unrelated to this batch (``_VERB_PATTERNS`` matches the English
    # stem ``do`` + ``\w*``), so going through ``extract()`` here would test
    # the gate, not the frame. The datum is kept, not hidden.
    ("Andrea del Verrocchio scolpì il David.",
     "Andrea del Verrocchio", "David"),
    ("Giuseppe Verdi compose il Rigoletto.",
     "Giuseppe Verdi", "Rigoletto"),
    ("Guglielmo Marconi inventò il telegrafo senza fili.",
     "Guglielmo Marconi", "telegrafo senza fili"),
    ("Filippo Brunelleschi costruì la cupola di Santa Maria del Fiore.",
     "Filippo Brunelleschi", "cupola di Santa Maria del Fiore"),
    ("Cosimo de' Medici fondò l'Accademia Platonica.",
     "Cosimo de' Medici", "Accademia Platonica"),
    ("Pablo Picasso creò il Guernica.",
     "Pablo Picasso", "Guernica"),
    ("Antonio da Sangallo progettò Palazzo Farnese.",
     "Antonio da Sangallo", "Palazzo Farnese"),
    ("Giorgio Vasari realizzò gli affreschi del Duomo.",
     "Giorgio Vasari", "affreschi del Duomo"),
    ("Sandro Botticelli disegnò la mappa dell'Inferno.",
     "Sandro Botticelli", "mappa dell'Inferno"),
    ("Federico II firmò la Costituzione di Melfi.",
     "Federico II", "Costituzione di Melfi"),
])
def test_active_creation_frame(sentence: str, subject: str, obj: str) -> None:
    assert _has_created(sentence, subject, obj), _triples(sentence)


@pytest.mark.parametrize("sentence,subject,obj", [
    ("Giotto ha dipinto la Crocifissione di Rimini.",
     "Giotto", "Crocifissione di Rimini"),
    ("Lorenzo Ghiberti ha realizzato la Porta del Paradiso.",
     "Lorenzo Ghiberti", "Porta del Paradiso"),
    ("I fratelli Wright hanno costruito il Flyer.",
     "fratelli Wright", "Flyer"),
])
def test_active_creation_frame_accepts_the_compound_past(
        sentence: str, subject: str, obj: str) -> None:
    assert _has_created(sentence, subject, obj), _triples(sentence)


def test_creation_predicate_is_the_declared_one() -> None:
    rels = _extract("Giotto dipinse la Cappella degli Scrovegni.")
    assert rels, "the frame emitted nothing"
    assert any(r.predicate == "created" for r in rels), _triples(
        "Giotto dipinse la Cappella degli Scrovegni.")


def test_frame_emits_even_when_the_concept_gate_refuses_the_label() -> None:
    """Measured pre-existing gate defect, kept visible instead of hidden.

    ``Donatello`` is a perfectly good Italian proper noun, but
    ``ConceptValidationLayer._VERB_PATTERNS`` ends with English stems guarded by
    ``\\w*$`` (``do``, ``be``, ``go``...), so ``donatello`` matches ``^do\\w*$``
    and scores as a verb: the concept gate refuses the subject and the fact is
    dropped *downstream* of the frame.

    This test asserts the *frame* level truth (the pair is extracted correctly)
    so the schema is not blamed for a gate defect that predates it, and so the
    day the gate is fixed this test keeps passing while the end-to-end
    extraction starts to deliver the fact.
    """
    from core.concept_validation_layer import ConceptValidationLayer
    from core.knowledge_extraction import _match_creation_frames

    sentence = "Donatello scolpì il San Giorgio."
    assert _match_creation_frames(sentence) == [
        ("Donatello", "created", "San Giorgio")], (
        "the creation frame must read the pair; the loss, if any, is downstream")

    # If the gate ever accepts the label, the end-to-end path must deliver it.
    if ConceptValidationLayer().is_valid("Donatello", sentence):
        assert _has_created(sentence, "Donatello", "San Giorgio"), (
            "the gate accepts the label but the fact is still dropped: "
            f"{_triples(sentence)}")


# ── positive: passive voice inverts the arguments ────────────────────────────

@pytest.mark.parametrize("sentence,creator,work", [
    ("La Primavera fu dipinta da Sandro Botticelli.",
     "Sandro Botticelli", "Primavera"),
    ("Il Mosè fu scolpito da Michelangelo Buonarroti.",
     "Michelangelo Buonarroti", "Mosè"),
    ("La Divina Commedia fu scritta da Dante Alighieri.",
     "Dante Alighieri", "Divina Commedia"),
    ("Il Palazzo Te fu progettato da Giulio Romano.",
     "Giulio Romano", "Palazzo Te"),
    ("La Torre Eiffel è stata costruita da Gustave Eiffel.",
     "Gustave Eiffel", "Torre Eiffel"),
    ("La Nascita di Venere fu dipinta da Sandro Botticelli nel 1485.",
     "Sandro Botticelli", "Nascita di Venere"),
])
def test_passive_creation_frame_inverts_arguments(
        sentence: str, creator: str, work: str) -> None:
    assert _has_created(sentence, creator, work), _triples(sentence)


def test_passive_agent_with_an_embedded_da_is_not_truncated() -> None:
    """``Leonardo da Vinci`` is a name, not an agent plus a place."""
    sentence = "La Gioconda fu dipinta da Leonardo da Vinci."
    assert _has_created(sentence, "Leonardo da Vinci", "Gioconda"), _triples(
        sentence)


def test_passive_frame_never_swaps_the_direction() -> None:
    """The work must never be recorded as the creator."""
    sentence = "La Primavera fu dipinta da Sandro Botticelli."
    pairs = _created(sentence)
    assert ("Primavera", "Sandro Botticelli") not in pairs, pairs


def test_trailing_temporal_modifier_is_not_part_of_the_agent() -> None:
    sentence = "Il re Giovanni firmò la Magna Carta nel 1215."
    assert _has_created(sentence, "re Giovanni", "Magna Carta"), _triples(
        sentence)


# ── evidence contract (RC-7) ─────────────────────────────────────────────────

def test_evidence_is_the_extracted_sentence_verbatim() -> None:
    sentence = "Giotto dipinse la Cappella degli Scrovegni."
    rels = _extract(sentence)
    assert rels
    for r in rels:
        assert r.source_sentence == sentence
        assert r.evidence == sentence


def test_no_relation_is_emitted_without_a_source_sentence() -> None:
    for r in _extract("Giotto dipinse la Cappella degli Scrovegni."):
        assert r.source_sentence.strip(), r


# ── negative: nothing is asserted by a non-assertive sentence ────────────────

@pytest.mark.parametrize("sentence", [
    "Michelangelo non dipinse il David.",
    "Se Giotto dipinse la Cappella degli Scrovegni, allora fu pagato.",
    "Chi dipinse la Cappella degli Scrovegni?",
    "Il critico afferma che Giotto dipinse la Cappella degli Scrovegni.",
    "Secondo il biografo, Raffaello dipinse la Madonna Sistina.",
    # Negation *inside* the passive frame: the subject/verb adjacency rule of
    # the active frame cannot catch it, only the explicit negation guard can.
    # Without the guard this reads as ``created(Botticelli, "Primavera non")``.
    "La Primavera non fu dipinta da Sandro Botticelli.",
    "La Gioconda non è stata dipinta da Leonardo.",
    "Il David non fu scolpito da Michelangelo.",
])
def test_non_assertive_sentences_produce_no_creation_relation(sentence: str) -> None:
    assert _created(sentence) == [], _triples(sentence)


@pytest.mark.parametrize("sentence", [
    "La Primavera non fu dipinta da Sandro Botticelli.",
    "La Gioconda non è stata dipinta da Leonardo.",
    "Il David non fu scolpito da Michelangelo.",
])
def test_negated_passive_never_emits_at_frame_level(sentence: str) -> None:
    """The negation guard is a *frame* rule, so it is asserted at frame level.

    Measured: without the guard the passive frame captures ``Primavera non`` as
    the work and returns ``created(Botticelli, "Primavera non")``. The concept
    gate happens to drop that label downstream, so an end-to-end assertion
    alone would stay green while the frame fabricated a fact — a canary showed
    exactly that. The contract is that a negated sentence asserts nothing, and
    it is checked where the decision is made.
    """
    from core.knowledge_extraction import _match_creation_frames

    assert _match_creation_frames(sentence) == [], (
        f"negation must block the frame, got {_match_creation_frames(sentence)!r}")
    # …and no emitted label may carry a negation particle into the KG.
    for subject, _pred, obj in _match_creation_frames(sentence):
        assert "non" not in obj.split(), (subject, obj)


# ── negative: look-alikes that are not creation facts ────────────────────────

@pytest.mark.parametrize("sentence", [
    # composition, not creation: "è composto da" names the parts, not the maker
    "L'opera è composta da tre parti.",
    "Il comitato è composto da esperti indipendenti.",
    "La suite è composta da cinque movimenti.",
    # passive with no agent at all
    "La cattedrale fu costruita in pietra.",
    "La Gioconda fu dipinta nel 1503.",
    "Il ponte fu costruito a Roma.",
    # "da" that is temporal / instrumental, not agentive
    "Il documento è scritto da sempre nella stessa forma.",
    "Il testo è scritto da un esperto in materia.",
    # a different participle: restoring, visiting, analysing are not creating
    "Il dipinto è stato restaurato da un esperto.",
    "La mostra è stata visitata da migliaia di persone.",
    "Il contratto è stato analizzato dai legali.",
    # ``composto da`` with *capitalised* constituents: the agent-capital rule
    # cannot block these, only the deliberate exclusion of the ``compost-``
    # participle can. Reading membership as authorship is a fabricated fact.
    "La band è composta da Giovanni e Marco.",
    "Il sistema solare è composto da Mercurio e Venere.",
])
def test_look_alike_sentences_do_not_assert_creation(sentence: str) -> None:
    assert _created(sentence) == [], _triples(sentence)


def test_composition_is_not_reclassified_as_creation() -> None:
    """A meronymic ``composto da`` must never carry the ``created`` predicate."""
    for sentence in (
        "L'opera è composta da tre parti.",
        "Il comitato è composto da esperti indipendenti.",
    ):
        assert all(r.predicate != "created" for r in _extract(sentence)), (
            sentence, _triples(sentence))


# ── structural guards ────────────────────────────────────────────────────────

def test_html_wrapped_sentence_still_resolves_the_pair() -> None:
    sentence = "<p>Giotto dipinse la Cappella degli Scrovegni.</p>"
    assert _has_created(sentence, "Giotto", "Cappella degli Scrovegni"), (
        _triples(sentence))


def test_repeated_token_from_html_flattening_does_not_bind_the_subject() -> None:
    sentence = "<h1>Giotto</h1><p>Giotto dipinse la Cappella degli Scrovegni.</p>"
    assert _has_created(sentence, "Giotto", "Cappella degli Scrovegni"), (
        _triples(sentence))


def test_subject_never_ends_with_a_function_word() -> None:
    for sentence in (
        "La Gioconda fu dipinta da Leonardo da Vinci.",
        "Il re Giovanni firmò la Magna Carta nel 1215.",
    ):
        for subject, obj in _created(sentence):
            assert subject.split()[-1].lower() not in {"di", "da", "in", "con"}, (
                sentence, subject)
            assert obj.split()[-1].lower() not in {"di", "da", "in", "con"}, (
                sentence, obj)


def test_extraction_is_deterministic() -> None:
    sentence = "La Primavera fu dipinta da Sandro Botticelli nel 1485."
    first = _triples(sentence)
    for _ in range(3):
        assert _triples(sentence) == first


def test_frame_does_not_duplicate_a_sentence_relation() -> None:
    triples = _triples("La Primavera fu dipinta da Sandro Botticelli.")
    assert len(triples) == len(set(triples)), triples


def test_creation_frame_suppresses_the_bogus_copula_is_a() -> None:
    """``è dipinta da`` must not also be read as ``Primavera is_a Botticelli``."""
    for r in _extract("La Primavera è dipinta da Sandro Botticelli."):
        assert r.predicate != "is_a", _triples(
            "La Primavera è dipinta da Sandro Botticelli.")


def test_creation_frame_does_not_displace_the_locative_batch() -> None:
    """Batch L must keep working: the two tables never fight for a sentence."""
    assert any(r.predicate == "capital_of"
               for r in _extract("Parigi è la capitale della Francia."))
    assert any(r.predicate == "crosses"
               for r in _extract("Il fiume Arno attraversa Firenze."))


def test_no_creation_relation_without_an_explicit_maker() -> None:
    """A bare past participle is not a fact about who made the work."""
    for sentence in (
        "La Gioconda fu dipinta.",
        "Il David fu scolpito.",
    ):
        assert _created(sentence) == [], _triples(sentence)


def test_unknown_entities_still_yield_the_asserted_pair() -> None:
    """The frame asserts the grammar, not a gazetteer: unseen names work."""
    sentence = "Zorblax dipinse il Codice Vermiglio."
    assert _has_created(sentence, "Zorblax", "Codice Vermiglio"), _triples(
        sentence)
