"""CPS Prompt 6 — Learning from Problem Solving.

Verifica:
  1. Ogni problema validato produce un registro strutturato con:
     rappresentazione iniziale, ipotesi generate, simulazioni, soluzione scelta,
     esito, errori, motivazione del successo/fallimento, miglioramenti.
  2. Regola fondamentale: solo risultati VALIDATI aggiornano memoria episodica,
     reasoning memory, plasticità neurale; il CandidateKnowledgeStore e il
     Knowledge Graph avanzano solo tramite validazione (nessun auto-rinforzo).
  3. Nessun registro pre-validazione: l'apprendimento avviene solo all'esito.
  4. Persistenza dei registri (to_dict/restore).
"""
from __future__ import annotations

import numpy as np

from core.cognitive_problem_solver import (
    CognitiveProblemSolver,
    ProblemRecord,
)


def _embed(text):
    return np.ones(8)


class TestRegistroPerProblema:
    def test_record_contiene_tutti_i_campi_spec(self):
        cps = CognitiveProblemSolver(embed_fn=_embed)
        result = cps.solve("ottimizza il consumo energetico del sistema",
                           source="test")
        hid = result["hypotheses"][0]["id"]
        r = cps.validate(hid, outcome=0.9)
        record = r["problem_record"]
        for key in ("rappresentazione_iniziale", "ipotesi_generate",
                    "simulazioni", "soluzione_scelta", "esito", "errori",
                    "motivazione", "miglioramenti"):
            assert key in record, f"manca {key}"
        assert record["validated"] is True
        assert record["esito"] == 0.9
        assert record["ipotesi_generate"]
        assert record["simulazioni"]
        assert record["motivazione"]

    def test_record_cattura_rappresentazione_e_scelta(self):
        cps = CognitiveProblemSolver(embed_fn=_embed)
        result = cps.solve("scegli la migliore strategia di riparazione")
        hid = result["selected_strategy"]["hypothesis_id"]
        cps.validate(hid, outcome=0.8)
        record = cps.recent_problem_records(1)[0]
        assert record["rappresentazione_iniziale"]["problem_type"]
        assert record["soluzione_scelta"]
        assert record["soluzione_scelta"]["hypothesis_id"] == hid

    def test_fallimento_registra_errori_e_miglioramenti(self):
        cps = CognitiveProblemSolver(embed_fn=_embed)
        result = cps.solve("risolvi il problema di pianificazione complesso")
        hid = result["hypotheses"][0]["id"]
        r = cps.validate(hid, outcome=0.1)
        record = r["problem_record"]
        assert record["validated"] is False
        assert record["errori"]
        assert record["miglioramenti"]
        assert "NON" in record["motivazione"]

    def test_successo_ha_motivazione_positiva(self):
        cps = CognitiveProblemSolver(embed_fn=_embed)
        result = cps.solve("ottimizza il processo di calcolo")
        hid = result["hypotheses"][0]["id"]
        r = cps.validate(hid, outcome=0.9)
        assert r["problem_record"]["validated"] is True
        assert "superato la validazione" in r["problem_record"]["motivazione"]


