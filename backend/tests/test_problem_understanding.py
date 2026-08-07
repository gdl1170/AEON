"""Problem Understanding Layer (PUL): comprensione e rappresentazione del problema.

Verifica:
  1. Classificazione del tipo di problema (logico, matematico, pianificazione,
     debugging, decisione, ottimizzazione, sistema complesso, causale, ecc.).
  2. Identificazione del dominio.
  3. Estrazione dell'obiettivo.
  4. Estrazione dei vincoli.
  5. Estrazione delle informazioni note.
  6. Rilevazione delle informazioni mancanti.
  7. Stima della complessità (bassa/media/elevata).
  8. Rappresentazione interna nel formato spec §output
     (problem_type/domain/goal/constraints/known_information/
      missing_information/complexity).
  9. Vincolo architetturale: il modulo NON produce soluzioni.
  10. Persistenza: to_dict/from_dict/restore.
"""
from __future__ import annotations

from core.cognitive_problem_solver import ProblemProfile
from core.problem_understanding import (
    ComplexityLevel,
    ProblemRepresentation,
    ProblemType,
    ProblemUnderstandingLayer,
    classify_problem_type,
    estimate_complexity,
)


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

    def test_causal(self):
        assert classify_problem_type("qual è la causa della lentezza") \
            == ProblemType.CAUSAL

    def test_optimization(self):
        assert classify_problem_type("ottimizza la velocità del processo") \
            == ProblemType.OPTIMIZATION

    def test_complex_system(self):
        assert classify_problem_type("analizza i feedback del sistema complesso") \
            == ProblemType.COMPLEX_SYSTEM

    def test_unknown_is_general(self):
        assert classify_problem_type("testo senza marcatori noti") \
            == ProblemType.GENERAL

    def test_empty_is_general(self):
        assert classify_problem_type("") == ProblemType.GENERAL

    def test_short_keyword_no_false_positive(self):
        # "senza" contiene "se": non deve essere classificato come logico
        assert classify_problem_type("testo senza marcatori") == ProblemType.GENERAL


class TestComplexityEstimate:
    def test_low_complexity(self):
        assert estimate_complexity("problema semplice", [], []) \
            == ComplexityLevel.LOW.value

    def test_medium_complexity(self):
        assert estimate_complexity(
            "un problema piuttosto lungo che contiene diverse informazioni "
            "e richiede più passaggi di analisi e valutazione dei vincoli "
            "prima di poter identificare una direzione di soluzione efficace "
            "per il contesto considerato nel dettaglio richiesto dal caso.",
            ["vincolo uno"], []) == ComplexityLevel.MEDIUM.value

    def test_high_complexity_system(self):
        assert estimate_complexity("problema", ["v1", "v2", "v3"],
                                   ["m1", "m2", "m3", "m4"]) \
            == ComplexityLevel.HIGH.value

    def test_complex_system_type_boost(self):
        assert estimate_complexity(
            "problema", [], [], problem_type=ProblemType.COMPLEX_SYSTEM.value) \
            == ComplexityLevel.HIGH.value


class TestProblemRepresentation:
    def test_spec_output_structure(self):
        ul = ProblemUnderstandingLayer()
        rep = ul.understand(
            "Devo scegliere tra due alternative. "
            "Vincolo: il costo non deve superare il massimo.")
        d = rep.to_dict()
        assert "problem_type" in d
        assert "domain" in d
        assert "goal" in d
        assert "constraints" in d
        assert "known_information" in d
        assert "missing_information" in d
        assert "complexity" in d

    def test_from_dict_roundtrip(self):
        ul = ProblemUnderstandingLayer()
        rep = ul.understand("risolvi il problema di ottimizzazione dei tempi")
        restored = ProblemRepresentation.from_dict(rep.to_dict())
        assert restored is not None
        assert restored.problem_type == rep.problem_type
        assert restored.goal == rep.goal
        assert restored.constraints == rep.constraints
        assert restored.known_information == rep.known_information
        assert restored.missing_information == rep.missing_information
        assert restored.complexity == rep.complexity

    def test_from_dict_rejects_garbage(self):
        assert ProblemRepresentation.from_dict(None) is None
        assert ProblemRepresentation.from_dict({"description": ""}) is None

    def test_profile_alias_compatible(self):
        assert ProblemProfile == ProblemRepresentation


