"""RC-10 / FASE 1.1 — general action frames (batch 3b).

Purpose
-------
Batch L (locative), batch 2 (creation) and batch 3a (meronymy) each read one
*grammatical family*.  The DEV funnel after batch 3a still shows the two
largest missing families as ``operation`` (28 facts) and ``causal`` (19): those
facts are carried by an ordinary transitive sentence — ``<subject> <verb>
<object>`` — which the legacy ``_VERB_PREDICATES`` table only reads when the
subject starts with a capital letter and the verb is already listed in it.

This batch adds a **gap-fill** reader, not a replacement:

* the legacy table keeps precedence (an already certified reading never
  changes shape because a second reader exists);
* the action frames run only on sentences for which the legacy path emitted
  **nothing** (``sentence in legacy_sentences`` → skip);
* at most **one** assertion per sentence: a sentence states one predicate.

Contract this module fixes (a future edit must not weaken it)

* every relation carries the *extracted sentence* as ``source_sentence`` — a
  generator-produced sentence is never evidence (RC-7);
* the verb → predicate mapping lives in named **semantic families**, so a verb
  cannot silently migrate from ``causes`` to ``affects``; every mapped
  predicate is declared in ``RELATION_TAXONOMY`` (the explicit inventory);
* an unknown ``-ire`` verb (``-isce``/``-iscono``, ≥ 6 characters) falls back
  to the neutral, declared ``operates_on`` — it is never guessed into a
  causal or creative relation;
* **no rewriting**: the object keeps the phrase the sentence actually states
  (``colore verde delle foglie``), so an M1 residual is published rather than
  hidden behind a corpus-shaped truncation;
* a **negated**, **conditional**, **modal**, **future**, **interrogative** or
  **reported** sentence asserts nothing (the shared ``_frame_ready_text``
  prelude and the local negation probe);
* the frame layer and the extractor are asserted **separately**: a frame that
  emits the right pair is schema evidence, while a pair the concept/relation
  gate refuses is a declared residual, never a capability gain.
"""

from __future__ import annotations

import pytest

from core.enhanced_knowledge_graph import RELATION_TAXONOMY
from core.knowledge_extraction import (
    _ACTION_FALLBACK_MIN,
    _ACTION_VERB_FAMILIES,
    _ACTION_VERB_PREDICATES,
    RelationExtractor,
    _build_action_predicates,
    _match_action_frames,
)


def _frames(sentence: str):
    """Frame-level triples, *before* the relation/concept gate."""
    return list(_match_action_frames(sentence))


def _rels(sentence: str):
    """KG-admissible triples: the full extractor, gate included."""
    return [
        (r.subject, r.predicate, r.object)
        for r in RelationExtractor().extract([sentence], [], [])
    ]


def _one(sentence: str):
    got = _frames(sentence)
    assert len(got) == 1, f"expected exactly one frame for {sentence!r}, got {got}"
    return got[0]


# ---------------------------------------------------------------------------
# 1. Inventory — the mapping must stay auditable and declared
# ---------------------------------------------------------------------------

def test_every_verb_belongs_to_exactly_one_family():
    seen = {}
    for predicate, verbs in _ACTION_VERB_FAMILIES:
        for verb in verbs:
            assert verb not in seen, (
                f"{verb!r} is declared in both {seen.get(verb)!r} and {predicate!r}"
            )
            seen[verb] = predicate
    assert seen, "the action inventory cannot be empty"


def test_flattening_is_deterministic_and_order_stable():
    first = _build_action_predicates(_ACTION_VERB_FAMILIES)
    second = _build_action_predicates(_ACTION_VERB_FAMILIES)
    assert first == second
    assert first == _ACTION_VERB_PREDICATES


def test_mapping_keys_are_normalised_lowercase():
    for key in _ACTION_VERB_PREDICATES:
        assert key == key.casefold()
        assert key.strip() == key


def test_every_action_predicate_is_declared_in_the_taxonomy():
    declared = set(RELATION_TAXONOMY)
    used = set(_ACTION_VERB_PREDICATES.values())
    assert used <= declared, f"undeclared predicates: {sorted(used - declared)}"


def test_neutral_fallback_predicate_is_declared():
    assert "operates_on" in RELATION_TAXONOMY
    assert "operates_on" in set(_ACTION_VERB_PREDICATES.values())


def test_blocking_verb_is_not_in_the_inventory():
    # ``blocca`` is deliberately excluded: its object is the thing *blocked*,
    # so the sentence states a negative outcome we have no predicate for.
    # Rewriting it would fabricate a direction.
    assert "blocca" not in _ACTION_VERB_PREDICATES
    assert "bloccano" not in _ACTION_VERB_PREDICATES
    assert _frames("Il maintenance gate blocca le scritture non autorizzate.") == []


