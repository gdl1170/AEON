"""B0: answers state the graph's predicate instead of a generic relation."""
from __future__ import annotations

import ast
import os
import subprocess
import sys
from types import SimpleNamespace

import pytest

from core.enhanced_knowledge_graph import RELATION_TAXONOMY
from core.relation_verbalizer import (
    GENERIC_PHRASE,
    NOT_CONFIRMED_LEAD,
    NOT_SUPPORTED_LEAD,
    NOT_VERIFIED_LEAD,
    RELATION_PHRASES,
    focus_predicates,
    is_yes_no_question,
    order_relations,
    phrase_for,
    relations_sentence,
    unmapped_predicates,
    verbalises_relation,
    yes_no_lead,
)

EX = "extracted"


def rel(target, predicate, direction="out", cls=EX):
    return {"target": target, "relation_type": predicate, "direction": direction,
            "evidence_class": cls}


def test_every_taxonomy_predicate_has_a_phrase():
    assert set(RELATION_TAXONOMY) <= set(RELATION_PHRASES)


def test_only_associative_placeholders_use_the_generic_phrase():
    generic = {p for p, pair in RELATION_PHRASES.items() if GENERIC_PHRASE in pair}
    assert generic == {"associated_with", "related"}


@pytest.mark.parametrize("predicate,direction,expected", [
    ("capital_of", "in", "ha come capitale"),
    ("capital_of", "out", "è la capitale di"),
    ("created", "in", "è opera di"),
    ("is_a", "out", "è"),
])
def test_phrase_depends_on_the_direction(predicate, direction, expected):
    assert phrase_for(predicate, direction) == expected


@pytest.mark.parametrize("predicate,direction", [
    ("never_declared", "out"), ("capital_of", None), ("capital_of", "sideways"), (None, "out"),
])
def test_unknown_predicate_or_direction_claims_nothing_specific(predicate, direction):
    assert phrase_for(predicate, direction) == GENERIC_PHRASE


def test_unmapped_predicates_are_reported():
    assert unmapped_predicates([rel("X", "never_declared"), rel("Y", "is_a")]) == ["never_declared"]


def test_france_capital_comes_first_when_asked():
    rels = [rel("Corsica", "part_of", "in"), rel("Parigi", "capital_of", "in")]
    assert relations_sentence("Francia", rels, "Qual è la capitale della Francia?") == (
        "Inoltre Francia ha come capitale Parigi, e comprende Corsica.")


def test_order_is_unchanged_without_a_cue():
    rels = [rel("Corsica", "part_of", "in"), rel("Parigi", "capital_of", "in")]
    assert order_relations(rels, "Parlami della Francia.") == rels


def test_gioconda_names_its_maker():
    sentence = relations_sentence(
        "Gioconda", [rel("Leonardo da Vinci", "created", "in")], "Chi ha dipinto la Gioconda?")
    assert sentence == "Inoltre Gioconda è opera di Leonardo da Vinci."


def test_same_phrase_groups_targets_and_drops_duplicates():
    rels = [rel("Parigi", "capital_of", "in"), rel("Roma", "capital_of", "in"),
            rel("Parigi", "capital_of", "in")]
    assert relations_sentence("Francia", rels) == "Inoltre Francia ha come capitale Parigi, Roma."


def test_clause_starting_with_e_takes_ed():
    rels = [rel("Roma", "located_in"), rel("Italia", "capital_of")]
    assert relations_sentence("X", rels) == (
        "Inoltre X ha come collocazione Roma, ed è la capitale di Italia.")


def _is_a(target, evidence, direction="out"):
    return {**rel(target, "is_a", direction), "evidence": evidence}


def test_is_a_not_said_by_the_source_stays_generic():
    relation = _is_a("Ultimate Raspberry", "Python è il linguaggio principale per programmare Ultimate Raspberry.")
    assert relations_sentence("Python", [relation]) == "Inoltre Python è in relazione con Ultimate Raspberry."


def test_is_a_said_by_the_source_is_stated():
    assert relations_sentence("Sole", [_is_a("stella", "Il Sole è una stella.")]) == "Inoltre Sole è una stella."
    assert relations_sentence("stella", [_is_a("Sole", "Il Sole è una stella.", "in")]) == (
        "Inoltre stella ha come esempio Sole.")


def test_is_a_from_a_structured_record_is_stated():
    relation = _is_a("solido", "ghiaccio | is_a | solido [record:a.csv#row:3#sha256:ab]")
    assert relations_sentence("ghiaccio", [relation]) == "Inoltre ghiaccio è solido."


def test_unsupported_is_a_never_confirms_a_yes():
    relation = _is_a("Ultimate Raspberry", "Python è il linguaggio principale per programmare Ultimate Raspberry.")
    lead = yes_no_lead("Python", [relation], "Python è Ultimate Raspberry?", EX)
    # The edge HAS an extracted sentence; it just does not say "Python è X".
    # Calling it "senza una frase estratta" would misstate the evidence.
    assert lead == NOT_SUPPORTED_LEAD
    assert not lead.startswith("Sì")
    assert lead != NOT_VERIFIED_LEAD


def test_multiword_label_with_function_word_is_found_in_the_question():
    """"linguaggio di programmazione" is named in "un linguaggio di
    programmazione": dropping "di" from the label only made it unfindable."""
    relation = _is_a("linguaggio di programmazione", "Python è il linguaggio di programmazione principale.")
    assert yes_no_lead("Python", [relation], "Python è un linguaggio di programmazione?", EX) == (
        "Sì: Python è un linguaggio di programmazione.")
    assert yes_no_lead("Python", [relation], "Python è un linguaggio di markup?", EX) != (
        "Sì: Python è un linguaggio di programmazione.")


