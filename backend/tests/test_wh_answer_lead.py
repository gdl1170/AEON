"""A wh-question is answered with the asked relation, stated first.

Before (2026-12-04, isolated copy): "Qual è la capitale della Norvalia?" got
"Ti spiego Norvalia: ... Norvalia ha come capitale Tirsenna, e comprende ..."
- the answer was there but buried in a list of everything known. "Quando fu
costruito il ponte di Arven?" got the maker, never the date. The lead states
only extracted edges of the asked kind; a date is never a relation, so it is
quoted from the source sentence or declared absent.
"""
from core.relation_verbalizer import wh_answer_lead

X = "extracted"


def rel(pred, target, direction="out", evidence="", cls=X):
    return {"relation_type": pred, "target": target, "direction": direction,
            "evidence": evidence, "evidence_class": cls}


def test_capital_is_stated_from_the_holder():
    rels = [rel("capital_of", "Tirsenna", "in", "La capitale della Norvalia è Tirsenna."),
            rel("part_of", "Velmora", "in")]
    assert wh_answer_lead("Norvalia", rels, "Qual è la capitale della Norvalia?", X) == \
        "Tirsenna è la capitale di Norvalia."


def test_maker_is_stated_for_chi_ha():
    rels = [rel("created", "Ilaria Montebruno", "in"), rel("crosses", "Velmora")]
    assert wh_answer_lead("ponte di Arven", rels, "Chi ha costruito il ponte di Arven?", X) == \
        "Ilaria Montebruno ha creato ponte di Arven."


def test_objects_of_one_predicate_are_grouped():
    rels = [rel("produces", "grano"), rel("produces", "lana")]
    assert wh_answer_lead("Norvalia", rels, "Cosa produce la Norvalia?", X) == \
        "Norvalia produce grano, lana."


def test_unextracted_edge_is_not_stated():
    rels = [rel("capital_of", "Tirsenna", "in", cls="generated")]
    lead = wh_answer_lead("Norvalia", rels, "Qual è la capitale della Norvalia?", X)
    assert "Tirsenna è la capitale" not in lead
    assert "non posso confermarla" in lead


def test_when_quotes_the_source_sentence_with_the_date():
    ev = "Il ponte di Arven fu costruito da Ilaria Montebruno nel 1871."
    rels = [rel("created", "Ilaria Montebruno", "in", ev)]
    lead = wh_answer_lead("ponte di Arven", rels, "Quando fu costruito il ponte di Arven?", X)
    assert "1871" in lead and ev in lead
    assert "ha creato" not in lead


def test_when_without_a_dated_sentence_declares_absence():
    rels = [rel("created", "Ilaria Montebruno", "in", "Ilaria Montebruno costruì il ponte.")]
    lead = wh_answer_lead("ponte di Arven", rels, "Quando fu costruito il ponte di Arven?", X)
    assert lead == "Il grafo non contiene la data per ponte di Arven."


def test_identity_question_states_the_class():
    rels = [rel("is_a", "ingegnera", "out", "Ilaria Montebruno è un'ingegnera.")]
    assert wh_answer_lead("Ilaria Montebruno", rels, "Chi è Ilaria Montebruno?", X) == \
        "Ilaria Montebruno è un'ingegnera."


def test_unsupported_is_a_is_not_stated():
    rels = [rel("is_a", "Ultimate Raspberry", "out",
                "Python è il linguaggio principale per programmare Ultimate Raspberry.")]
    assert wh_answer_lead("Python", rels, "Cos'è il Python?", X) == ""


def test_yes_no_and_unfocused_questions_get_no_lead():
    rels = [rel("produces", "grano")]
    assert wh_answer_lead("Norvalia", rels, "La Norvalia produce grano?", X) == ""
    assert wh_answer_lead("Norvalia", rels, "Parlami della Norvalia", X) == ""


def test_absence_is_left_to_the_absence_lead():
    rels = [rel("produces", "grano")]
    assert wh_answer_lead("Norvalia", rels, "Qual è la capitale della Norvalia?", X) == ""


def test_specific_cue_wins_over_dove():
    rels = [rel("part_of", "Norvalia"), rel("flows_into", "Ardico"),
            rel("crosses", "ponte di Arven", "in")]
    assert wh_answer_lead("Velmora", rels, "Dove sfocia il Velmora?", X) == \
        "Velmora sfocia in Ardico."


def test_dove_does_not_state_what_crosses_the_topic():
    rels = [rel("located_in", "Norvalia"), rel("crosses", "ponte di Arven", "in")]
    assert wh_answer_lead("Tirsenna", rels, "Dove si trova Tirsenna?", X) == \
        "Tirsenna ha come collocazione Norvalia."


def test_lead_starts_with_a_capital_letter():
    rels = [rel("causes", "carestia")]
    assert wh_answer_lead("siccità", rels, "Cosa causa la siccità?", X) == \
        "Siccità causa carestia."


def test_purpose_question_states_used_for():
    rels = [rel("used_for", "irrigazione dei campi")]
    assert wh_answer_lead("Velmora", rels, "A cosa serve il Velmora?", X) == \
        "Velmora serve per irrigazione dei campi."
