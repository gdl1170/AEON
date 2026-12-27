"""A yes/no question is answered by deduction when the graph holds the chain.

Measured 2026-12-15 on an isolated node: with "Socrate è un uomo." and "Ogni uomo
è mortale." validated, "Perché Socrate è mortale?" got the two-step chain, but
"Socrate è mortale?" answered "Il grafo non contiene una relazione diretta". The
same for "Il quadrato è un poligono?". A syllogism the graph supports must be
stated, with every premise cited; an absent chain still never becomes a "no".
"""

from core.causal_chain import deduction_lead
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.knowledge_acquisition_engine import authorized_write
from core.relation_verbalizer import NOT_CONFIRMED_LEAD
from core.state_manager import get_state


def _graph(*triples, rules=True):
    kg = EnhancedKnowledgeGraph()
    with authorized_write("knowledge_acquisition_engine"):
        for index, (subject, predicate, obj, evidence) in enumerate(triples):
            source = kg.add_node(subject)
            target = kg.add_node(obj)
            kg.add_edge(source, target, predicate, confidence=0.6, source="file:logica.md",
                        evidence=[evidence],
                        rules=[f"validated:c{index}"] if rules else None)
    return kg


SOCRATES = (
    ("Socrate", "is_a", "uomo", "Socrate è un uomo."),
    ("uomo", "is_a", "mortale", "Ogni uomo è mortale."),
)
SHAPES = (
    ("quadrato", "is_a", "rettangolo", "Il quadrato è un rettangolo."),
    ("rettangolo", "is_a", "parallelogramma", "Il rettangolo è un parallelogramma."),
    ("parallelogramma", "is_a", "poligono", "Il parallelogramma è un poligono."),
)


def test_a_syllogism_is_stated_with_its_premises():
    lead = deduction_lead("Socrate è mortale?", _graph(*SOCRATES))
    assert lead.startswith("Sì, per deduzione: Socrate è uomo, e uomo è mortale.")
    assert "«Socrate è un uomo.»" in lead
    assert "«Ogni uomo è mortale.»" in lead


def test_the_chain_may_have_more_than_two_steps():
    lead = deduction_lead("Il quadrato è un poligono?", _graph(*SHAPES))
    assert lead.startswith(
        "Sì, per deduzione: quadrato è rettangolo, e rettangolo è parallelogramma, "
        "e parallelogramma è poligono.")


def test_a_missing_chain_is_never_a_no():
    assert deduction_lead("Socrate è un poligono?", _graph(*SOCRATES, *SHAPES)) == ""
    assert deduction_lead("Il poligono è un quadrato?", _graph(*SHAPES)) == ""


def test_a_direct_edge_is_left_to_the_direct_answer():
    assert deduction_lead("Socrate è un uomo?", _graph(*SOCRATES)) == ""


def test_only_yes_no_questions_are_deduced():
    kg = _graph(*SOCRATES)
    assert deduction_lead("Perché Socrate è mortale?", kg) == ""
    assert deduction_lead("Cos'è Socrate?", kg) == ""
    assert deduction_lead("Socrate è mortale.", kg) == ""


def test_a_negated_question_is_not_deduced():
    # A negation lands inside the parsed subject or object, so no label matches.
    assert deduction_lead("Socrate non è mortale?", _graph(*SOCRATES)) == ""


def test_predicates_are_not_mixed_in_one_chain():
    kg = _graph(("Socrate", "is_a", "uomo", "Socrate è un uomo."),
                ("uomo", "part_of", "umanità", "L'uomo fa parte dell'umanità."))
    assert deduction_lead("Socrate è umanità?", kg) == ""
    assert deduction_lead("Socrate fa parte dell'umanità?", kg) == ""


def test_part_of_chains_through_part_of():
    kg = _graph(
        ("geometria euclidea", "part_of", "geometria",
         "La geometria euclidea fa parte della geometria."),
        ("geometria", "part_of", "matematica", "La geometria fa parte della matematica."),
    )
    lead = deduction_lead("La geometria euclidea fa parte della matematica?", kg)
    assert lead.startswith(
        "Sì, per deduzione: geometria euclidea fa parte di geometria, "
        "e geometria fa parte di matematica.")


def test_unmarked_edges_never_join_a_deduction():
    assert deduction_lead("Socrate è mortale?", _graph(*SOCRATES, rules=False)) == ""


def test_the_router_answers_the_syllogism():
    sm = get_state()
    kg = sm.knowledge_graph
    with authorized_write("knowledge_acquisition_engine"):
        for index, (subject, predicate, obj, evidence) in enumerate(SOCRATES):
            kg.add_edge(kg.add_node(subject), kg.add_node(obj), predicate, confidence=0.6,
                        source="file:logica.md", evidence=[evidence],
                        rules=[f"validated:polar{index}"])
    query = "Socrate è mortale?"
    result = sm.cognitive_router.process(query=query, embedding=sm.engine.embed_text(query))
    answer = result.get("answer") or ""
    assert "Sì, per deduzione: Socrate è uomo, e uomo è mortale." in answer
    assert NOT_CONFIRMED_LEAD not in answer


def test_a_narrower_concept_is_not_the_asked_one():
    # A starfish is not a star: the label must name exactly the asked concept.
    kg = _graph(("Asterias", "is_a", "echinoderma", "Asterias è un echinoderma."),
                ("echinoderma", "is_a", "stella marina", "L'echinoderma è una stella marina."))
    assert deduction_lead("Asterias è una stella?", kg) == ""
