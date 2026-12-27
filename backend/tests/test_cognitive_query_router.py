"""Cognitive Query Router — test.

Verifica che:
  1. Le Computational Query (calcoli, conversioni) vengono classificate e
     risolte dal Calculator SENZA passare dal Knowledge Layer: nessuna
     confidence epistemica, nessuna Knowledge Explanation, nessuna ricerca
     nel Knowledge Graph (knowledge_required=False).
  2. "5*9" e "quanto fa 5 per 9" producono "5*9 = 45" (bug "Non possiedo
     ancora conoscenza consolidata su 5*9" eliminato).
  3. Conversioni di unità e temperatura funzionano correttamente.
  4. Knowledge/Reasoning/Transformation/Action vengono classificate nelle
     categorie corrette con handler coerenti.
  5. L'output diagnostico espone Input, Classification, Handler, Knowledge
     Required e Confidence.
  6. L'esecuzione è sicura: espressioni non aritmetiche o non definibili
     vengono rifiutate senza crash.
"""
from __future__ import annotations

import pytest

from core.cognitive_query_router import (
    CognitiveQueryRoute,
    CognitiveQueryRouter,
    QueryCategory,
    _safe_eval,
)


@pytest.fixture()
def router() -> CognitiveQueryRouter:
    return CognitiveQueryRouter()


# ── Computational Query: aritmetica ──────────────────────────────────────


@pytest.mark.parametrize("question,expected", [
    ("5*9", "5*9 = 45"),
    ("quanto fa 5 per 9", "5*9 = 45"),
    ("12 + 7", "12+7 = 19"),
    ("20/4", "20/4 = 5"),
    ("quanto fa 153 diviso 3", "153/3 = 51"),
    ("153 diviso per 3", "153/3 = 51"),
    ("quanto fa 5/2", "5/2 = 2.5"),
    ("5^2", "5**2 = 25"),
    ("5**2", "5**2 = 25"),
    ("2 x 3", "2*3 = 6"),
    ("quanto fa 100 / 4", "100/4 = 25"),
])
def test_arithmetic_computational(router, question, expected):
    route = router.route(question)
    assert route.category == QueryCategory.COMPUTATIONAL
    assert route.knowledge_required is False
    assert route.handler == "Calculator"
    assert route.confidence == 1.0
    assert route.answer == expected


def test_arithmetic_does_not_touch_knowledge(router):
    route = router.route("5*9")
    assert route.knowledge_required is False
    assert route.category == QueryCategory.COMPUTATIONAL
    assert route.matched_pattern == "arithmetic_expression"


@pytest.mark.parametrize("question", [
    "quanto fa 10%2",
    "7-3",
    "-5+8",
    "2.5*4",
])
def test_more_arithmetic_computational(router, question):
    route = router.route(question)
    assert route.category == QueryCategory.COMPUTATIONAL
    assert route.answer


def test_division_by_zero_is_graceful(router):
    route = router.route("quanto fa 1/0")
    assert route.category == QueryCategory.COMPUTATIONAL
    assert "non esprimibile" in route.answer.lower()


# ── Computational Query: conversioni ─────────────────────────────────────


@pytest.mark.parametrize("question,expected_fragment", [
    ("converti 5 km in miglia", "3.10686"),
    ("10 km to miles", "6.21371"),
    ("converti 20 celsius in fahrenheit", "68"),
    ("converti 68 fahrenheit in c", "20"),
    ("3 kg in libbre", "6.61387"),
    ("converti 100 cm in m", "1"),
    ("2 ore in minuti", "120"),
])
def test_conversions_computational(router, question, expected_fragment):
    route = router.route(question)
    assert route.category == QueryCategory.COMPUTATIONAL
    assert route.knowledge_required is False
    assert route.matched_pattern == "unit_conversion"
    assert expected_fragment in route.answer


def test_conversion_not_partial_match(router):
    route = router.route("converti 5 km in miglia")
    assert route.category == QueryCategory.COMPUTATIONAL
    assert route.answer == "5 km = 3.10686 miglia"


# ── Altre categorie ──────────────────────────────────────────────────────


