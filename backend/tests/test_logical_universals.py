"""Universal statements are read, inherited, and give a proven "No".

Measured 2026-12-15 on an isolated node: "Ogni uomo ha due gambe" and "Nessun
pesce è un mammifero" produced no relation, so "Socrate ha due gambe?" and "Il
salmone è un mammifero?" could only answer that no direct relation exists. "L'uomo
ha due gambe" kept the elided article, so the fact sat on a node "L'uomo" that no
chain through "uomo" could reach.

A "No" is given only when the graph proves it (a disjointness reached through
extracted "is_a" edges); an absent edge is still never a "no".
"""
import pytest

from core.causal_chain import CONTRADICTION_LEAD, deduction_lead
from core.enhanced_knowledge_graph import RELATION_TAXONOMY, EnhancedKnowledgeGraph
from core.knowledge_acquisition_engine import authorized_write
from core.knowledge_extraction import extract_knowledge


def _triples(sentence):
    return [(r.subject, r.predicate, r.object)
            for r in extract_knowledge(sentence, source="file:test").relations]


def _graph(*triples):
    kg = EnhancedKnowledgeGraph()
    with authorized_write("knowledge_acquisition_engine"):
        for index, (subject, predicate, obj, evidence) in enumerate(triples):
            kg.add_edge(kg.add_node(subject), kg.add_node(obj), predicate,
                        confidence=0.6, source="file:logica.md", evidence=[evidence],
                        rules=[f"validated:u{index}"])
    return kg


# ── extraction ────────────────────────────────────────────────────────────

@pytest.mark.parametrize("sentence, expected", [
    ("Ogni uomo ha due gambe.", ("uomo", "has", "due gambe")),
    ("Tutti i triangoli hanno tre lati.", ("triangoli", "has", "tre lati")),
    ("Ciascun quadrato ha quattro lati.", ("quadrato", "has", "quattro lati")),
])
def test_universal_possession_is_read(sentence, expected):
    assert expected in _triples(sentence)


@pytest.mark.parametrize("sentence, expected", [
    ("Nessun pesce è un mammifero.", ("pesce", "disjoint_with", "mammifero")),
    ("Nessuna stella è un pianeta.", ("stella", "disjoint_with", "pianeta")),
    ("Nessun numero primo è un numero pari.", ("numero primo", "disjoint_with", "numero pari")),
])
def test_negative_universal_is_a_disjointness(sentence, expected):
    assert _triples(sentence) == [expected]


@pytest.mark.parametrize("sentence", [
    "Forse nessun pesce è un mammifero.",
    "Nessun pesce è un mammifero?",
    "Se nessun pesce è un mammifero, allora il salmone non lo è.",
])
def test_a_negative_universal_that_is_not_asserted_gives_nothing(sentence):
    assert not [t for t in _triples(sentence) if t[1] == "disjoint_with"]


def test_disjointness_is_in_the_relation_inventory():
    assert RELATION_TAXONOMY["disjoint_with"]["symmetric"] is True
    assert RELATION_TAXONOMY["disjoint_with"]["transitive"] is False


def test_elided_article_is_dropped_from_a_common_noun():
    assert ("uomo", "has", "due gambe") in _triples("L'uomo ha due gambe.")


def test_elided_article_of_a_proper_name_is_kept():
    labels = {label for t in _triples("L'Aquila ha un castello.") for label in (t[0], t[2])}
    assert "uomo" not in labels and not any(label == "Aquila" for label in labels)


# ── deduction ─────────────────────────────────────────────────────────────

SOCRATES = (
    ("Socrate", "is_a", "uomo", "Socrate è un uomo."),
    ("uomo", "has", "due gambe", "Ogni uomo ha due gambe."),
)
SALMON = (
    ("salmone", "is_a", "pesce", "Il salmone è un pesce."),
    ("pesce", "disjoint_with", "mammifero", "Nessun pesce è un mammifero."),
)


def test_a_property_is_inherited_through_is_a():
    lead = deduction_lead("Socrate ha due gambe?", _graph(*SOCRATES))
    assert lead.startswith("Sì, per deduzione: Socrate è uomo, e uomo ha due gambe.")
    assert "«Ogni uomo ha due gambe.»" in lead


def test_a_disjointness_proves_a_no():
    lead = deduction_lead("Il salmone è un mammifero?", _graph(*SALMON))
    assert lead.startswith("No, per deduzione: salmone è pesce, e nessun pesce è mammifero.")
    assert "«Nessun pesce è un mammifero.»" in lead


def test_disjointness_is_read_in_both_directions():
    kg = _graph(("balena", "is_a", "mammifero", "La balena è un mammifero."),
                ("pesce", "disjoint_with", "mammifero", "Nessun pesce è un mammifero."))
    assert deduction_lead("La balena è un pesce?", kg).startswith(
        "No, per deduzione: balena è mammifero, e nessun pesce è mammifero.")


def test_the_disjoint_class_may_be_reached_through_is_a():
    kg = _graph(("trota", "is_a", "pesce", "La trota è un pesce."),
                ("pesce", "disjoint_with", "mammifero", "Nessun pesce è un mammifero."),
                ("cane", "is_a", "mammifero", "Il cane è un mammifero."))
    assert deduction_lead("La trota è un cane?", kg).startswith("No, per deduzione:")


def test_contradictory_premises_are_declared_not_resolved():
    kg = _graph(*SALMON, ("salmone", "is_a", "mammifero", "Il salmone è un mammifero."))
    lead = deduction_lead("Il salmone è un mammifero?", kg)
    assert lead.startswith("Le premesse sono in contraddizione")


def test_no_disjointness_still_gives_no_answer():
    kg = _graph(("salmone", "is_a", "pesce", "Il salmone è un pesce."))
    assert deduction_lead("Il salmone è un mammifero?", kg) == ""


def test_a_direct_property_is_left_to_the_direct_answer():
    assert deduction_lead("L'uomo ha due gambe?", _graph(*SOCRATES)) == ""


# ── router ────────────────────────────────────────────────────────────────

def _ask(triples, query):
    from core.state_manager import get_state
    sm = get_state()
    with authorized_write("knowledge_acquisition_engine"):
        for index, (subject, predicate, obj, evidence) in enumerate(triples):
            sm.knowledge_graph.add_edge(
                sm.knowledge_graph.add_node(subject), sm.knowledge_graph.add_node(obj),
                predicate, confidence=0.6, source="file:logica.md", evidence=[evidence],
                rules=[f"validated:r{abs(hash(evidence)) % 10**8}"])
    result = sm.cognitive_router.process(query=query, embedding=sm.engine.embed_text(query))
    return result.get("answer") or ""


def test_the_router_answers_a_proven_no():
    answer = _ask((("trota", "is_a", "pesce", "La trota è un pesce."),
                   ("pesce", "disjoint_with", "mammifero", "Nessun pesce è un mammifero.")),
                  "La trota è un mammifero?")
    assert "No, per deduzione: trota è pesce, e nessun pesce è mammifero." in answer


def test_the_router_declares_a_contradiction_over_a_direct_yes():
    answer = _ask((("delfino", "is_a", "pesce", "Il delfino è un pesce."),
                   ("delfino", "is_a", "cetaceo", "Il delfino è un cetaceo."),
                   ("cetaceo", "disjoint_with", "pesce", "Nessun cetaceo è un pesce.")),
                  "Il delfino è un pesce?")
    assert CONTRADICTION_LEAD in answer
    assert "Sì: delfino è pesce" not in answer