class TestRegolaValidazione:
    def test_apprendimento_solo_da_validati(self):
        class Probe:
            def __init__(self):
                self.calls = []

            def record(self, **kw):
                self.calls.append(kw)

        episodic = Probe()
        reasoning = Probe()
        cps = CognitiveProblemSolver(embed_fn=_embed,
                                     episodic_memory=episodic,
                                     reasoning_memory=reasoning)
        result = cps.solve("risolvi il problema di debug del programma")
        hid = result["hypotheses"][0]["id"]

        cps.validate(hid, outcome=0.2)
        assert len(episodic.calls) == 0
        assert len(reasoning.calls) == 0

        cps.validate(hid, outcome=0.9)
        assert len(episodic.calls) == 1
        assert len(reasoning.calls) == 1

    def test_plasticita_solo_se_validato(self):
        from core.neural_plasticity import NeuralPlasticityEngine
        np_eng = NeuralPlasticityEngine()
        cps = CognitiveProblemSolver(embed_fn=_embed, neural_plasticity=np_eng)
        result = cps.solve("risolvi il problema logico")
        hid = result["hypotheses"][0]["id"]
        r = cps.validate(hid, outcome=0.1)
        assert r["learning"]["plasticita_neurale"] is False
        r = cps.validate(hid, outcome=0.9)
        assert r["learning"]["plasticita_neurale"] is True

    def test_nessun_submit_se_non_validato(self):
        from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
        from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
        kg = EnhancedKnowledgeGraph()
        acq = KnowledgeAcquisitionEngine(knowledge_graph=kg)
        edges_before, nodes_before = len(kg.edges), len(kg.nodes)
        cps = CognitiveProblemSolver(embed_fn=_embed, acquisition=acq)
        result = cps.solve("scegli una strategia di riparazione", source="t")
        hid = result["hypotheses"][0]["id"]
        r = cps.validate(hid, outcome=0.2, source="t", submit_validated=True)
        assert r["validated"] is False
        assert r["submission"] == {}
        assert len(kg.edges) == edges_before
        assert len(kg.nodes) == nodes_before

    def test_validato_avanza_verso_cks(self):
        from core.candidate_knowledge import STATE_PENDING
        from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
        acq = KnowledgeAcquisitionEngine()
        cps = CognitiveProblemSolver(embed_fn=_embed, acquisition=acq)
        result = cps.solve("analizza il sistema complesso", source="t")
        hid = result["hypotheses"][0]["id"]
        r = cps.validate(hid, outcome=0.9, source="t", submit_validated=True)
        assert r["validated"] is True
        assert r["submission"]["submitted"] == 1
        pending = acq.candidates.pending()
        assert any(c.state == STATE_PENDING for c in pending)

    def test_no_auto_rinforzo_diretto(self):
        """Il CPS non scrive MAI direttamente nel Knowledge Graph: nessuna
        handle sul KG; l'eventuale avanzamento passa solo dai candidati
        (CKS) e dal normale processo di validazione."""
        from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
        from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
        kg = EnhancedKnowledgeGraph()
        acq = KnowledgeAcquisitionEngine(knowledge_graph=kg)
        edges_before, nodes_before = len(kg.edges), len(kg.nodes)
        cps = CognitiveProblemSolver(embed_fn=_embed, acquisition=acq)
        result = cps.solve("ottimizza il sistema di pipeline", source="t",
                           submit=True)
        assert len(kg.edges) == edges_before
        assert len(kg.nodes) == nodes_before
        cps.validate(result["hypotheses"][0]["id"], outcome=0.9, source="t")
        assert len(kg.edges) == edges_before
        assert len(kg.nodes) == nodes_before


class TestPersistenzaRegistri:
    def test_record_roundtrip(self):
        cps = CognitiveProblemSolver(embed_fn=_embed)
        result = cps.solve("risolvi il problema di pianificazione")
        cps.validate(result["hypotheses"][0]["id"], outcome=0.9)
        data = cps.to_dict()
        cps2 = CognitiveProblemSolver(embed_fn=_embed)
        assert cps2.restore(data) is True
        assert cps2.stats() == cps.stats()
        assert cps2.recent_problem_records(1)[0]["problem_id"] == \
            cps.recent_problem_records(1)[0]["problem_id"]
        assert cps2.recent_problem_records(1)[0]["motivazione"] == \
            cps.recent_problem_records(1)[0]["motivazione"]

    def test_problem_record_from_dict(self):
        r = ProblemRecord(problem_id="p1", validated=True, esito=0.8,
                          motivazione="ok", errori=["e"], miglioramenti=["m"])
        restored = ProblemRecord.from_dict(r.to_dict())
        assert restored is not None
        assert restored.esito == 0.8
        assert restored.motivazione == "ok"
        assert ProblemRecord.from_dict(None) is None

    def test_record_count_in_stats(self):
        cps = CognitiveProblemSolver(embed_fn=_embed)
        result = cps.solve("risolvi il problema generico")
        hid = result["hypotheses"][0]["id"]
        assert cps.stats()["total_problem_records"] == 0
        cps.validate(hid, outcome=0.9)
        cps.validate(hid, outcome=0.1)
        stats = cps.stats()
        assert stats["total_problem_records"] == 2
        assert stats["validated_records"] == 1
