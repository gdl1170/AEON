"""Maths requests return the right value or are left to the normal path.

Measured on the live server 2026-12-17: "(3+4)*2" answered 7, "3,5 per 2"
answered 10, "7 meno 12" and "2 alla 10" were not recognised, "97 è un numero
primo?" was answered about the KG node "Numero" and the greatest common divisor
about a person called "Massimo Baldi". These are deterministic computations:
the router answers them, and anything it does not recognise goes on unchanged.
"""
import pytest

from core.cognitive_query_router import CognitiveQueryRouter, QueryCategory


@pytest.fixture(scope="module")
def router():
    return CognitiveQueryRouter()


@pytest.mark.parametrize("question, expected", [
    ("quanto fa (3+4)*2?", "(3+4)*2 = 14"),
    ("5 + 3 * (2+1)", "5+3*(2+1) = 14"),
    ("quanto fa 3,5 per 2?", "3.5*2 = 7"),
    ("quanto fa 7 meno 12?", "7-12 = -5"),
    ("quanto fa 4 più 5?", "4+5 = 9"),
    ("quanto fa 10 fratto 4?", "10/4 = 2.5"),
    ("quanto fa 2 alla 10?", "2**10 = 1024"),
    ("quanto fa 3 elevato alla 4?", "3**4 = 81"),
    ("quanto fa 9 al quadrato?", "9**2 = 81"),
    ("quanto fa 2 al cubo?", "2**3 = 8"),
    ("calcola 12 + 8 * 3", "12+8*3 = 36"),
    ("quanto fa 17 diviso 4?", "17/4 = 4.25"),
])
def test_arithmetic_value(router, question, expected):
    route = router.route(question)
    assert route.category == QueryCategory.COMPUTATIONAL
    assert route.answer == expected


@pytest.mark.parametrize("question, value", [
    ("quanto è il 15% di 200?", "30"),
    ("calcola il 12,5% di 80", "10"),
    ("quanto fa un terzo di 90?", "30"),
    ("quanto fa la metà di 90?", "45"),
    ("quanto fanno due terzi di 90?", "60"),
    ("tre quarti di 200?", "150"),
    ("qual è la radice quadrata di 144?", "12"),
    ("radice quadrata di 2", "1.41421"),
    ("qual è la radice cubica di 27?", "3"),
    ("qual è il fattoriale di 5?", "120"),
    ("quanto fa 6!?", "720"),
    ("qual è il massimo comune divisore di 12 e 18?", "6"),
    ("mcd tra 84 e 36", "12"),
    ("qual è il minimo comune multiplo di 4 e 6?", "12"),
    ("risolvi 2x + 3 = 7", "x = 2"),
    ("risolvi 3x - 5 = x + 9", "x = 7"),
    ("risolvi x/2 = 5", "x = 10"),
])
def test_math_function_value(router, question, value):
    route = router.route(question)
    assert route.category == QueryCategory.COMPUTATIONAL
    assert value in route.answer
    assert "Nessuna operazione" not in route.answer


@pytest.mark.parametrize("question, verdict, detail", [
    ("97 è un numero primo?", "Sì", "97"),
    ("il numero 91 è primo?", "No", "7 × 13"),
    ("è 2 un numero primo?", "Sì", "2"),
    ("1 è un numero primo?", "No", "1"),
])
def test_primality(router, question, verdict, detail):
    route = router.route(question)
    assert route.category == QueryCategory.COMPUTATIONAL
    assert route.answer.startswith(verdict)
    assert detail in route.answer


@pytest.mark.parametrize("question", [
    "radice quadrata di -4",
    "qual è il fattoriale di 500?",
    "risolvi x + 1 = x + 2",
])
def test_impossible_or_out_of_range_is_declared(router, question):
    route = router.route(question)
    assert route.category == QueryCategory.COMPUTATIONAL
    assert route.answer
    assert not any(ch.isdigit() for ch in route.answer.split(":")[-1][:1])


@pytest.mark.parametrize("question", [
    "cos'è un numero primo?",
    "Qual è la capitale della Francia?",
    "Il primo ministro è nato nel 1950?",
    "Chi ha scritto 1984?",
    "cos'è la radice quadrata?",
    "In che anno è stata scritta la Divina Commedia?",
])
def test_knowledge_questions_are_not_taken(router, question):
    assert router.route(question).category != QueryCategory.COMPUTATIONAL


def test_division_by_zero_is_still_declared(router):
    assert "non esprimibile" in router.route("quanto fa 5 diviso 0?").answer.lower()


def test_code_inside_parentheses_is_never_run(router):
    route = router.route("quanto fa (__import__('os').system('echo pwned'))")
    assert "pwned" not in route.answer
