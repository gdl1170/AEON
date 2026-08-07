"""CPS Prompt 4 — generazione, simulazione e ordinamento delle strategie.

Verifica:
  1. HypothesisGenerator: genera più ipotesi, ciascuna con livello di confidenza
     in [0,1] e stato candidate (nessuna validazione implicita).
  2. WorldModelSimulator: valuta rischi E benefici, con punteggi normalizzati e
     rapporto rischio/beneficio.
  3. CPS.rank_strategies: ordina le strategie per utilità decrescente e assegna
     un rank; l'ordinamento non valida nulla.
  4. Vincolo fondamentale: ogni soluzione resta una Candidate Solution fino alla
     validazione.
  5. Persistenza: i nuovi punteggi (beneficio/rischio/utilità/rank) sopravvivono
     a to_dict/from_dict.
"""
from __future__ import annotations

import numpy as np

from core.cognitive_problem_solver import (
    CognitiveProblemSolver,
    HypothesisGenerator,
    ProblemType,
    ProblemUnderstandingLayer,
    SimulationResult,
    SolutionHypothesis,
    WorldModelSimulator,
)


def _embed(text):
    return np.ones(8)


class TestRischiBenefici:
    def test_simula_rischi_e_benefici(self):
        ul = ProblemUnderstandingLayer()
        profile = ul.understand("il programma software presenta un bug e crasha")
        gen = HypothesisGenerator(embed_fn=_embed)
        sim = WorldModelSimulator()
        h = gen.generate(profile, [], [])[0]
        result = sim.simulate(h, profile)
        assert result.expected_effects
        assert result.risks
        assert result.benefits
        assert result.secondary_consequences

    def test_punteggi_normalizzati(self):
        ul = ProblemUnderstandingLayer()
        profile = ul.understand("scegli quale alternativa è la migliore")
        gen = HypothesisGenerator(embed_fn=_embed)
        h = gen.generate(profile, [], [])[0]
        result = WorldModelSimulator().simulate(h, profile)
        assert 0.0 <= result.risk_score <= 1.0
        assert 0.0 <= result.benefit_score <= 1.0
        assert 0.0 <= result.success_probability <= 1.0

    def test_rapporto_rischio_beneficio(self):
        result = SimulationResult(
            hypothesis_id="x", risks=["r"], benefits=["b"],
            risk_score=0.2, benefit_score=0.8)
        ratio = result.risk_benefit_ratio()
        assert ratio < 1.0  # favorevole

    def test_benefici_per_tipologia(self):
        sim = WorldModelSimulator()
        assert ProblemType.DEBUGGING.value in sim.BENEFIT_TEMPLATES
        assert sim.BENEFIT_TEMPLATES[ProblemType.DEBUGGING.value]
        assert sim.BENEFIT_TEMPLATES[ProblemType.DECISION.value]
        assert ProblemType.PLANNING.value in sim.BENEFIT_TEMPLATES

    def test_to_dict_includes_benefici(self):
        result = SimulationResult(
            hypothesis_id="x", risks=["r"], benefits=["b"],
            risk_score=0.2, benefit_score=0.8, success_probability=0.9)
        d = result.to_dict()
        assert "benefici" in d
        assert "punteggio_rischio" in d
        assert "punteggio_beneficio" in d
        assert "rapporto_rischio_beneficio" in d

    def test_from_dict_roundtrip(self):
        result = SimulationResult(
            hypothesis_id="x", risks=["r"], benefits=["b"],
            risk_score=0.2, benefit_score=0.8, success_probability=0.9)
        restored = SimulationResult.from_dict(result.to_dict())
        assert restored is not None
        assert restored.benefits == ["b"]
        assert restored.risk_score == 0.2
        assert restored.benefit_score == 0.8


class TestRankingStrategie:
    def _hypotheses(self, n=4):
        ul = ProblemUnderstandingLayer()
        profile = ul.understand("un sistema ottimizzazione con trade-off")
        gen = HypothesisGenerator(embed_fn=_embed)
        hyps = gen.generate(profile, [], [])[:n]
        sim = WorldModelSimulator()
        for h in hyps:
            r = sim.simulate(h, profile)
            h.simulation = r.to_dict()
            h.benefit_score = r.benefit_score
            h.risk_score = r.risk_score
            h.reasoning_confidence = 0.5 + h.confidence * 0.2
        return hyps

    def test_genera_piu_ipotesi_con_confidenza(self):
        hyps = self._hypotheses()
        assert len(hyps) >= 2
        for h in hyps:
            assert 0.0 <= h.confidence <= 1.0
            assert h.status == "candidate"

    def test_rank_aspetta_ordine_e_rank_consecutivi(self):
        cps = CognitiveProblemSolver()
        hyps = self._hypotheses()
        ranked = cps.rank_strategies(hyps)
        assert len(ranked) == len(hyps)
        utilities = [h.utility_score for h in ranked]
        assert utilities == sorted(utilities, reverse=True)
        assert [h.rank for h in ranked] == list(range(1, len(hyps) + 1))

    def test_ordinare_non_valida(self):
        cps = CognitiveProblemSolver()
        hyps = self._hypotheses()
        cps.rank_strategies(hyps)
        for h in hyps:
            assert h.status == "candidate"

    def test_utilita_maggiori_per_confidenza_alta(self):
        cps = CognitiveProblemSolver()
        hi = SolutionHypothesis(hypothesis="a", origin="t", confidence=0.9,
                                problem_id="p", strategy="x")
        lo = SolutionHypothesis(hypothesis="b", origin="t", confidence=0.2,
                                problem_id="p", strategy="y")
        hi.benefit_score = 0.9
        lo.benefit_score = 0.4
        hi.risk_score = 0.1
        lo.risk_score = 0.5
        assert cps.utility(hi) > cps.utility(lo)


class TestCPSOrdinamento:
    def test_solve_espone_ranked_strategies(self):
        cps = CognitiveProblemSolver(embed_fn=_embed)
        out = cps.solve("quale strategia di ottimizzazione scegliere",
                        source="test")
        assert "ranked_strategies" in out
        assert out["ranked_strategies"]
        ranks = [s["rank"] for s in out["ranked_strategies"]]
        assert ranks == sorted(ranks)

    def test_soluzioni_restano_candidate_dopo_solve(self):
        cps = CognitiveProblemSolver(embed_fn=_embed)
        out = cps.solve("scegli la migliore alternativa, " * 3,
                        source="test", submit=True)
        for h in out["hypotheses"]:
            assert h["status"] == "candidate"
        for s in out["ranked_strategies"]:
            assert s["status"] == "candidate"

    def test_solve_mai_alzata_su_input_cattivo(self):
        cps = CognitiveProblemSolver(embed_fn=_embed)
        for bad in ["", None]:
            out = cps.solve(bad, source="test")
            assert isinstance(out, dict)
            assert "ranked_strategies" in out

    def test_to_dict_from_dict_punteggi(self):
        h = SolutionHypothesis(hypothesis="a", origin="t", confidence=0.6,
                               problem_id="p", strategy="x",
                               benefit_score=0.7, risk_score=0.2,
                               utility_score=0.55, rank=1)
        d = h.to_dict()
        assert d["benefit_score"] == 0.7
        assert d["risk_score"] == 0.2
        assert d["utility_score"] == 0.55
        assert d["rank"] == 1
        restored = SolutionHypothesis.from_dict(d)
        assert restored is not None
        assert restored.rank == 1
        assert restored.benefit_score == 0.7
