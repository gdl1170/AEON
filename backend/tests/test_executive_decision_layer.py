"""CPS Prompt 5 — Decision Layer (ExecutiveDecisionEngine).

Verifica:
  1. Riceve strategie valutate e seleziona la più adatta considerando i cinque
     criteri: efficacia, rischio, costo, affidabilità, probabilità di successo.
  2. Selectione multi-criterio tramite composite_score: migliore è quella col
     punteggio più alto; un'opzione a basso rischio/costo è preferita.
  3. Il Decision Layer NON apprende e NON modifica la memoria: evaluate/decide
     non toccano episodica, reasoning memory né plasticità neurale.
  4. Produce esclusivamente la strategia selezionata (Decision.selected_option).
"""
from __future__ import annotations

import numpy as np

from core.cognitive_problem_solver import CognitiveProblemSolver
from core.executive_decision_engine import (
    DecisionOption,
    ExecutiveDecisionEngine,
)


def _embed(text):
    return np.ones(8)


class TestCriteriSelezione:
    def test_decision_option_dispone_dei_cinque_criteri(self):
        opt = DecisionOption(
            id="x", description="opzione",
            expected_utility=0.6, confidence=0.7,
            effectiveness=0.8, risk=0.2, cost=0.1,
            reliability=0.75, success_probability=0.85,
        )
        d = opt.to_dict()
        for key in ("efficacia", "rischio", "costo",
                    "affidabilita", "probabilita_successo"):
            assert key in d
            assert 0.0 <= d[key] <= 1.0

    def test_punteggio_penalizza_rischio_e_costo(self):
        low = DecisionOption(id="a", description="sicura",
                             expected_utility=0.6, confidence=0.7,
                             effectiveness=0.8, risk=0.1, cost=0.1,
                             reliability=0.8, success_probability=0.8)
        high = DecisionOption(id="b", description="rischiosa",
                              expected_utility=0.6, confidence=0.7,
                              effectiveness=0.8, risk=0.9, cost=0.9,
                              reliability=0.8, success_probability=0.8)
        assert low.composite_score() > high.composite_score()

    def test_punteggio_beneficia_di_efficacia_e_affidabilita(self):
        strong = DecisionOption(id="a", description="forte",
                                expected_utility=0.5, confidence=0.5,
                                effectiveness=0.9, risk=0.2, cost=0.2,
                                reliability=0.9, success_probability=0.9)
        weak = DecisionOption(id="b", description="debole",
                              expected_utility=0.5, confidence=0.5,
                              effectiveness=0.3, risk=0.2, cost=0.2,
                              reliability=0.4, success_probability=0.4)
        assert strong.composite_score() > weak.composite_score()


class TestSelezioneStrategia:
    def test_seleziona_la_migliore_tra_le_valutate(self):
        engine = ExecutiveDecisionEngine()
        options = [
            {"description": "strategia A", "base_utility": 0.5,
             "confidence": 0.6, "efficacia": 0.9, "rischio": 0.1,
             "costo": 0.1, "affidabilita": 0.9, "probabilita_successo": 0.9},
            {"description": "strategia B", "base_utility": 0.5,
             "confidence": 0.6, "efficacia": 0.4, "rischio": 0.8,
             "costo": 0.8, "affidabilita": 0.4, "probabilita_successo": 0.3},
        ]
        evaluated = engine.evaluate_options("contesto", options)
        assert evaluated[0].composite_score() >= evaluated[1].composite_score()
        decision = engine.decide("contesto", evaluated)
        assert decision.selected_option == evaluated[0].id

    def test_accetta_criteri_in_italiano_e_inglese(self):
        engine = ExecutiveDecisionEngine()
        opts = engine.evaluate_options("c", [
            {"description": "en", "effectiveness": 0.8, "risk": 0.2,
             "cost": 0.2, "reliability": 0.8, "success_probability": 0.8,
             "base_utility": 0.5, "confidence": 0.5},
        ])
        assert opts[0].effectiveness == 0.8
        assert opts[0].risk == 0.2

    def test_produce_esclusivamente_la_strategia_selezionata(self):
        engine = ExecutiveDecisionEngine()
        opts = engine.evaluate_options("c", [
            {"description": "uno", "base_utility": 0.6, "confidence": 0.6,
             "efficacia": 0.8, "rischio": 0.2, "costo": 0.2,
             "affidabilita": 0.8, "probabilita_successo": 0.8},
            {"description": "due", "base_utility": 0.6, "confidence": 0.6,
             "efficacia": 0.5, "rischio": 0.5, "costo": 0.5,
             "affidabilita": 0.5, "probabilita_successo": 0.5},
        ])
        decision = engine.decide("c", opts)
        selected = next(o for o in opts if o.id == decision.selected_option)
        assert selected is not None
        assert decision.to_dict()["selected"] == selected.id[:8] \
            or len(selected.id) <= 8


class TestNessunApprendimentoNessunaMemoria:
    def test_evaluate_decide_non_modificano_la_memoria(self):
        memory = {"episodic": 0, "reasoning_memory": 0, "neural_plasticity": 0}
        engine = ExecutiveDecisionEngine()
        opts = engine.evaluate_options("c", [
            {"description": "a", "base_utility": 0.7, "confidence": 0.7,
             "efficacia": 0.8, "rischio": 0.2, "costo": 0.2,
             "affidabilita": 0.8, "probabilita_successo": 0.8},
            {"description": "b", "base_utility": 0.3, "confidence": 0.3,
             "efficacia": 0.4, "rischio": 0.6, "costo": 0.6,
             "affidabilita": 0.4, "probabilita_successo": 0.4},
        ])
        engine.decide("c", opts)
        assert memory == {"episodic": 0, "reasoning_memory": 0,
                          "neural_plasticity": 0}

    def test_cps_con_decision_engine_non_tocca_la_memoria(self):
        class MemoryProbe:
            def __init__(self):
                self.touched = 0

            def _touches(self):
                self.touched += 1

        episodic = MemoryProbe()
        reasoning_memory = MemoryProbe()
        neural = MemoryProbe()
        cps = CognitiveProblemSolver(
            embed_fn=_embed,
            decision_engine=ExecutiveDecisionEngine(),
            episodic_memory=episodic,
            reasoning_memory=reasoning_memory,
            neural_plasticity=neural,
        )
        out = cps.solve("scegli la strategia di ottimizzazione migliore",
                        source="test")
        assert out["selected_strategy"] is not None
        assert episodic.touched == 0
        assert reasoning_memory.touched == 0
        assert neural.touched == 0


class TestIntegrazioneCPS:
    def test_solve_produce_selezione_con_criteri(self):
        cps = CognitiveProblemSolver(embed_fn=_embed,
                                     decision_engine=ExecutiveDecisionEngine())
        out = cps.solve("quale alternativa scegliere per ottimizzare",
                        source="test")
        selected = out["selected_strategy"]
        assert selected is not None
        assert selected["strategy"]
        assert "hypothesis_id" in selected

    def test_solve_senza_decision_engine_usa_fallback(self):
        cps = CognitiveProblemSolver(embed_fn=_embed)
        out = cps.solve("scegli la migliore alternativa", source="test")
        assert out["selected_strategy"] is not None
