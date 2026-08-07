"""Cognitive Problem Solver (CPS): orchestratore cognitivo del problem solving.

Verifica:
  1. ProblemUnderstanding: classifica il tipo, estrae obiettivo/vincoli/info mancanti.
  2. HypothesisGenerator: genera più candidate solutions nel formato spec
     (hypothesis/origin/confidence/status/requires_validation).
  3. WorldModelSimulator: simula effetti previsti, rischi e conseguenze
     secondarie (input "cosa succede se applico questa soluzione?").
  4. CPS.solve: pipeline completa (Understanding → ARL → Ipotesi → Simulazione
     → Verifica → Decisione). Le ipotesi restano candidate, distinguendo
     origine template_strategy / pattern abstraction / analogy transfer.
  5. Vincolo fondamentale: CPS non scrive mai direttamente nel Knowledge Graph;
     soluzioni candidate → CandidateKnowledgeStore (pending) via KAE.
  6. Apprendimento SOLO da risultati validati: memoria episodica, reasoning
     memory e plasticità neurale alimentate esclusivamente per outcome ≥ soglia.
  7. Persistenza: to_dict/restore e registrazione in persistence.
"""
from __future__ import annotations

import numpy as np

from core.candidate_knowledge import STATE_PENDING
from core.cognitive_problem_solver import (
    CognitiveProblemSolver,
    HypothesisGenerator,
    ProblemProfile,
    ProblemType,
    ProblemUnderstandingLayer,
    SolutionHypothesis,
    WorldModelSimulator,
    classify_problem_type,
)


def _embed(text):
    return np.ones(8)


class TestClassifyProblemType:
    def test_mathematical(self):
        assert classify_problem_type("calcola la somma di x e y") \
            == ProblemType.MATHEMATICAL

    def test_planning(self):
        assert classify_problem_type("pianifica la sequenza di passi per l'obiettivo") \
            == ProblemType.PLANNING

    def test_debugging(self):
        assert classify_problem_type("il programma ha un bug e crasha") \
            == ProblemType.DEBUGGING

    def test_decision(self):
        assert classify_problem_type("quale scelta è la migliore tra le alternative") \
            == ProblemType.DECISION

    def test_unknown_is_general(self):
        assert classify_problem_type("testo senza marcatori noti") \
            == ProblemType.GENERAL

    def test_empty_is_general(self):
        assert classify_problem_type("") == ProblemType.GENERAL


class TestProblemUnderstandingLayer:
    def test_extracts_profile_fields(self):
        ul = ProblemUnderstandingLayer()
        profile = ul.understand(
            "Il sistema software presenta un bug: la funzione fallisce. "
            "Vincolo: non deve superare il tempo massimo di esecuzione. "
            "Obiettivo: risolvere il crash. Mancano i dati di sistema.")
        assert profile.problem_type == ProblemType.DEBUGGING.value
        assert profile.constraints
        assert profile.goal
        assert profile.missing_information
        assert profile.domain == "software"

    def test_empty_input_safe(self):
        ul = ProblemUnderstandingLayer()
        profile = ul.understand("")
        assert profile.description

    def test_profile_roundtrip(self):
        ul = ProblemUnderstandingLayer()
        profile = ul.understand("problema di ottimizzazione: riduci i tempi ")
        restored = ProblemProfile.from_dict(profile.to_dict())
        assert restored is not None
        assert restored.problem_type == profile.problem_type
        assert restored.constraints == profile.constraints


class TestHypothesisGenerator:
    def test_generates_multiple_candidates(self):
        ul = ProblemUnderstandingLayer()
        profile = ul.understand("calcola la somma di un elenco")
        gen = HypothesisGenerator(embed_fn=_embed)
        hyps = gen.generate(profile, [], [])
        assert len(hyps) >= 3
        for h in hyps:
            assert h.hypothesis
            assert h.origin
            assert 0.0 <= h.confidence <= 1.0
            assert h.status == "candidate"
            assert h.requires_validation is True

    def test_origin_pattern_abstraction_with_arl_principles(self):
        ul = ProblemUnderstandingLayer()
        profile = ul.understand("analizza il sistema complesso")
        gen = HypothesisGenerator(embed_fn=_embed)
        hyps = gen.generate(profile, ["teoria dei sistemi"], ["biologia ↔ rete"])
        origins = {h.origin for h in hyps}
        assert "pattern abstraction" in origins
        assert "analogy transfer" in origins

    def test_hypothesis_to_dict_matches_spec(self):
        ul = ProblemUnderstandingLayer()
        profile = ul.understand("problema di pianificazione di un piano")
        gen = HypothesisGenerator(embed_fn=_embed)
        h = gen.generate(profile, [], [])[0]
        d = h.to_dict()
        assert "hypothesis" in d
        assert "origin" in d
        assert "confidence" in d
        assert d["status"] == "candidate"
        assert d["requires_validation"] is True

    def test_from_dict_roundtrip(self):
        ul = ProblemUnderstandingLayer()
        profile = ul.understand("scegli tra due alternative")
        gen = HypothesisGenerator(embed_fn=_embed)
        h = gen.generate(profile, [], [])[0]
        restored = SolutionHypothesis.from_dict(h.to_dict())
        assert restored is not None
        assert restored.hypothesis == h.hypothesis
        assert restored.origin == h.origin
        assert restored.status == h.status

    def test_from_dict_rejects_garbage(self):
        assert SolutionHypothesis.from_dict(None) is None
        assert SolutionHypothesis.from_dict({"hypothesis": ""}) is None


