"""Deduction from premises written in the question itself.

Measured on the live server 2026-12-17: "se tutti gli uomini sono mortali e
Socrate è un uomo, Socrate è mortale?" and "se piove la strada è bagnata.
piove. la strada è bagnata?" answered "Non lo so": the premises were in the
question but only the graph was consulted. The answer follows from the stated
premises alone, so nothing is taken from or written to the graph; when the
premises do not decide the question it says so, and a question it cannot parse
is left to the normal path.
"""
import pytest

from core.cognitive_query_router import CognitiveQueryRouter, QueryCategory
from core.premise_reasoning import NOT_DECIDED, premise_answer


@pytest.mark.parametrize("question", [
    "se tutti gli uomini sono mortali e Socrate è un uomo, Socrate è mortale?",
    "Tutti gli uomini sono mortali. Socrate è un uomo. Socrate è mortale?",
    "Ogni uomo è mortale. Socrate è un uomo. Socrate è mortale?",
])
def test_syllogism_from_stated_premises(question):
    answer = premise_answer(question)
    assert answer.startswith("Sì")
    assert "Socrate" in answer and "mortal" in answer


def test_chain_of_three_premises():
    answer = premise_answer(
        "Il quadrato è un rettangolo. Ogni rettangolo è un parallelogramma. "
        "Ogni parallelogramma è un poligono. Il quadrato è un poligono?")
    assert answer.startswith("Sì")


def test_stated_disjointness_gives_no():
    answer = premise_answer(
        "Il salmone è un pesce. Nessun pesce è un mammifero. Il salmone è un mammifero?")
    assert answer.startswith("No")


def test_inherited_possession():
    answer = premise_answer("Ogni uomo ha due gambe. Socrate è un uomo. Socrate ha due gambe?")
    assert answer.startswith("Sì")


def test_affirming_the_consequent_does_not_follow():
    answer = premise_answer("Ogni gatto è un animale. Fido è un animale. Fido è un gatto?")
    assert answer.startswith(NOT_DECIDED)


@pytest.mark.parametrize("question", [
    "se piove la strada è bagnata. piove. la strada è bagnata?",
    "Se piove, la strada è bagnata. Piove. La strada è bagnata?",
    "Se piove allora la strada è bagnata. Piove. La strada è bagnata?",
])
def test_modus_ponens(question):
    answer = premise_answer(question)
    assert answer.startswith("Sì")
    assert "modus ponens" in answer


def test_modus_tollens():
    answer = premise_answer("Se piove, la strada è bagnata. La strada non è bagnata. Piove?")
    assert answer.startswith("No")
    assert "modus tollens" in answer


def test_chained_conditionals():
    answer = premise_answer(
        "Se piove, la strada è bagnata. Se la strada è bagnata, le auto scivolano. "
        "Piove. Le auto scivolano?")
    assert answer.startswith("Sì")


def test_denying_the_antecedent_does_not_follow():
    answer = premise_answer("Se piove, la strada è bagnata. Non piove. La strada è bagnata?")
    assert answer.startswith(NOT_DECIDED)


def test_contradictory_premises_are_declared():
    answer = premise_answer("Se piove, la strada è bagnata. Piove. La strada non è bagnata. "
                            "La strada è bagnata?")
    assert "contraddizione" in answer


@pytest.mark.parametrize("question", [
    "Socrate è mortale?",
    "cos'è il Python?",
    "Se piove, la strada è bagnata?",
    "Ho letto un libro. Il libro era lungo?",
    "Mi piace la pizza. Ti piace?",
    "Tutti gli uomini sono mortali.",
])
def test_no_premises_or_not_understood_is_left_alone(question):
    assert premise_answer(question) == ""


def test_router_answers_it_without_the_graph():
    route = CognitiveQueryRouter().route(
        "Tutti gli uomini sono mortali. Socrate è un uomo. Socrate è mortale?")
    assert route.category == QueryCategory.COMPUTATIONAL
    assert route.answer.startswith("Sì")


def test_contradictory_class_premises_are_declared():
    answer = premise_answer("Il delfino è un pesce. Il delfino è un cetaceo. "
                            "Nessun cetaceo è un pesce. Il delfino è un pesce?")
    assert answer.startswith("Le premesse sono in contraddizione")
