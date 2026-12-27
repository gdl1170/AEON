"""Residual defects 2026-12-13 — deterministic probability and domain routing.

Two defects observed on the ULTIMATE INTELLIGENCE CHALLENGE probes and fixed
here at their own level (the knowledge pipeline is not touched):

T3 — a Bayesian word problem ("prevalenza 1%, sensibilità 95%, falsi positivi
5%") reached the knowledge pipeline and produced an honest abstention even
though every input needed for the answer was in the question. A relevance
threshold must not replace a computation: with all three parameters stated,
the Cognitive Query Router must answer on the deterministic path.

T14 — "Progetta una startup AI ... mercato, architettura ..." was classified
as ``astronomy`` because domain keywords were matched as raw substrings and
"star" occurs inside "startup". Domain keywords must match whole words.
"""
from __future__ import annotations

import pytest

from core.cognitive_query_router import CognitiveQueryRouter, QueryCategory
from core.relevance.domain_alignment import DomainAlignment

BAYES_T3 = (
    "Un test di sicurezza ha prevalenza 1%, sensibilità 95% e falsi positivi 5%. "
    "Calcola la probabilità che esista davvero una minaccia dopo un allarme "
    "positivo."
)
BAYES_PRIOR_10 = (
    "Un test di sicurezza ha prevalenza 10%, sensibilità 95% e falsi positivi 5%. "
    "Qual è la probabilità che la minaccia esista davvero dopo un allarme positivo?"
)
BAYES_FP_1 = (
    "Un test di sicurezza ha prevalenza 1%, sensibilità 95% e falsi positivi 1%. "
    "Qual è la probabilità reale di minaccia dopo un allarme positivo?"
)


@pytest.fixture()
def router() -> CognitiveQueryRouter:
    return CognitiveQueryRouter()


# ── T3: Bayesian posterior, deterministic path ────────────────────────────


def test_bayes_1_percent_prior_yields_16_10(router):
    route = router.route(BAYES_T3)
    assert route.category == QueryCategory.COMPUTATIONAL
    assert route.knowledge_required is False
    assert route.matched_pattern == "probability:bayes"
    assert "16.10%" in route.answer


def test_bayes_10_percent_prior_yields_67_86(router):
    route = router.route(BAYES_PRIOR_10)
    assert route.category == QueryCategory.COMPUTATIONAL
    assert "67.86%" in route.answer


def test_bayes_1_percent_false_positive_yields_48_97(router):
    route = router.route(BAYES_FP_1)
    assert route.category == QueryCategory.COMPUTATIONAL
    assert "48.97%" in route.answer


def test_bayes_answer_shows_the_formula_not_only_the_number(router):
    answer = router.route(BAYES_T3).answer
    assert "P(H|+)" in answer
    assert "0.0095" in answer and "0.0590" in answer


def test_incomplete_probability_problem_is_not_fabricated(router):
    # No false-positive rate: the posterior cannot be computed, and a missing
    # input must not be invented. The router leaves the answer empty.
    route = router.route(
        "Un test ha prevalenza 1% e sensibilità 95%. "
        "Qual è la probabilità che la minaccia esista?"
    )
    assert route.category != QueryCategory.COMPUTATIONAL
    assert route.answer == ""


# ── T14: domain keywords match whole words ───────────────────────────────


def test_startup_plan_is_not_astronomy():
    domain, _score = DomainAlignment().classify(
        "Progetta una startup AI con 100.000 euro in sei mesi: mercato, "
        "architettura, piano finanziario, rischi e criteri di stop."
    )
    assert domain != "astronomy"


def test_bare_startup_is_not_astronomy():
    domain, _score = DomainAlignment().classify("startup")
    assert domain != "astronomy"


def test_whole_word_star_is_still_astronomy():
    domain, _score = DomainAlignment().classify(
        "quale pianeta è più vicino al sole e quale stella è la più luminosa?"
    )
    assert domain == "astronomy"


def test_get_domains_ignores_substring_hits():
    assert "astronomy" not in DomainAlignment().get_domains("startup software")