class TestWorldModelSimulator:
    def test_simulates_effects_risks_consequences(self):
        ul = ProblemUnderstandingLayer()
        profile = ul.understand("il programma software presenta un bug e crasha")
        gen = HypothesisGenerator(embed_fn=_embed)
        sim = WorldModelSimulator()
        h = gen.generate(profile, [], [])[0]
        result = sim.simulate(h, profile)
        assert result.expected_effects
        assert result.risks
        assert result.secondary_consequences
        assert 0.0 <= result.success_probability <= 1.0

    def test_to_dict_matches_spec(self):
        ul = ProblemUnderstandingLayer()
        profile = ul.understand("problema di debugging di un bug di memoria")
        gen = HypothesisGenerator(embed_fn=_embed)
        sim = WorldModelSimulator()
        h = gen.generate(profile, [], [])[0]
        d = sim.simulate(h, profile).to_dict()
        assert "effetti_previsti" in d
        assert "rischi" in d
        assert "conseguenze_secondarie" in d
        assert "probabilita_successo" in d

    def test_interrogates_world_model(self):
        class FakeWorldModel:
            def query(self, entity):
                return {"name": entity,
                        "confirmation_level": 0.8,
                        "reliability": 0.9}

        ul = ProblemUnderstandingLayer()
        profile = ul.understand("il sistema software non risponde")
        gen = HypothesisGenerator(embed_fn=_embed)
        sim = WorldModelSimulator(world_model=FakeWorldModel())
        h = gen.generate(profile, [], [])[0]
        result = sim.simulate(h, profile)
        assert result.model_entities