@pytest.mark.parametrize("question", [
    "cos'è Python?",
    "che cos'è un linguaggio di programmazione",
    "chi è Leonardo da Vinci?",
    "qual è la capitale della Francia",
])
def test_knowledge_query(router, question):
    route = router.route(question)
    assert route.category == QueryCategory.KNOWLEDGE
    assert route.knowledge_required is True
    assert route.handler == "KnowledgeLayer"


@pytest.mark.parametrize("question", [
    "perché il cielo è blu?",
    "quali conseguenze ha il riscaldamento globale",
    "cosa succede se scaldo l'acqua",
])
def test_reasoning_query(router, question):
    route = router.route(question)
    assert route.category == QueryCategory.REASONING
    assert route.knowledge_required is False
    assert route.handler == "ReasoningEngine"


@pytest.mark.parametrize("question", [
    "traduci ciao in inglese",
    "riassumi questo testo",
    "riscrivi questo paragrafo",
])
def test_transformation_query(router, question):
    route = router.route(question)
    assert route.category == QueryCategory.TRANSFORMATION
    assert route.knowledge_required is False
    assert route.handler == "LanguageProcessing"


@pytest.mark.parametrize("question", [
    "crea un file di prova",
    "modifica configurazione",
    "esegui comando",
])
def test_action_query(router, question):
    route = router.route(question)
    assert route.category == QueryCategory.ACTION
    assert route.knowledge_required is False
    assert route.handler == "ExecutionLayer"


def test_default_is_knowledge(router):
    route = router.route("buongiorno")
    assert route.category == QueryCategory.KNOWLEDGE
    assert route.knowledge_required is True


def test_non_computational_has_no_answer(router):
    route = router.route("cos'è Python?")
    assert route.category == QueryCategory.KNOWLEDGE
    assert route.answer == ""


# ── Output diagnostico ───────────────────────────────────────────────────


def test_route_dict_exposes_diagnostic_fields(router):
    route = router.route("5*9")
    d = route.to_dict()
    assert d["query"] == "5*9"
    assert d["classification"] == "Computational Query"
    assert d["handler"] == "Calculator"
    assert d["knowledge_required"] is False
    assert d["confidence"] == 1.0
    assert d["answer"] == "5*9 = 45"


def test_diagnostic_contains_required_labels(router):
    route = router.route("5*9")
    diag = router.diagnostic(route)
    for label in ("Input", "Classification", "Handler", "Knowledge Required", "Confidence"):
        assert label in diag
    assert "Computational Query" in diag
    assert "Calculator" in diag
    assert "100%" in diag


# ── Sicurezza dell'esecuzione ────────────────────────────────────────────


def test_safe_eval_basic():
    assert _safe_eval("3*4") == 12.0
    assert _safe_eval("2**10") == 1024.0
    assert _safe_eval("10-3") == 7.0


@pytest.mark.parametrize("expr", [
    "__import__('os')",
    "5 + __import__('os').system('echo hi')",
    "open('/etc/passwd')",
    "lambda: 1",
])
def test_safe_eval_rejects_code_injection(expr):
    with pytest.raises(ValueError):
        _safe_eval(expr)


def test_unsafe_input_never_evaluates_in_router(router):
    route = router.route("quanto fa 5 + __import__('os').system('echo pwned')")
    assert "pwned" not in route.answer
    assert "5+__import__" not in route.answer
    assert route.category == QueryCategory.COMPUTATIONAL
    assert route.answer.startswith("Nessuna operazione aritmetica riconosciuta.")


def test_python_syntax_never_executed_via_regex(router):
    # Parentheses are evaluated by the safe AST walker (was cut at "(", giving 8).
    route = router.route("5 + 3 * (2+1)")
    assert route.answer == "5+3*(2+1) = 14"


# ── Dataclass ────────────────────────────────────────────────────────────


def test_route_dataclass_defaults():
    route = CognitiveQueryRoute(
        query="x",
        category=QueryCategory.KNOWLEDGE,
        handler="KnowledgeLayer",
        knowledge_required=True,
        confidence=0.9,
    )
    assert route.matched_pattern == ""
    assert route.answer == ""
    assert route.reason == ""
