import time

import numpy as np

from core.cognitive_validation_framework import CognitiveValidationFramework


def _make_fake_module(name: str, **attrs):
    class FakeModule:
        def __init__(self):
            for k, v in attrs.items():
                setattr(self, k, v)
        def get_state(self):
            return {"name": name, "active": True}
    return FakeModule()


def test_cvf_initial_state():
    cvf = CognitiveValidationFramework()
    state = cvf.get_state()
    assert state["active"] is False
    assert state["snapshots_count"] == 0
    assert state["reports_count"] == 0
    assert cvf._current_session is None


def test_cvf_start_session():
    cvf = CognitiveValidationFramework()
    _bind_minimal_modules(cvf)
    sid = cvf.start_session("test-session")
    assert sid is not None
    assert len(sid) == 8
    assert cvf.active is True
    assert cvf._current_session == sid
    assert len(cvf.snapshots) == 1
    assert list(cvf.snapshots.values())[0].label == "T0: test-session"


def test_cvf_start_stop_session():
    cvf = CognitiveValidationFramework()
    _bind_minimal_modules(cvf)
    cvf.start_session("integration-test")
    assert cvf.active is True

    report = cvf.stop_session()
    assert cvf.active is False
    assert cvf._current_session is None
    assert report.cognitive_health_score >= 0
    assert -1 <= report.evolution_index <= 1
    assert report.snapshot_id_t0 is not None
    assert report.snapshot_id_t1 is not None
    assert len(cvf.reports) == 1
    assert len(cvf.history) == 2


def test_cvf_double_start():
    cvf = CognitiveValidationFramework()
    _bind_minimal_modules(cvf)
    cvf.start_session("first")
    cvf.stop_session()
    cvf.start_session("second")
    assert cvf.active is True
    assert len(cvf.reports) == 1
    cvf.stop_session()
    assert len(cvf.reports) == 2


def test_cvf_stop_without_start():
    cvf = CognitiveValidationFramework()
    _bind_minimal_modules(cvf)
    try:
        cvf.stop_session()
        assert False, "Should have raised RuntimeError"
    except RuntimeError:
        pass


def test_cvf_snapshot_capture():
    cvf = CognitiveValidationFramework()
    _bind_minimal_modules(cvf)
    cvf.start_session()
    snapshot = list(cvf.snapshots.values())[0]

    assert "neuron_count" in snapshot.neural
    assert "connection_count" in snapshot.neural
    assert "density" in snapshot.neural
    assert "ephemeral_count" in snapshot.memory
    assert "consolidated_count" in snapshot.memory
    assert "total" in snapshot.memory
    assert "concept_count" in snapshot.concepts
    assert "relation_count" in snapshot.concepts
    assert "curiosity_score" in snapshot.curiosity
    assert "stability" in snapshot.identity
    assert "autonomy_level" in snapshot.autonomy
    assert "alignment_score" in snapshot.reality_alignment


def test_cvf_metrics_computation():
    cvf = CognitiveValidationFramework()
    _bind_minimal_modules(cvf)
    cvf.start_session()
    time.sleep(0.01)
    report = cvf.stop_session()

    assert 0 <= report.cognitive_health_score <= 1
    assert -1 <= report.evolution_index <= 1
    assert isinstance(report.regressions.has_regression, bool)


def test_cvf_regression_detection():
    cvf = CognitiveValidationFramework()
    _bind_minimal_modules(cvf)
    cvf.start_session()
    report = cvf.stop_session()

    assert isinstance(report.regressions.lost_concepts, list)
    assert isinstance(report.regressions.lost_memory_items, list)
    assert isinstance(report.regressions.language_inconsistencies, list)


def test_cvf_get_latest_report():
    cvf = CognitiveValidationFramework()
    _bind_minimal_modules(cvf)
    assert cvf.get_latest_report() is None

    cvf.start_session()
    cvf.stop_session()
    report = cvf.get_latest_report()
    assert report is not None
    assert "cognitive_health_score" in report
    assert "evolution_index" in report
    assert "regressions" in report
    assert "neural" in report
    assert "memory" in report


def test_cvf_get_report_by_index():
    cvf = CognitiveValidationFramework()
    _bind_minimal_modules(cvf)
    assert cvf.get_report(0) is None

    cvf.start_session()
    cvf.stop_session()
    r = cvf.get_report(0)
    assert r is not None
    assert cvf.get_report(5) is None
    assert cvf.get_report(-1) is not None


def test_cvf_get_all_reports():
    cvf = CognitiveValidationFramework()
    _bind_minimal_modules(cvf)
    assert len(cvf.get_all_reports()) == 0

    cvf.start_session("A")
    cvf.stop_session()
    cvf.start_session("B")
    cvf.stop_session()
    reports = cvf.get_all_reports()
    assert len(reports) == 2


def test_cvf_get_snapshot():
    cvf = CognitiveValidationFramework()
    _bind_minimal_modules(cvf)
    cvf.start_session()
    sid = list(cvf.snapshots.keys())[0]
    s = cvf.get_snapshot(sid)
    assert s is not None
    assert s["id"] == sid
    assert "neural" in s
    assert "memory" in s

    assert cvf.get_snapshot("nonexistent") is None