def test_no_relations_no_sentence():
    assert relations_sentence("X", []) == ""


@pytest.mark.parametrize("query,expected", [
    ("Il Sole è una stella?", True), ("Roma è la capitale dell'Italia?", True),
    ("Cos'è il Sole?", False), ("Chi ha dipinto la Gioconda?", False),
    ("Dove si trova il Colosseo?", False), ("Il Sole è una stella.", False), ("", False),
])
def test_yes_no_detection(query, expected):
    assert is_yes_no_question(query) is expected


def test_yes_requires_a_direct_extracted_edge():
    lead = yes_no_lead("stella", [rel("Sole", "is_a", "in")], "Il Sole è una stella?", EX)
    assert lead == "Sì: Sole è stella."


def test_generated_edge_never_confirms():
    lead = yes_no_lead("stella", [rel("Sole", "is_a", "in", "generated")],
                       "Il Sole è una stella?", EX)
    assert lead == NOT_VERIFIED_LEAD


def test_census_unavailable_never_confirms():
    lead = yes_no_lead("stella", [rel("Sole", "is_a", "in")], "Il Sole è una stella?", None)
    assert lead == NOT_VERIFIED_LEAD


def test_reversed_question_is_not_confirmed():
    lead = yes_no_lead("stella", [rel("Sole", "is_a", "in")], "Una stella è il Sole?", EX)
    assert lead == NOT_CONFIRMED_LEAD


def test_other_predicate_does_not_confirm_a_copula():
    lead = yes_no_lead("stella", [rel("Sole", "orbits", "in")], "Il Sole è una stella?", EX)
    assert lead == NOT_CONFIRMED_LEAD


def test_missing_edge_is_declared_not_denied():
    lead = yes_no_lead("Luna", [], "La Luna è un pianeta?", EX)
    assert lead == NOT_CONFIRMED_LEAD
    assert not lead.lower().startswith("no")


def test_capital_cue_confirms_capital_of():
    lead = yes_no_lead("Roma", [rel("Italia", "capital_of", "out")],
                       "Roma è la capitale dell'Italia?", EX)
    assert lead == "Sì: Roma è la capitale di Italia."


def test_non_question_has_no_lead():
    assert yes_no_lead("Sole", [rel("stella", "is_a")], "Cos'è il Sole?", EX) == ""


def test_focus_reads_the_question():
    assert "capital_of" in focus_predicates("Qual è la capitale della Francia?")
    assert "created" in focus_predicates("Chi ha scolpito il David?")
    assert "located_in" in focus_predicates("Dove si trova il Colosseo?")
    assert focus_predicates("Parlami di Roma.") == frozenset()


def _router_answer(relations, query="Qual è la capitale della Francia?", topic="Francia"):
    from core.cognitive_router import CognitiveRouter
    view = SimpleNamespace(
        exists=True, definition="", known_facts=[], relations=relations, derived_knowledge=[],
        code_examples=[], examples=[], reasonings=[], procedures=[], overall_confidence=0.5,
        consolidation=0.0, documents=[])
    router = CognitiveRouter.__new__(CognitiveRouter)
    router._kg = SimpleNamespace(find_node=lambda _t: object())
    router._semantic_memory = SimpleNamespace(get=lambda _t: view)
    router._candidate_store = None
    return router._graph_concept_answer(topic, query)[0]


def test_router_answer_states_the_predicate():
    text = _router_answer([rel("Parigi", "capital_of", "in")])
    # Said once, by the lead, from the end the question asks about.
    assert text.startswith("Parigi è la capitale di Francia.")
    assert "ha come capitale" not in text
    assert GENERIC_PHRASE not in text


def test_router_still_declares_generated_relations():
    text = _router_answer([rel("Roma", "capital_of", "in", "generated")])
    assert "ha come capitale" not in text
    assert "non verificata" in text and "Roma" in text


def test_router_leads_a_yes_no_answer():
    text = _router_answer([rel("Sole", "is_a", "in")], "Il Sole è una stella?", "stella")
    assert text.startswith("Sì: Sole è stella.")


def test_semantic_memory_publishes_the_edge_direction():
    import core.semantic_memory as sm
    source = open(sm.__file__, encoding="utf-8").read()
    assert '"direction": "out" if e.source_id == node.id else "in"' in source


def test_verbalises_relation_rejects_the_generic_phrase():
    assert verbalises_relation("Francia ha come capitale Parigi, Roma.", "capital_of", "in", "Roma")
    assert not verbalises_relation("Sole è in relazione con stella.", "is_a", "out", "stella")
    assert verbalises_relation("Inoltre Sole è stella.", "is_a", "out", "stella")


def test_module_loads_no_model_or_io():
    import core.relation_verbalizer as mod
    tree = ast.parse(open(mod.__file__, encoding="utf-8").read())
    imports = {n.names[0].name if isinstance(n, ast.Import) else n.module
               for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))}
    # The extractor (rules only, no model) re-reads an edge's own sentence.
    assert imports == {"__future__", "functools", "re", "typing", "core.knowledge_extraction"}


@pytest.mark.parametrize("seed", ["0", "1", "42", "7", "123", "987654"])
def test_deterministic_across_hash_seeds(seed):
    code = (
        "from core.relation_verbalizer import relations_sentence as r\n"
        "x=[{'target':t,'relation_type':p,'direction':d} for t,p,d in "
        "[('Corsica','part_of','in'),('Parigi','capital_of','in'),('Roma','capital_of','in')]]\n"
        "print(r('Francia',x,'Qual è la capitale della Francia?'))"
    )
    out = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True,
        env={**os.environ, "PYTHONHASHSEED": seed})
    assert out.stdout.strip() == (
        "Inoltre Francia ha come capitale Parigi, Roma, e comprende Corsica.")