def test_families_do_not_cross_semantics():
    assert _ACTION_VERB_PREDICATES["causa"] == "causes"
    assert _ACTION_VERB_PREDICATES["migliora"] == "improves"
    assert _ACTION_VERB_PREDICATES["protegge"] == "protects"
    assert _ACTION_VERB_PREDICATES["legge"] == "reads"
    assert _ACTION_VERB_PREDICATES["scrive"] == "writes"
    assert _ACTION_VERB_PREDICATES["controlla"] == "controls"


def test_fallback_requires_a_minimum_length():
    assert _ACTION_FALLBACK_MIN >= 6
    # "cresce" (6) does not end in the -ire marker; "nutre" (5) is too short.
    assert _frames("La pianta cresce rapidamente.") == []


# ---------------------------------------------------------------------------
# 2. Purpose → requires  (the purpose clause is the subject)
# ---------------------------------------------------------------------------

def test_purpose_frame_reads_the_infinitive_clause_as_subject():
    assert _one("Per aprire la porta serve la chiave.") == (
        "aprire la porta", "requires", "chiave")


def test_purpose_frame_accepts_occorre_and_plural_forms():
    assert _one("Per accendere il fuoco occorre ossigeno.")[1] == "requires"
    assert _one("Per unire due tabelle serve un join.")[1] == "requires"


def test_purpose_frame_handles_necessario_construction():
    assert _one("Per unire due tabelle è necessario un join.") == (
        "unire due tabelle", "requires", "join")


def test_purpose_frame_does_not_invent_a_verb():
    assert _frames("La chiave apre la porta.") == []


# ---------------------------------------------------------------------------
# 3. based_on / depends_on
# ---------------------------------------------------------------------------

def test_based_on_frame_resolves_the_longest_contraction():
    # "su" must not win over "su" + determiner: "sul" is one token.
    assert _one("Il sistema si basa su Python.") == ("sistema", "based_on", "Python")
    assert _one("Il processo si basa sulle regole.") == (
        "processo", "based_on", "regole")


def test_based_on_frame_handles_the_elided_article():
    assert _one("La cache si basa sull'evidenza estratta.") == (
        "cache", "based_on", "evidenza estratta")


def test_depends_on_frame_resolves_dal_before_da():
    # Regression: "da|dal" ordering turned "dal database" into "l database".
    assert _one("L'applicazione dipende dal database.") == (
        "applicazione", "depends_on", "database")


def test_depends_on_frame_handles_a_feminine_contraction():
    assert _one("Il risultato dipende dalla configurazione.") == (
        "risultato", "depends_on", "configurazione")


# ---------------------------------------------------------------------------
# 4. orbits / causes-to
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("sentence,subject,obj", [
    ("La Terra ruota intorno al Sole.", "Terra", "Sole"),
    ("Il satellite orbita attorno alla Terra.", "satellite", "Terra"),
    ("I pianeti orbitano intorno al Sole.", "pianeti", "Sole"),
])
def test_orbits_frame_reads_both_verbs_and_both_prepositions(
        sentence, subject, obj):
    assert _one(sentence) == (subject, "orbits", obj)


def test_orbits_frame_does_not_leave_the_preposition_in_the_object():
    # Regression: before the longest-first alternation fix the object was
    # "attorno alla Terra" because the specialised frame never matched.
    for sentence in ("Il satellite orbita attorno alla Terra.",
                     "La Terra ruota intorno al Sole."):
        assert not any(
            w in _one(sentence)[2].split()
            for w in ("attorno", "intorno")), _one(sentence)


@pytest.mark.parametrize("sentence,subject,obj", [
    ("La guerra portò alla caduta dell'impero.", "guerra", "caduta dell'impero"),
    ("La scoperta portò a nuove tecnologie.", "scoperta", "nuove tecnologie"),
])
def test_causes_to_frame_reads_motion_to_result(sentence, subject, obj):
    assert _one(sentence) == (subject, "causes", obj)


def test_causes_to_frame_does_not_fire_on_a_plain_motion():
    # "porta la borsa" is not an effect: only the `a`-complement reading is
    # taken, and the generic scan then reads the literal object.
    got = _frames("Il facchino porta la valigia.")
    assert got == [] or got[0][1] != "causes"


# ---------------------------------------------------------------------------
# 5. Passive → participates_in
# ---------------------------------------------------------------------------