def test_cvf_get_history():
    cvf = CognitiveValidationFramework()
    _bind_minimal_modules(cvf)
    assert len(cvf.get_history()) == 0

    cvf.start_session()
    cvf.stop_session()
    history = cvf.get_history()
    assert len(history) == 2
    assert history[0]["event"] == "session_start"
    assert history[1]["event"] == "session_stop"


def test_cvf_neural_analysis_with_fake_neurons():
    cvf = CognitiveValidationFramework()

    class FakeNeuron:
        def __init__(self, spec: str = "general"):
            self.specialization = spec
            self.reliability = 0.7
            self.connections = [type("obj", (object,), {"weight": 0.5})() for _ in range(3)]

    class FakeEngine:
        neurons = {f"n{i}": FakeNeuron() for i in range(5)}
        neurons["n1"].specialization = "memory"
        neurons["n2"].specialization = "reasoning"

        def get_state(self):
            return {"neurons": len(self.neurons)}

        def get_substrate_state(self):
            return {"specializations": {"general": 3, "memory": 1, "reasoning": 1}}

    class FakeMemoryItem:
        def __init__(self, content: str, confidence: float = 0.5, verified: bool = True, access_count: int = 5):
            self.content = content
            self.confidence = confidence
            self.verified = verified
            self.access_count = access_count

    cvf.bind_modules(
        cognitive_engine=FakeEngine(),
        memory=_make_fake_module("memory",
            ephemeral=type("obj", (object,), {
                "items": [FakeMemoryItem("item1"), FakeMemoryItem("item2"), FakeMemoryItem("item3")],
                "hypotheses": [],
            })(),
            consolidated=type("obj", (object,), {
                "items": [FakeMemoryItem("mem1"), FakeMemoryItem("mem2")],
            })(),
        ),
        state=_make_fake_module("state",
            neuron_count=5, connection_count=15,
            average_confidence=0.6, average_doubt=0.2,
            identity_stability=0.8, total_questions=10, total_answers=8,
            autonomy_level=0.5,
        ),
        neural_specialization=_make_fake_module("neural_specialization",
            get_state=lambda: {"specializations": {"general": 3, "memory": 1, "reasoning": 1}},
        ),
        neural_plasticity=_make_fake_module("neural_plasticity",
            get_state=lambda: {"plasticity": 0.5},
        ),
        language_state=_make_fake_module("language_state",
            dictionary_size=100, semantic_links=30, grammar_rules=20,
            vocabulary_growth_rate=0.05, grammar_accuracy=0.7, semantic_coherence=0.6,
        ),
        language_cognition=_make_fake_module("language_cognition", get_state=lambda: {}),
        language_acquisition=_make_fake_module("language_acquisition",
            state=_make_fake_module("state", to_dict=lambda: {"vocab": 50}),
        ),
        semantic_language_engine=_make_fake_module("semantic_language_engine",
            compute_metrics=lambda: {"sc": 0.6, "lc": 0.7},
        ),
        language_evolution_state=_make_fake_module("language_evolution_state",
            vocabulary_size=100, internal_symbols=5, comprehension_score=0.6, meanings_evolved=3,
        ),
        concept_formation=_make_fake_module("concept_formation",
            get_state=lambda: {"total_concepts": 5, "emergent_concepts": 1},
        ),
        concept_space=_make_fake_module("concept_space", get_graph=lambda: {}),
        semantic_graph=_make_fake_module("semantic_graph",
            concepts={"c1": type("obj", (object,), {"embedding": np.random.randn(4)})()},
            relations=[],
        ),
        reasoning=_make_fake_module("reasoning",
            total_operations=10, get_state=lambda: {"ops": 10},
        ),
        simulation=_make_fake_module("simulation",
            total_simulations=3, get_state=lambda: {"sims": 3},
        ),
        world_model=_make_fake_module("world_model", get_state=lambda: {"entities": 5}),
        identity=_make_fake_module("identity",
            stability=0.85, get_identity=lambda: {"stability": 0.85},
        ),
        curiosity_engine=_make_fake_module("curiosity_engine",
            curiosity_score=0.4, knowledge_gaps=[1, 2], internal_questions=[1],
            get_state=lambda: {"score": 0.4},
        ),
        motivation=_make_fake_module("motivation",
            drives={"knowledge": 0.5, "error": 0.3}, dominant_drive="knowledge",
            get_state=lambda: {"drives": {"knowledge": 0.5}},
        ),
        autonomy=_make_fake_module("autonomy",
            autonomy_level=0.6, phase="formation", maturity=0.4,
            get_state=lambda: {"level": 0.6},
        ),
        reflection=_make_fake_module("reflection",
            insights=["insight1"], get_state=lambda: {"insights": 1},
        ),
        reality_alignment=_make_fake_module("reality_alignment",
            state=_make_fake_module("state", alignment_score=0.7, epistemic_index=0.5),
            get_state=lambda: {"alignment": 0.7},
        ),
    )

    analysis = cvf._analyze_neural()
    assert analysis["neuron_count"] == 5
    assert analysis["connection_count"] == 15
    assert analysis["specialization_count"] == 3

    mem_analysis = cvf._analyze_memory()
    assert mem_analysis["ephemeral_count"] == 3
    assert mem_analysis["consolidated_count"] == 2

    concepts = cvf._analyze_concepts()
    assert concepts["concept_count"] == 1

    lang = cvf._analyze_language()
    assert lang["dictionary_size"] == 100

    cvf.start_session()
    report = cvf.stop_session()
    assert report.cognitive_health_score > 0
    assert report.evolution_index >= -1


