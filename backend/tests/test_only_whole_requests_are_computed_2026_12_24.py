"""A calculation answers the whole request or is not given (2026-12-24).

"risolvi x^2 - 5x + 6 = 0" was answered "2-5 = -3" with certainty 100%: the
calculator evaluated the first piece it recognised and ignored the rest.
"""
import pytest

from core.cognitive_query_router import CognitiveQueryRouter, QueryCategory
from core.cognitive_router import _is_a_loose_page

NOT_COMPUTED = "Nessuna operazione aritmetica riconosciuta. Non lo so calcolare."


@pytest.fixture(scope="module")
def router():
    return CognitiveQueryRouter()


@pytest.mark.parametrize("question", [
    "risolvi x^2 - 5x + 6 = 0",
    "x^2 - 5x + 6 = 0",
    "risolvi x^2 = 9",
    "risolvi 3x + 2y = 12",
    "semplifica 2x + 3x",
    "quanto fa x + 5 se x = 3?",
    "quanto fa 3 mele + 2 pere * 4 - 1?",
    "quanto fa 2+2 e poi 5 mele?",
])
def test_a_request_not_fully_understood_is_declared(router, question):
    route = router.route(question)
    assert route.category == QueryCategory.COMPUTATIONAL
    assert route.answer == NOT_COMPUTED


@pytest.mark.parametrize("question", [
    "2025-12-24",
    "24/12/2025",
    "cosa è successo il 24/12/2025?",
    "quanto è 3-4 volte la settimana?",
    "la partita è finita 3-1?",
    "cos'è lo standard 802-11?",
])
def test_dates_ranges_and_scores_are_not_subtractions(router, question):
    assert router.route(question).category != QueryCategory.COMPUTATIONAL


@pytest.mark.parametrize("question,answer", [
    ("quanto fa 7 - 5?", "7-5 = 2"),
    ("qual è il risultato di 12 + 8 * 3?", "12+8*3 = 36"),
    ("mi calcoli 4 + 5 per favore?", "4+5 = 9"),
    ("12 + 7 =", "12+7 = 19"),
    ("5 + 3 = ?", "5+3 = 8"),
    ("how much is 6 * 7?", "6*7 = 42"),
    ("2 + 3 fa?", "2+3 = 5"),
])
def test_whole_calculations_are_still_done(router, question, answer):
    assert router.route(question).answer == answer


@pytest.mark.parametrize("question", [
    "riassumi il libro sulle reti di calcolatori",
    "Puoi riassumere il capitolo 3?",
    "traduci ciao in inglese",
    "fammi un riassunto del libro",
])
def test_summaries_and_translations_are_declared_unavailable(router, question):
    route = router.route(question)
    assert route.category == QueryCategory.TRANSFORMATION
    assert "non" in route.answer and "riassum" in route.answer


def test_a_question_that_only_mentions_a_translation_is_still_looked_up(router):
    assert router.route("come si dice rete in inglese?").answer == ""


def test_a_page_with_the_words_but_not_the_topic_is_loose():
    page = ("**Conclusione principale:**\nLa fase di progetto viene effettuata a computer "
            "spento, ma solo con l'utilizzo del cervello umano. Questo si chiama pseudocodice.")
    assert _is_a_loose_page("come si chiama il cervello del computer?", page)


def test_a_page_about_the_topic_is_kept():
    page = "**Conclusione principale:**\nIl sistema solare è composto da otto pianeti."
    assert not _is_a_loose_page("quanti pianeti contiene il sistema solare?", page)