def test_passive_frame_reads_the_patient_as_subject():
    assert _one("Napoleone fu sconfitto nella battaglia di Waterloo.") == (
        "Napoleone", "participates_in", "battaglia di Waterloo")


def test_passive_frame_accepts_venne_and_durante():
    assert _one("Il campione venne premiato durante la cerimonia.") == (
        "campione", "participates_in", "cerimonia")


def test_passive_frame_emits_nothing_for_a_date_adjunct():
    # "fu costruita nel 1296 a Firenze": the preposition binds a date, so the
    # tail is a temporal adjunct and there is no event to report.  Emitting
    # `participates_in(cattedrale, "1296 a Firenze")` would be a fabricated
    # relation, not a capacity gain.
    assert _frames("La cattedrale fu costruita nel 1296 a Firenze.") == []
    assert _frames("Il ponte fu costruito nel 1889 a Parigi.") == []


def test_passive_frame_requires_a_participle_ending():
    # "fu il primo" is a copula with a noun phrase, not a passive verb.
    assert _frames("Il modulo fu il primo componente.") == []


def test_passive_frame_respects_negation():
    assert _frames("Il campione non fu premiato durante la cerimonia.") == []


# ---------------------------------------------------------------------------
# 6. Generic `<subject> <verb> <object>`
# ---------------------------------------------------------------------------

def test_generic_frame_reads_a_lowercase_subject():
    # The legacy table requires a capital-initial subject: this is exactly the
    # gap the action frame fills.
    assert _one("Il parser estrae le relazioni dal testo.") == (
        "parser", "operates_on", "relazioni")


def test_generic_frame_maps_the_whole_inventory():
    assert _one("La memoria legge i dati dal disco.") == ("memoria", "reads", "dati")
    assert _one("La cache firma i token di accesso.") == (
        "cache", "writes", "token di accesso")
    assert _one("Il database contiene i record.") == ("database", "contains", "record")
    assert _one("Il team possiede il repository.") == ("team", "has", "repository")


def test_generic_frame_uses_the_neutral_fallback_for_unknown_ire_verbs():
    assert _one("Il servizio stabilisce la connessione.") == (
        "servizio", "operates_on", "connessione")


def test_generic_frame_does_not_guess_an_unknown_verb():
    assert _frames("Il modulo comprime i file.") == []
    assert _frames("Il sensore rileva il movimento.") == []


def test_generic_frame_takes_the_first_inventory_verb_after_the_subject():
    # "estrae" is index 2 -> subject "Il modulo", object cut before "e".
    assert _one("Il modulo estrae le relazioni dal testo e le salva.") == (
        "modulo", "operates_on", "relazioni")


def test_generic_frame_cuts_the_object_at_a_relative_marker():
    assert _one("Il record contiene un campo che descrive il valore.") == (
        "record", "contains", "campo")


def test_generic_frame_skips_a_relative_clause_in_the_subject():
    # "il tecnico che usa …" — the relative verb is not the main assertion.
    assert _frames("Il tecnico che usa lo strumento misura la temperatura.") == []


def test_generic_frame_never_takes_the_verb_as_subject():
    assert _frames("Controlla il sistema.") == []


def test_generic_frame_requires_three_tokens():
    assert _frames("Legge.") == []
    assert _frames("Il sistema.") == []


# ---------------------------------------------------------------------------
# 7. Argument normalisation (frame-local rules, declared)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("sentence,obj", [
    ("La macchina misura le prestazioni su un nodo isolato.", "prestazioni"),
    ("Il modulo elabora i dati in tempo reale.", "dati"),
    ("Il documento descrive il protocollo con grande precisione.", "protocollo"),
    ("Il test verifica il comportamento in modo corretto.", "comportamento"),
    ("Il report ordina i risultati per anno.", "risultati"),
    ("Lo script salva i risultati su disco.", "risultati"),
])
def test_trailing_adjuncts_are_removed_from_the_object(sentence, obj):
    assert _one(sentence)[2] == obj


def test_the_di_family_is_never_stripped():
    # "delle piante" is a complement of the noun, not an adjunct: removing it
    # would silently narrow a fact the source did not narrow.
    assert _one("La pioggia favorisce la crescita delle piante.") == (
        "pioggia", "improves", "crescita delle piante")
    assert _one("La clorofilla causa il colore verde delle foglie.") == (
        "clorofilla", "causes", "colore verde delle foglie")


def test_a_temporal_year_is_stripped_from_the_object():
    assert _one("Cristoforo Colombo scoprì l'America nel 1492.") == (
        "Cristoforo Colombo", "operates_on", "America")