def test_cvf_delta_computation():
    cvf = CognitiveValidationFramework()
    delta = cvf._compute_delta(10.0, 5.0)
    assert delta.current == 10.0
    assert delta.previous == 5.0
    assert delta.delta == 5.0
    assert delta.delta_pct == 1.0
    assert delta.is_positive() is True
    assert delta.is_regression() is False

    delta2 = cvf._compute_delta(4.0, 10.0)
    assert delta2.is_positive() is False
    assert delta2.is_regression() is True


def test_cvf_health_score_bounds():
    cvf = CognitiveValidationFramework()
    _bind_minimal_modules(cvf)
    cvf.start_session()
    report = cvf.stop_session()
    assert 0 <= report.cognitive_health_score <= 1


def test_cvf_report_includes_strengths_and_suggestions():
    cvf = CognitiveValidationFramework()
    _bind_minimal_modules(cvf)
    cvf.start_session()
    report = cvf.stop_session()
    assert isinstance(report.strengths, list)
    assert isinstance(report.suggestions, list)
    assert isinstance(report.most_active_modules, list)
    assert isinstance(report.least_active_modules, list)
    assert isinstance(report.observed_interactions, list)


def _bind_minimal_modules(cvf: CognitiveValidationFramework):
    class FakeNeuron:
        def __init__(self):
            self.specialization = "general"
            self.reliability = 0.5
            self.connections = []

    class FakeEngine:
        def __init__(self):
            self.neurons = {f"n{i}": FakeNeuron() for i in range(3)}
            self.n_dims = 64
            self._last_activated_ids = []
        def get_state(self):
            return {"neurons": len(self.neurons)}
        def get_substrate_state(self):
            return {"specializations": {"general": 3}}

    class FakeMemory:
        ephemeral = type("obj", (object,), {"items": [], "hypotheses": []})()
        consolidated = type("obj", (object,), {"items": []})()

    class FakeState:
        neuron_count = 3
        connection_count = 0
        average_confidence = 0.5
        average_doubt = 0.3
        identity_stability = 0.8
        total_questions = 0
        total_answers = 0
        autonomy_level = 0.2

    cvf.bind_modules(
        cognitive_engine=FakeEngine(),
        memory=FakeMemory(),
        state=FakeState(),
        neural_specialization=_make_fake_module("ns", get_state=lambda: {}),
        neural_plasticity=_make_fake_module("np", get_state=lambda: {}),
        language_state=_make_fake_module("ls", dictionary_size=50, semantic_links=10,
            grammar_rules=8, vocabulary_growth_rate=0.01, grammar_accuracy=0.5, semantic_coherence=0.4),
        language_cognition=_make_fake_module("lc", get_state=lambda: {}),
        language_acquisition=_make_fake_module("la",
            state=_make_fake_module("s", to_dict=lambda: {})),
        semantic_language_engine=_make_fake_module("sle", compute_metrics=lambda: {}),
        language_evolution_state=_make_fake_module("les",
            vocabulary_size=50, internal_symbols=0, comprehension_score=0.3, meanings_evolved=0),
        concept_formation=_make_fake_module("cf", get_state=lambda: {}),
        concept_space=_make_fake_module("cs", get_graph=lambda: {}),
        semantic_graph=_make_fake_module("sg", concepts={}, relations=[]),
        reasoning=_make_fake_module("r", total_operations=0, get_state=lambda: {}),
        simulation=_make_fake_module("s", total_simulations=0, get_state=lambda: {}),
        world_model=_make_fake_module("wm", get_state=lambda: {}),
        identity=_make_fake_module("id", stability=0.8, get_identity=lambda: {}),
        curiosity_engine=_make_fake_module("ce",
            curiosity_score=0.3, knowledge_gaps=[], internal_questions=[],
            get_state=lambda: {}),
        motivation=_make_fake_module("m",
            drives={"knowledge": 0.5}, dominant_drive="knowledge",
            get_state=lambda: {}),
        autonomy=_make_fake_module("a",
            autonomy_level=0.2, phase="formation", maturity=0.1,
            get_state=lambda: {}),
        reflection=_make_fake_module("ref",
            insights=[], get_state=lambda: {}),
        reality_alignment=_make_fake_module("ra",
            state=_make_fake_module("s", alignment_score=0.5, epistemic_index=0.3),
            get_state=lambda: {}),
    )
