"""Second-degree equations, proportions and areas are computed (2026-12-25).

Only with ``AEON_CAREFUL_ANSWERS``. A question that only looks like a calculation
is left to knowledge, and what cannot be computed is declared as before.
"""
import subprocess
import sys
from pathlib import Path

import pytest

from core.cognitive_query_router import CognitiveQueryRouter, QueryCategory

NOT_COMPUTED = "Nessuna operazione aritmetica riconosciuta. Non lo so calcolare."


@pytest.fixture
def ask(monkeypatch):
    monkeypatch.setenv("AEON_CAREFUL_ANSWERS", "1")
    return CognitiveQueryRouter().route


@pytest.mark.parametrize("question,answer", [
    ("risolvi x^2 - 5x + 6 = 0", "Δ = b² − 4ac = 1. Due soluzioni: x = 2 e x = 3."),
    ("x² = 9", "Δ = b² − 4ac = 36. Due soluzioni: x = -3 e x = 3."),
    ("Quali sono le soluzioni dell'equazione 2x^2 - 4x - 6 = 0?", "Δ = b² − 4ac = 64. Due soluzioni: x = -1 e x = 3."),
    ("risolvi l'equazione x^2 = 2", "Δ = b² − 4ac = 8. Due soluzioni: x ≈ -1.41421 e x ≈ 1.41421."),
    ("risolvi x(x - 1) = 6", "Δ = b² − 4ac = 25. Due soluzioni: x = -2 e x = 3."),
    ("risolvi x^2 - 2x + 1 = 0", "Δ = b² − 4ac = 0. Una soluzione doppia: x = 1."),
    ("risolvi x^2 + 1 = 0", "Δ = b² − 4ac = -4: nessuna soluzione nei numeri reali."),
    ("risolvi x^2 - 1000000x + 1 = 0", "Δ = b² − 4ac = 999999999996. Due soluzioni: x ≈ 1e-06 e x ≈ 1e+06."),
    ("quanto vale x se 2x + 3 = 7?", "x = 2"),
])
def test_equations(ask, question, answer):
    route = ask(question)
    assert (route.category, route.answer) == (QueryCategory.COMPUTATIONAL, answer)


@pytest.mark.parametrize("question,answer", [
    ("3 : 4 = x : 8", "x = 6 (3 × 8 / 4)."),
    ("risolvi la proporzione 3:4 = 6:x", "x = 8 (4 × 6 / 3)."),
    ("x : 5 = 7 : 2, quanto vale x?", "x = 17.5 (5 × 7 / 2)."),
    ("3 sta a 4 come 6 sta a x", "x = 8 (4 × 6 / 3)."),
    ("2 : 3 = x : 7", "x ≈ 4.66667 (2 × 7 / 3)."),
    ("3 : 0 = x : 8", "La proporzione non ha soluzione: un termine dopo «:» non può essere zero."),
    ("0 : 4 = 3 : x", "La proporzione non ha soluzione."),
    ("se 3 mele costano 6 euro, quanto costano 5?", "In proporzione, 5 mele costano 10 euro (6 × 5 / 3)."),
    ("Se 3 mele costano 6 euro, quanto costa una mela?", "In proporzione, 1 mela costa 2 euro (6 × 1 / 3)."),
    ("2 kg di pane costano 5 euro. Quanto costano 3 kg di pane?", "In proporzione, 3 kg di pane costano 7.5 euro (5 × 3 / 2)."),
])
def test_proportions(ask, question, answer):
    route = ask(question)
    assert (route.category, route.answer) == (QueryCategory.COMPUTATIONAL, answer)


