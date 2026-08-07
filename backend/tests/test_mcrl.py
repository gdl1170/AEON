"""Meta-Cognitive Representation Layer (MCRL) — Fase 2.

Verifica:
  1. La policy di default replica esattamente i valori deterministici (Fase 1):
     comportamento identico senza dati.
  2. thresholds() è una copia: le mutazioni esterne non toccano la policy.
  3. observe() non fa evolvere sotto la soglia minima di osservazioni.
  4. evolve() regola low_confidence_threshold verso la calibrazione osservata
     (casi rispondibili con dubbio basso), entro i bounds.
  5. build_block_reason/detect_knowledge_state rispettano la policy.
  6. compose() rispetta confidence_coherent_gate e alignment_gate della policy.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from math import sqrt

import numpy as np

from core.cognitive.response_composer import compose as compose_response
from core.knowledge_explanation import KnowledgeState, build_block_reason, detect_knowledge_state
from core.mcrl import (
    _BOUNDS,
    DEFAULT_POLICY,
    MetaCognitiveRepresentationLayer,
)

CONCEPT = "python"


@dataclass
class FakeMemoryItem:
    content: str
    source: str = "conversation"


@dataclass
class FakeCandidate:
    subject: str = CONCEPT
    predicate: str = "has_property"
    object: str = "linguaggio di programmazione"
    state: str = "hypothesis"


@dataclass
class FakeCandidateStore:
    items: list = field(default_factory=list)

    def all(self):
        return self.items


@dataclass
class FakeAcquisition:
    candidates: FakeCandidateStore


def _partial_signal_router_result(confidence=0.38):
    return {
        "confidence": confidence,
        "explanation": {
            "semantic_similarity": 0.57,
            "memory_coverage": 1.0,
            "neuron_agreement": 0.84,
            "knowledge_sources": 1,
        },
    }


def _preliminary_status(confidence=0.38):
    return detect_knowledge_state(
        router_result=_partial_signal_router_result(confidence),
        acquisition=FakeAcquisition(FakeCandidateStore([FakeCandidate()])),
        kg=None,
        memory_items=[],
        concepts=[CONCEPT],
    )


class TestPolicyDefaults:
    def test_defaults_match_deterministic_values(self):
        assert DEFAULT_POLICY["low_confidence_threshold"] == 0.4
        assert DEFAULT_POLICY["single_source_threshold"] == 1.0
        assert DEFAULT_POLICY["alignment_gate"] == 0.40
        assert DEFAULT_POLICY["confidence_coherent_gate"] == 0.4

    def test_thresholds_returns_copy(self):
        m = MetaCognitiveRepresentationLayer()
        t = m.thresholds()
        t["low_confidence_threshold"] = 9.9
        assert m.thresholds()["low_confidence_threshold"] == 0.4

    def test_without_policy_behavior_is_unchanged(self):
        with_policy = detect_knowledge_state(
            router_result=_partial_signal_router_result(),
            acquisition=None, kg=None,
            memory_items=[FakeMemoryItem("Python è un linguaggio.")],
            concepts=[CONCEPT],
            policy=DEFAULT_POLICY,
        )
        without_policy = detect_knowledge_state(
            router_result=_partial_signal_router_result(),
            acquisition=None, kg=None,
            memory_items=[FakeMemoryItem("Python è un linguaggio.")],
            concepts=[CONCEPT],
        )
        assert with_policy.block_reason == without_policy.block_reason
        assert with_policy.state == without_policy.state


class TestEvolution:
    def test_no_evolution_below_min_observations(self):
        m = MetaCognitiveRepresentationLayer()
        for _ in range(10):
            m.observe(confidence=0.3, real_state="preliminary",
                      claim_state="preliminary", evaluator_doubt=0.2,
                      blocked=False, sources=2)
        assert m.policy_summary()["evolve_count"] == 0
        assert m.thresholds()["low_confidence_threshold"] == 0.4

    def test_evolve_adjusts_low_confidence_threshold(self):
        m = MetaCognitiveRepresentationLayer()
        # 12 casi rispondibili (dubbio basso, non bloccati) a confidence 0.30:
        # la soglia dovrebbe scendere verso 0.30.
        for _ in range(12):
            m.observe(confidence=0.30, real_state="preliminary",
                      claim_state="preliminary", evaluator_doubt=0.2,
                      blocked=False, sources=2)
        # 18 casi non valutabili (dubbio alto o bloccati).
        for _ in range(18):
            m.observe(confidence=0.5, real_state="consolidated",
                      claim_state="consolidated", evaluator_doubt=0.8,
                      blocked=True, sources=1)
        assert m.policy_summary()["evolve_count"] >= 1
        new_threshold = m.thresholds()["low_confidence_threshold"]
        lo, hi = _BOUNDS["low_confidence_threshold"]
        assert lo <= new_threshold <= hi
        assert 0.3 < new_threshold < 0.4

    def test_evolve_is_bounded(self):
        m = MetaCognitiveRepresentationLayer()
        for _ in range(30):
            m.observe(confidence=0.05, real_state="absent",
                      claim_state="absent", evaluator_doubt=0.2,
                      blocked=False, sources=2)
        lo, hi = _BOUNDS["low_confidence_threshold"]
        assert lo <= m.thresholds()["low_confidence_threshold"] <= hi


class TestPersistence:
    def test_to_dict_restore_roundtrip(self):
        m = MetaCognitiveRepresentationLayer()
        for _ in range(12):
            m.observe(confidence=0.30, real_state="preliminary",
                      claim_state="preliminary", evaluator_doubt=0.2,
                      blocked=False, sources=2)
        for _ in range(18):
            m.observe(confidence=0.5, real_state="consolidated",
                      claim_state="consolidated", evaluator_doubt=0.8,
                      blocked=True, sources=1)
        saved = m.to_dict()
        assert saved["evolve_count"] >= 1
        assert saved["policy"]["low_confidence_threshold"] != 0.4

        m2 = MetaCognitiveRepresentationLayer()
        assert m2.restore(saved) is True
        assert m2.policy_summary()["evolve_count"] == m.policy_summary()["evolve_count"]
        assert m2.thresholds() == m.thresholds()
        assert m2.policy_summary()["observations"] == m.policy_summary()["observations"]

    def test_restore_clamps_out_of_bounds(self):
        m = MetaCognitiveRepresentationLayer()
        lo, hi = _BOUNDS["low_confidence_threshold"]
        ok = m.restore({
            "policy": {"low_confidence_threshold": 9.9},
            "evolve_count": -5,
            "buffer": [{"confidence": 0.5, "real_state": "x", "claim_state": "x"}],
        })
        assert ok is True
        assert lo <= m.thresholds()["low_confidence_threshold"] <= hi
        assert m.policy_summary()["evolve_count"] == 0

    def test_restore_keeps_defaults_for_unknown_keys(self):
        m = MetaCognitiveRepresentationLayer()
        assert m.restore({"policy": {"parametro_sconosciuto": 0.8}}) is True
        assert m.thresholds() == DEFAULT_POLICY

    def test_restore_invalid_data_leaves_state_unchanged(self):
        m = MetaCognitiveRepresentationLayer()
        assert m.restore(None) is False
        assert m.restore("garbage") is False
        assert m.restore({"policy": "garbage"}) is True
        assert m.thresholds() == DEFAULT_POLICY
        assert m.policy_summary()["evolve_count"] == 0

    def test_restore_is_json_compatible(self):
        import json

        m = MetaCognitiveRepresentationLayer()
        m.observe(confidence=0.6, real_state="consolidated",
                  claim_state="consolidated", evaluator_doubt=0.1,
                  blocked=False, sources=2)
        raw = json.dumps(m.to_dict())
        m2 = MetaCognitiveRepresentationLayer()
        assert m2.restore(json.loads(raw)) is True
        assert m2.policy_summary()["observations"] == 1

    def test_mcrl_is_registered_in_persistence_modules(self):
        from core.persistence import _ALL_MODULE_KEYS
        assert "mcrl" in _ALL_MODULE_KEYS

    def test_extract_module_data_uses_to_dict(self):
        from core.persistence import _extract_module_data

        m = MetaCognitiveRepresentationLayer()
        data = _extract_module_data("mcrl", mcrl=m)
        assert data == m.to_dict()
        assert _extract_module_data("mcrl", mcrl=None) == {}


class TestPolicyApplied:
    def test_build_block_reason_respects_policy_threshold(self):
        status = _preliminary_status(confidence=0.38)
        assert build_block_reason(status)[0] == "confidenza_insufficiente"
        relaxed = build_block_reason(status, {"low_confidence_threshold": 0.3})
        assert relaxed[0] == "concetto_in_apprendimento"

    def test_detect_knowledge_state_respects_policy(self):
        default_status = detect_knowledge_state(
            router_result=_partial_signal_router_result(),
            acquisition=FakeAcquisition(FakeCandidateStore([FakeCandidate()])),
            kg=None, memory_items=[],
            concepts=[CONCEPT],
        )
        assert default_status.block_reason == "confidenza_insufficiente"
        relaxed_status = detect_knowledge_state(
            router_result=_partial_signal_router_result(),
            acquisition=FakeAcquisition(FakeCandidateStore([FakeCandidate()])),
            kg=None, memory_items=[],
            concepts=[CONCEPT],
            policy={"low_confidence_threshold": 0.3},
        )
        assert relaxed_status.block_reason == "concetto_in_apprendimento"
        assert relaxed_status.state == KnowledgeState.CANDIDATE.value

    def test_compose_respects_confidence_coherent_gate(self):
        base = {
            "response_mode": "no_knowledge",
            "confidence": 0.45,
            "answer": "Stato della conoscenza su Python: Conoscenza preliminare.",
            "resolved_concepts": ["Python"],
            "evidence": [],
            "source_trace": [],
            "knowledge_status_info": {
                "state": "preliminary",
                "state_label": "Conoscenza preliminare",
                "block_reason": "confidenza_insufficiente",
                "block_reason_text": "La confidenza complessiva è sotto la soglia.",
                "consolidation_steps": ["Fornire fonti indipendenti."],
                "confidence": 0.45,
                "indicators": [],
            },
            "reasoning_status": "NOT_REQUIRED",
        }
        comp_default = compose_response(
            dict(base), query="cos'è Python?", question_type="knowledge")
        assert comp_default.validation.valid is False
        assert "confidenza_incoerente_col_modo" in comp_default.validation.failure_reasons

        comp_policy = compose_response(
            dict(base), query="cos'è Python?", question_type="knowledge",
            policy={"confidence_coherent_gate": 0.5})
        assert comp_policy.validation.valid is True

    def test_compose_respects_alignment_gate(self):
        def embed_fn(text: str) -> np.ndarray:
            q = np.array([1.0, 0.0])
            s = np.array([0.38, sqrt(1 - 0.38 ** 2)])
            return q if "?" in text else s

        router = {
            "response_mode": "conversation",
            "confidence": 0.7,
            "answer": "Python è un linguaggio di programmazione.",
            "resolved_concepts": ["Python"],
            "evidence": [],
            "source_trace": [{
                "fact": "Python è un linguaggio di programmazione.",
                "source": "doc1",
                "confidence": 0.8,
            }],
            "reasoning_status": "NOT_REQUIRED",
        }
        comp_default = compose_response(
            dict(router), query="che cos'è python?", question_type="knowledge",
            embed_fn=embed_fn)
        assert comp_default.validation.checks["query_alignment"] is False

        comp_policy = compose_response(
            dict(router), query="che cos'è python?", question_type="knowledge",
            embed_fn=embed_fn, policy={"alignment_gate": 0.35})
        assert comp_policy.validation.checks["query_alignment"] is True