def test_a_di_family_date_is_removed_by_the_temporal_rule():
    # ``nel 1492`` is also removed by the general trailing-PP rule, so it cannot
    # prove the temporal rule is load-bearing.  The di-family form is removed
    # *only* by ``_ACTION_TEMPORAL``: without it the object becomes
    # ``America del 1492`` and the pair leaves the graph.
    #
    # Known residual, published rather than hidden: a di-family year after a
    # *thing* can be a genuine noun complement (``i risultati del 1990``), and
    # the rule strips it there too.  Separating "event date" from "property of
    # the object" needs syntax this reader does not have; the rule is kept
    # narrow to years/decades and the ambiguity is not resolved by a lexicon.
    assert _one("Cristoforo Colombo scoprì l'America del 1492.") == (
        "Cristoforo Colombo", "operates_on", "America")


def test_leading_preposition_and_determiner_are_stripped():
    assert _one("Il parser risponde con il percorso knowledge graph.") == (
        "parser", "operates_on", "percorso knowledge graph")


def test_leading_quantifier_is_stripped():
    assert _one("La prevenzione previene molte malattie.")[2] == "malattie"


def test_elided_article_is_stripped():
    assert _one("La cache memorizza l'indice.")[2] == "indice"


def test_a_manner_adverb_is_never_an_object():
    assert _frames("Il sistema migliora sensibilmente.") == []


def test_a_pure_year_is_never_an_object():
    assert _frames("Il contratto decorre dal 2020.") == []


def test_a_function_word_cannot_head_or_tail_an_argument():
    assert _frames("Il modulo elabora e salva.") == []


def test_a_subject_equal_to_its_object_is_not_a_fact():
    assert _frames("Il modulo legge il modulo.") == []


# ---------------------------------------------------------------------------
# 8. Assertiveness guards (shared prelude + local negation)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("sentence", [
    "Il sistema non usa Python.",
    "Il parser non estrae le relazioni dal testo.",
])
def test_negation_suppresses_the_action_frame(sentence):
    assert _frames(sentence) == []


@pytest.mark.parametrize("sentence", [
    # The negator sits *inside* the subject noun phrase, so no downstream guard
    # can see it: the head ("modulo") and the tail ("testato"/"formato") are
    # both ordinary words, and the extracted label would read as a positive
    # fact about a negated subject.  The local negation guard abstains.
    #
    # This is a deliberate over-block, not an oversight: telling the negated
    # modifier ("non ancora testato") from the negated predicate ("non
    # controlla") needs syntax this reader does not have, and abstaining is the
    # safe direction (a smaller true graph beats a larger invented one).
    "Il modulo non ancora testato controlla il flusso.",
    "Il sistema né nuovo né vecchio controlla il corpo.",
    "Il tecnico non ancora formato archivia i rapporti.",
])
def test_a_negator_inside_the_subject_abstains(sentence):
    assert _frames(sentence) == []


@pytest.mark.parametrize("sentence", [
    "Se il parser estrae le relazioni dal testo.",
    "Qualora il sistema usi Python.",
    "Quando il modulo salva i risultati.",
])
def test_non_assertive_clauses_assert_nothing(sentence):
    assert _frames(sentence) == []


def test_a_question_is_not_an_assertion():
    assert _frames("Il parser estrae le relazioni dal testo?") == []


def test_reported_speech_is_not_an_assertion():
    assert _frames("Secondo l'autore il parser estrae le relazioni.") == []


def test_empty_and_whitespace_input_return_nothing():
    assert _frames("") == []
    assert _frames("   ") == []


# ---------------------------------------------------------------------------
# 9. Single emission per sentence
# ---------------------------------------------------------------------------

def test_at_most_one_assertion_per_sentence():
    sentences = [
        "Il modulo stima il costo e valida il risultato.",
        "La funzione calcola il totale e scrive il file.",
        "Il satellite orbita attorno alla Terra e misura il campo.",
    ]
    for sentence in sentences:
        assert len(_frames(sentence)) <= 1, sentence


def test_the_specialised_reading_wins_over_the_generic_scan():
    # "si basa su" also contains no inventory verb, but if a specialised frame
    # and a generic verb coexist the specialised one must win.
    assert _one("Il satellite orbita attorno alla Terra.")[1] == "orbits"
    assert _one("Il processo si basa su regole deterministiche.")[1] == "based_on"