@pytest.mark.parametrize("question,answer", [
    ("Qual è l'area di un quadrato di lato 3 cm?", "L'area del quadrato è 3 × 3 = 9 cm²."),
    ("calcola l'area del rettangolo con altezza 6 e base 4", "L'area del rettangolo è 4 × 6 = 24."),
    ("area di un rettangolo di 4 metri per 6 metri", "L'area del rettangolo è 4 × 6 = 24 m²."),
    ("quanto misura l'area di un triangolo di base 10 e altezza 5?", "L'area del triangolo è 10 × 5 / 2 = 25."),
    ("qual è l'area di un cerchio di raggio 5?", "L'area del cerchio è π × 5² ≈ 78.5398."),
    ("qual è l'area di un cerchio con diametro di 10 cm?", "L'area del cerchio è π × 5² ≈ 78.5398 cm²."),
    ("area del trapezio con basi 5 e 7 e altezza 4", "L'area del trapezio è (5 + 7) × 4 / 2 = 24."),
    ("area del trapezio con base maggiore 7, base minore 5 e altezza 4", "L'area del trapezio è (7 + 5) × 4 / 2 = 24."),
    ("area di un rombo con diagonali 6 e 8", "L'area del rombo è 6 × 8 / 2 = 24."),
    ("area di un parallelogramma di base 2,5 m e altezza 4 m", "L'area del parallelogramma è 2.5 × 4 = 10 m²."),
    ("qual è l'area di un rettangolo largo 3 e lungo 5?", "L'area del rettangolo è 3 × 5 = 15."),
    ("area di un quadrato di lato 0", "Una misura deve essere maggiore di zero."),
])
def test_areas(ask, question, answer):
    route = ask(question)
    assert (route.category, route.answer) == (QueryCategory.COMPUTATIONAL, answer)


@pytest.mark.parametrize("question", [
    "Cos'è un'equazione di secondo grado?",
    "Cos'è l'area di un cerchio?",
    "Qual è l'area di Roma?",
    "Qual è l'area del quadrato dipinto da Malevich nel 1915?",
    "Cosa significa il formato 16:9?",
    "La riunione delle 10:30 dura 2 ore?",
    "Cosa afferma la formula E = mc^2?",
    "Quanto costano 5 mele?",
    "3 mele costano 6 euro, quanto costano 5 pere?",
    "Se 4 operai finiscono in 6 giorni, quanto impiegano 8 operai?",
])
def test_what_only_looks_like_a_calculation(ask, question):
    route = ask(question)
    assert route.category != QueryCategory.COMPUTATIONAL and not route.answer


@pytest.mark.parametrize("question", [
    "risolvi x^3 = 8",
    "risolvi x^2 + y^2 = 1",
    "risolvi 1/x = 2",
    "calcola l'area di un rettangolo di base 2 m e altezza 50 cm",
    "calcola l'area di un cerchio di raggio 5 e lato 3",
    "calcola l'area di un triangolo di base 4",
])
def test_what_cannot_be_computed_is_declared(ask, question):
    assert ask(question).answer == NOT_COMPUTED


def test_without_the_switch_nothing_changes(monkeypatch):
    monkeypatch.delenv("AEON_CAREFUL_ANSWERS", raising=False)
    route = CognitiveQueryRouter().route
    assert route("risolvi x^2 - 5x + 6 = 0").answer == NOT_COMPUTED
    assert route("risolvi 2x + 3 = 7").answer == "x = 2"
    for question in ("3 : 4 = x : 8", "qual è l'area di un cerchio di raggio 5?", "se 3 mele costano 6 euro, quanto costano 5?"):
        assert not route(question).answer.startswith(("x =", "L'area", "In proporzione"))


@pytest.mark.parametrize("question", ["quanto fa 9^9^9?", "quanto fa (-8)^(0.5)?"])
def test_an_impossible_power_does_not_freeze_aeon(question):
    """9^9^9 has 370 million digits: AEON stopped answering anyone while it was computed."""
    code = f"from core.cognitive_query_router import CognitiveQueryRouter as R; print(R().route({question!r}).answer)"
    done = subprocess.run([sys.executable, "-c", code], cwd=Path(__file__).parents[1], capture_output=True, text=True, timeout=20)
    assert done.stdout.strip() == "Operazione non esprimibile in questo dominio.", done.stderr[-300:]


@pytest.mark.parametrize("question,answer", [
    ("quanto fa 2^10?", "2**10 = 1024"), ("quanto fa 2^-1?", "2**-1 = 0.5"), ("quanto fa 10^15?", "10**15 = 1e+15"),
    ("quanto fa (-2)^3?", "(-2)**3 = -8"), ("quanto fa 9^0.5?", "9**0.5 = 3"),
])
def test_powers_are_as_before(question, answer):
    assert CognitiveQueryRouter().route(question).answer == answer


@pytest.mark.parametrize("question", [
    "radice quadrata di " + "9" * 400,
    "qual è l'area di un cerchio di raggio " + "9" * 400 + "?",
    "se 3 mele costano " + "9" * 400 + " euro, quanto costano 5?",
    "quanto fa " + "+".join(["1"] * 3000) + "?",
], ids=["radice", "area", "proporzione", "somma"])
def test_numbers_beyond_measure_are_not_an_error(ask, question):
    assert "inf" not in ask(question).answer