class TestCognitiveProblemSolver:
    def test_solve_runs_full_pipeline(self):
        cps = CognitiveProblemSolver(embed_fn=_embed)
        result = cps.solve("il programma crasha a causa di un errore di memoria")
        assert result["problem"]
        assert result["problem"]["problem_type"] == ProblemType.DEBUGGING.value
        assert result["hypotheses"]
        assert result["selected_strategy"]
        assert result["selected_strategy"]["strategy"]
        assert result["selected_strategy"]["hypothesis_id"] in \
            {h["id"] for h in result["hypotheses"]}

    def test_hypotheses_remain_candidates(self):
        cps = CognitiveProblemSolver(embed_fn=_embed)
        result = cps.solve("scegli tra più alternative valide")
        for h in result["hypotheses"]:
            assert h["status"] == "candidate"
            assert h["requires_validation"] is True

    def test_solve_never_raises_on_bad_input(self):
        cps = CognitiveProblemSolver(embed_fn=_embed)
        assert cps.solve("")["problem"] is not None
        assert cps.solve(None)["problem"] is not None

    def test_uses_reasoning_engine_when_provided(self):
        class FakeReasoning:
            def reason(self, query, context=None, knowledge_graph=None):
                class Trace:
                    pass
                t = Trace()
                t.overall_confidence = 0.8
                t.inference_available = True
                return t

        cps = CognitiveProblemSolver(embed_fn=_embed,
                                     reasoning_engine=FakeReasoning())
        result = cps.solve("calcola la somma di un elenco")
        assert result["hypotheses"][0]["reasoning_confidence"] > 0.0

    def _setup_learning_targets(self):
        from core.episodic_memory import EpisodicMemory
        from core.reasoning_memory import ReasoningMemory
        episodic = EpisodicMemory()
        reasoning = ReasoningMemory()
        return episodic, reasoning

    def test_learning_only_from_validated(self):
        episodic, reasoning = self._setup_learning_targets()
        cps = CognitiveProblemSolver(
            embed_fn=_embed,
            episodic_memory=episodic,
            reasoning_memory=reasoning,
        )
        result = cps.solve("ottimizza la velocita del processo")
        hid = result["hypotheses"][0]["id"]

        # esito non verificato: NESSUna memoria alimentata
        r_bad = cps.validate(hid, outcome=0.1)
        assert r_bad["validated"] is False
        assert r_bad["learning"]["memoria_episodica"] is False
        assert r_bad["learning"]["reasoning_memory"] is False
        assert episodic.count() == 0
        assert reasoning.count() == 0

        # esito verificato (≥ soglia)
        r_good = cps.validate(hid, outcome=0.9)
        assert r_good["validated"] is True
        assert r_good["learning"]["memoria_episodica"] is True
        assert r_good["learning"]["reasoning_memory"] is True
        assert episodic.count() == 1
        assert reasoning.count() == 1

    def test_validate_not_found(self):
        cps = CognitiveProblemSolver(embed_fn=_embed)
        assert cps.validate("inesistente", 0.9)["found"] is False

    def test_neural_plasticity_on_validated(self):
        from core.neural_plasticity import NeuralPlasticityEngine
        np_eng = NeuralPlasticityEngine()
        cps = CognitiveProblemSolver(embed_fn=_embed, neural_plasticity=np_eng)
        result = cps.solve("risolvi il problema logico deduttivo")
        hid = result["hypotheses"][0]["id"]
        r = cps.validate(hid, outcome=0.9)
        assert r["learning"]["plasticita_neurale"] is True

    def test_submit_creates_pending_candidates(self):
        from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
        acq = KnowledgeAcquisitionEngine()
        cps = CognitiveProblemSolver(embed_fn=_embed, acquisition=acq)
        result = cps.solve("analizza il sistema complesso adattivo", submit=True)
        assert result["submission"]["submitted"] > 0
        pending = acq.candidates.pending()
        assert len(pending) == result["submission"]["submitted"]
        assert all(c.state == STATE_PENDING for c in pending)

    def test_submit_never_writes_to_knowledge_graph(self):
        from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
        from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
        kg = EnhancedKnowledgeGraph()
        edges_before = len(kg.edges)
        nodes_before = len(kg.nodes)
        acq = KnowledgeAcquisitionEngine(knowledge_graph=kg)
        cps = CognitiveProblemSolver(embed_fn=_embed, acquisition=acq)
        cps.solve("scegli la strategia di riparazione migliore", submit=True)
        assert len(kg.edges) == edges_before
        assert len(kg.nodes) == nodes_before

    def test_submit_noop_without_acquisition(self):
        cps = CognitiveProblemSolver(embed_fn=_embed)
        result = cps.solve("problema generico di soluzione", submit=True)
        assert result["submission"]["submitted"] == 0

    def test_stats_and_state(self):
        cps = CognitiveProblemSolver(embed_fn=_embed)
        cps.solve("risolvi il problema di ottimizzazione")
        stats = cps.stats()
        assert stats["total_problems"] == 1
        assert stats["total_hypotheses"] >= 3
        assert "hypotheses_by_status" in stats

    def test_validated_count(self):
        cps = CognitiveProblemSolver(embed_fn=_embed)
        result = cps.solve("risolvi il problema di pianificazione")
        hid = result["hypotheses"][0]["id"]
        cps.validate(hid, outcome=0.9)
        assert cps.stats()["total_validated"] == 1

    def test_persistence_roundtrip(self):
        cps = CognitiveProblemSolver(embed_fn=_embed)
        result = cps.solve("risolvi il problema logico deduttivo")
        cps.validate(result["hypotheses"][0]["id"], outcome=0.9)
        data = cps.to_dict()
        cps2 = CognitiveProblemSolver(embed_fn=_embed)
        assert cps2.restore(data) is True
        assert cps2.stats() == cps.stats()
        assert cps2.recent_hypotheses(1)[0]["id"] == \
            cps.recent_hypotheses(1)[0]["id"]

    def test_restore_rejects_garbage(self):
        cps = CognitiveProblemSolver(embed_fn=_embed)
        assert cps.restore(None) is False
        assert cps.restore("garbage") is False


class TestPersistenceRegistration:
    def test_cps_is_registered_in_persistence_modules(self):
        from core.persistence import _ALL_MODULE_KEYS, _extract_module_data

        assert "cognitive_problem_solver" in _ALL_MODULE_KEYS
        cps = CognitiveProblemSolver(embed_fn=_embed)
        cps.solve("risolvi il problema generico", submit=True)
        data = _extract_module_data("cognitive_problem_solver",
                                    cognitive_problem_solver=cps)
        assert "problems" in data
        assert "hypotheses" in data
        assert _extract_module_data("cognitive_problem_solver",
                                    cognitive_problem_solver=None) == {}