# ---------------------------------------------------------------------------
# 10. Extractor integration — evidence binding (RC-7) and gate outcome
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("sentence,subject,predicate,obj", [
    ("La clorofilla causa il colore verde delle foglie.",
     "clorofilla", "causes", "colore verde delle foglie"),
    ("Il sistema nervoso controlla il corpo.",
     "sistema nervoso", "controls", "corpo"),
])
def test_admissible_pairs_reach_the_extractor_with_the_extracted_sentence(
        sentence, subject, predicate, obj):
    extracted = RelationExtractor().extract([sentence], [], [])
    assert extracted, "the gate refused a pair the schema emitted"
    match = [r for r in extracted if r.predicate == predicate]
    assert match, [r.predicate for r in extracted]
    relation = match[0]
    assert (relation.subject, relation.object) == (subject, obj)
    # RC-7: the evidence is the sentence read from the source, never a
    # generated description.
    assert relation.source_sentence == sentence


def test_frame_emission_and_gate_acceptance_are_separate_layers():
    # Same schema, two different gate outcomes: the schema is not the gate.
    accepted = "Il sistema nervoso controlla il corpo."
    refused = "Il sistema permette la fotosintesi."
    for sentence in (accepted, refused):
        assert _frames(sentence), f"the schema must emit for {sentence!r}"
    assert _rels(accepted), "the gate must admit a real multiword concept"
    assert _rels(refused) == [], "the gate must refuse the generic noun 'sistema'"


@pytest.mark.parametrize("sentence,pair", [
    ("Il fumo causa danni alla salute.", ("fumo", "causes", "danni alla salute")),
    ("La luce permette la fotosintesi.", ("luce", "enables", "fotosintesi")),
])
def test_short_nouns_are_admitted_by_the_gate(sentence, pair):
    # Was the declared residual of `concept_validation_layer` (class ii): a
    # lowercase label of <= 4 characters scored 0.488 < 0.55 and the fact was
    # lost. Closed 2026-12-04 (a short noun ending in a vowel is a word, see
    # tests/test_short_noun_stability.py); the 0.55 floor is unchanged.
    assert _frames(sentence), "the schema must still emit the pair"
    assert _rels(sentence) == [pair]


def test_a_generic_noun_is_refused_but_its_compound_is_admitted():
    # "sistema" alone is in `_GENERIC_NOUNS`; "sistema nervoso" is a real
    # multiword concept and passes.
    assert _frames("Il sistema si basa su Python.") == [
        ("sistema", "based_on", "Python")]
    assert _rels("Il sistema si basa su Python.") == []
    assert _rels("Il sistema nervoso controlla il corpo.")


# ---------------------------------------------------------------------------
# 11. Declared residuals (measurements, not wishes)
# ---------------------------------------------------------------------------

def test_determina_is_mapped_as_a_cause():
    # Physical sense ("la siccità determina la carestia").  Where the corpus
    # means "establishes, ascertains", the predicate mismatch is accepted and
    # published: M1 compares the pair, not the predicate.
    assert _ACTION_VERB_PREDICATES["determina"] == "causes"
    assert _one("La siccità determina la carestia.")[1] == "causes"


def test_the_object_phrase_is_never_truncated_to_a_head_noun():
    # `colore verde delle foglie` vs the GT pair `colore verde` is a published
    # M1 residual; truncating would fabricate a different fact.
    assert _one("La clorofilla causa il colore verde delle foglie.")[2] == \
        "colore verde delle foglie"


def test_the_frame_does_not_touch_an_already_legacy_sentence():
    # "Java supporta …" is certified through `_VERB_PREDICATES`: the gap-fill
    # must not re-read it, and the predicate must stay the legacy one.
    extracted = RelationExtractor().extract(
        ["Java supporta la programmazione orientata agli oggetti."], [], [])
    assert extracted, "legacy reading disappeared"
    assert extracted[0].predicate == "supports"


# ---------------------------------------------------------------------------
# 12. Determinism of the frame layer
# ---------------------------------------------------------------------------

def test_frame_layer_is_deterministic_for_a_fixed_sentence_set():
    sentences = [
        "Il parser estrae le relazioni dal testo.",
        "La memoria legge i dati dal disco.",
        "Il satellite orbita attorno al Sole.",
        "La pioggia favorisce la crescita delle piante.",
        "Per aprire la porta serve la chiave.",
        "Napoleone fu sconfitto nella battaglia di Waterloo.",
        "Il modulo non usa Python.",
    ]
    first = [_frames(s) for s in sentences]
    second = [_frames(s) for s in sentences]
    assert first == second


def test_a_repeated_sentence_yields_the_same_emission():
    sentence = "La cache firma i token di accesso."
    assert [_frames(sentence) for _ in range(5)] == [
        [("cache", "writes", "token di accesso")]] * 5
