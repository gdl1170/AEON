"""FASE 533 — fragments of a question are not concepts (P1-5 / F-05, F-06).

The gate is ``ConceptValidationLayer``: it is consulted at ingestion
(``graph_ingestion``, ``cognitive_learning_controller``) and at induction
(``reasoning_engine``), so rejecting a label here keeps it out of both the
Knowledge Graph and the answer text.

Two classes of label are covered:

* closed-class fragments — a function word alone, or a phrase opened by one
  ("che non", "che cosa", "ciò che", "quello che");
* verb forms mined out of a sentence — the actual defect labels are
  "Mancano" (from "Mancano i dati…") and "progettati" (from
  "…sono stati progettati").

A substantivised participle is a noun and must survive
("stati", "dati", "risultato"): the rule is closed-class, i.e. it only fires
for a form generated from a verb that is in the lexicon, and never for a word
on the allow-list.
"""

from core.concept_validation_layer import ConceptValidationLayer

FRAGMENTS = (
    "che non",
    "che cosa",
    "ciò che",
    "quello che",
    "quale",
    "cosa",
)


def test_rejects_closed_class_fragments():
    gate = ConceptValidationLayer()
    for label in FRAGMENTS:
        assert not gate.is_valid(label), label


def test_rejects_verb_forms_mined_from_the_question():
    gate = ConceptValidationLayer()
    for label in ("Mancano", "mancano", "progettati", "progettano"):
        result = gate.validate(label)
        assert not result["accepted"], (label, result)
        assert "forma verbale" in result["flags"], (label, result)


def test_verb_rejection_does_not_need_a_document_context():
    # The T2 flow extracts the label from the user question itself, where it
    # occurs once: document independence would score it 0.55 and let it in.
    gate = ConceptValidationLayer()
    ctx = ("Mancano i dati per calcolare il margine: ho i clienti, "
           "non ho gli ordini.")
    assert not gate.is_valid("Mancano", ctx)


def test_substantivised_participles_survive():
    gate = ConceptValidationLayer()
    for label in ("stati", "risultato", "poteri"):
        assert gate.is_valid(label), (label, gate.validate(label))


def test_generic_noun_is_rejected_for_being_generic_not_because_it_is_a_participle():
    # "dati" is already a _GENERIC_NOUNS rejection, on purpose and independently
    # of this task. The participle rule must not be what rejects it, otherwise
    # the two policies would be indistinguishable in the trace.
    result = ConceptValidationLayer().validate("dati")
    assert not result["accepted"], result
    assert "nome generico" in result["flags"], result
    assert "forma verbale" not in result["flags"], result


def test_real_concepts_still_pass():
    gate = ConceptValidationLayer()
    for label in ("Python", "rete neurale", "Veltrix", "protocollo Nimbus"):
        assert gate.is_valid(label), (label, gate.validate(label))


def test_abstention_topic_does_not_name_a_verb_form():
    # F-05/F-06 residual: the gate keeps the fragments out of the KG, but the
    # abstention used to *name* them as the missing topic ("conoscenza
    # consolidata su Analizza, mancano, redditività"). The same closed class
    # now filters the topic list, so the fragment never reaches the answer.
    from core.cognitive_router import _clean_topic_terms

    query = "Mancano i dati sugli ordini progettati: analizza la redditività."
    kept = _clean_topic_terms(
        ["Mancano", "progettati", "ordini", "redditività"], query
    )
    assert "Mancano" not in kept
    assert "progettati" not in kept
    assert "ordini" in kept


def test_abstention_answer_does_not_quote_the_fragment():
    from core.cognitive_router import CognitiveRouter

    answer = CognitiveRouter._build_graceful_no_knowledge_answer(
        None,
        ["Mancano", "progettati"],
        ["Mancano", "progettati"],
        None,
        "Mancano i dati sugli ordini progettati",
    )
    assert "Mancano" not in answer
    assert "progettati" not in answer


def test_participle_shaped_nouns_are_not_swallowed():
    # Verification finding: a participle rule that generates the feminine
    # forms must not reject the large -ata/-ita noun class. These are names,
    # not fragments.
    gate = ConceptValidationLayer()
    for label in (
        "partita", "portata", "durata", "chiamata", "camminata",
        "fermata", "trovata", "passata", "giocata", "parlata",
    ):
        assert gate.is_valid(label), (label, gate.validate(label))


def test_feminine_participle_fragments_are_still_rejected():
    # The counterpart: the noun allow-list must not turn into a bypass.
    gate = ConceptValidationLayer()
    for label in ("progettata", "progettate", "mancata", "mancate"):
        result = gate.validate(label)
        assert not result["accepted"], (label, result)
        assert "forma verbale" in result["flags"], (label, result)