class TestProblemUnderstandingLayer:
    def test_full_understanding(self):
        ul = ProblemUnderstandingLayer()
        rep = ul.understand(
            "Il sistema software presenta un bug: la funzione fallisce. "
            "Vincolo: non deve superare il tempo massimo di esecuzione. "
            "Obiettivo: risolvere il crash. "
            "Mancano i dati di sistema.")
        assert rep.problem_type == ProblemType.DEBUGGING.value
        assert rep.domain == "software"
        assert rep.goal
        assert rep.constraints
        assert rep.known_information
        assert rep.missing_information
        assert rep.complexity in (ComplexityLevel.LOW.value,
                                  ComplexityLevel.MEDIUM.value,
                                  ComplexityLevel.HIGH.value)

    def test_known_information_extracted(self):
        ul = ProblemUnderstandingLayer()
        rep = ul.understand(
            "Sappiamo che il server ha 16 GB di RAM. "
            "Il processo consuma memoria. "
            "Obiettivo: ridurre i consumi. "
            "Vincolo: non può superare il 5% di utilizzo.")
        assert rep.known_information
        assert any("RAM" in k for k in rep.known_information)

    def test_empty_input_is_safe(self):
        ul = ProblemUnderstandingLayer()
        rep = ul.understand("")
        assert rep.description == "problema non specificato"

    def test_none_input_is_safe(self):
        ul = ProblemUnderstandingLayer()
        rep = ul.understand(None)
        assert rep.description

    def test_no_solutions_are_generated(self):
        # Vincolo architetturale: il modulo produce solo comprensione,
        # MAI ipotesi, strategie o soluzioni.
        ul = ProblemUnderstandingLayer()
        rep = ul.understand("calcola la somma di un elenco di numeri")
        d = rep.to_dict()
        assert "hypothesis" not in d
        assert "strategy" not in d
        assert "solution" not in d
        assert not hasattr(rep, "hypothesis")
        assert not hasattr(rep, "strategy")

    def test_history_and_stats(self):
        ul = ProblemUnderstandingLayer()
        ul.understand("risolvi il problema logico deduttivo")
        ul.understand("ottimizza i tempi di risposta")
        assert ul.total_understood == 2
        stats = ul.stats()
        assert stats["total_understood"] == 2
        assert stats["by_problem_type"]
        assert stats["by_complexity"]

    def test_persistence_roundtrip(self):
        ul = ProblemUnderstandingLayer()
        ul.understand("calcola la somma di un elenco")
        ul.understand("pianifica la sequenza di passi")
        data = ul.to_dict()
        ul2 = ProblemUnderstandingLayer()
        assert ul2.restore(data) is True
        assert ul2.total_understood == ul.total_understood
        assert ul2.recent(1)[0].problem_type == \
            ul.recent(1)[0].problem_type

    def test_restore_rejects_garbage(self):
        ul = ProblemUnderstandingLayer()
        assert ul.restore(None) is False
        assert ul.restore("garbage") is False

    def test_does_not_require_solution_modules(self):
        # il modulo è autonomo: non dipende da HypothesisGenerator,
        # ReasoningEngine, WorldModel o ExecutiveDecision.
        assert not hasattr(ProblemUnderstandingLayer, "generate")
        assert not hasattr(ProblemUnderstandingLayer, "simulate")
        assert not hasattr(ProblemUnderstandingLayer, "decide")


class TestPersistenceRegistration:
    def test_pul_module_importable_and_spec_keys_present(self):
        ul = ProblemUnderstandingLayer()
        d = ul.understand("risolvi un problema generico").to_dict()
        assert set(("problem_type", "domain", "goal", "constraints",
                    "known_information", "missing_information",
                    "complexity")) <= set(d.keys())
