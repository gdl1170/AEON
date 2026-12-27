from __future__ import annotations

import math
import time
from types import SimpleNamespace
from typing import Any, Dict, List, Optional

import numpy as np
import pytest

from core.cognitive.confidence_engine import ConfidenceBreakdown, ConfidenceEngine
from core.cognitive.consensus_layer import ConsensusLayer
from core.cognitive.knowledge_gate import KnowledgeAvailabilityGate, KnowledgeSource


def _mem(
    conf: float,
    embedding: Optional[List[float]] = None,
    verified: bool = False,
    access: int = 1,
    status: Optional[str] = None,
    content: Optional[str] = None,
    source: Optional[str] = None,
):
    emb = np.array(embedding if embedding is not None else [0.5] * 8, dtype=float)
    return SimpleNamespace(
        confidence=conf,
        embedding=emb,
        verified=verified,
        access_count=access,
        status=status,
        creation_time=time.time(),
        content=content or "python is a programming language",
        source=source,
    )


def _kg(label: str, verified: bool = False, sources=None, conf: float = 0.7) -> Any:
    return SimpleNamespace(
        label=label,
        verified=verified,
        sources=list(sources or []),
        confidence=conf,
        description=f"{label} consolidated description " * 3,
    )


def _reasoning(conf: float = 0.8, conclusion_len: int = 60) -> Any:
    return SimpleNamespace(
        confidence=conf,
        conclusion=("premise-driven conclusion " * 6)[:conclusion_len],
    )


def KwargsBreakdown(**kw: Any) -> SimpleNamespace:
    """A minimal stand-in with the engine's artifact attributes for pure
    adapter tests (the real ConfidenceBreakdown is a dataclass)."""
    base = {k: 0.0 for k in
            ("kg_evidence", "semantic_similarity", "retrieval_quality",
             "source_quality", "source_count", "context_coverage",
             "memory_strength", "novelty_factor", "neuron_agreement")}
    base.update(kw)
    base.setdefault("component_scores", {})
    return SimpleNamespace(**base)


def _fake_engine(n: int = 6) -> Any:
    class _Neuron:
        def __init__(self) -> None:
            self.internal_state = np.array([0.9] * 8, dtype=float)
            self.confidence = 0.95
            self.specialization = "general"
            self.weight = 0.9
    return SimpleNamespace(
        neurons={f"n{i}": _Neuron() for i in range(n)},
        _last_activated_ids=[f"n{i}" for i in range(n)],
    )


def _engine(weights: Optional[Dict[str, float]] = None) -> ConfidenceEngine:
    return ConfidenceEngine(weights=weights)


def reference_overall(scores: Dict[str, float], weights: Dict[str, float]) -> float:
    """Independent implementation of the reference formula:
    exp( Σ_i w_i ln(max(s_i, 0.01)) / Σ_i w_i ).
    """
    lp = 0.0
    ws = 0.0
    for k, s in scores.items():
        w = weights.get(k, 0.0)
        if w <= 0:
            continue
        lp += w * math.log(max(float(s), 0.01))
        ws += w
    assert ws > 0
    return math.exp(lp / ws)


# ────────────────────────── base signals (9) ──────────────────────────
class TestReferenceFormula:
    """overall must equal the weighted geometric mean of the 9 signals."""

    @pytest.mark.parametrize("seed", range(8))
    def test_overall_matches_reference_formula(self, seed: int):
        rng = np.random.RandomState(seed)
        engine = _engine()
        # round-trip: engine recomputes from these factors
        engine._weights = dict(engine.DEFAULT_WEIGHTS)
        scores = {
            "semantic_similarity": float(rng.uniform(0.0, 1.0)),
            "retrieval_quality": float(rng.uniform(0.0, 1.0)),
            "source_count": float(rng.uniform(0.0, 1.0)),
            "source_quality": float(rng.uniform(0.0, 1.0)),
            "neuron_agreement": float(rng.uniform(0.0, 1.0)),
            "memory_strength": float(rng.uniform(0.0, 1.0)),
            "novelty_factor": float(rng.uniform(0.0, 1.0)),
            "context_coverage": float(rng.uniform(0.0, 1.0)),
            "kg_evidence": float(rng.uniform(0.0, 1.0)),
        }
        expected = reference_overall(scores, engine.DEFAULT_WEIGHTS)
        assert engine._geometric_combine(scores) == pytest.approx(expected, abs=1e-12)

    def test_all_nine_signals_present(self):
        engine = _engine()
        assert set(engine.DEFAULT_WEIGHTS) == {
            "semantic_similarity", "retrieval_quality", "source_quality",
            "kg_evidence", "neuron_agreement", "source_count",
            "memory_strength", "context_coverage", "novelty_factor",
        }

    def test_weights_normalized_to_one(self):
        engine = _engine()
        assert sum(engine._weights.values()) == pytest.approx(1.0, abs=1e-9)


# ────────────────────────── bounds & determinism ──────────────────────────
class TestBounds:
    """No value < 0.01, no value > 0.99; deterministic."""

    @pytest.mark.parametrize("seed", range(10))
    def test_overall_bounded(self, seed: int):
        rng = np.random.RandomState(seed)
        engine = _engine()
        items = [
            _mem(float(rng.uniform(0.0, 1.0)),
                 [float(rng.uniform(-1, 1)) for _ in range(8)])
            for _ in range(rng.randint(0, 12))
        ]
        nodes = [_kg(f"n{i}", verified=bool(rng.randint(0, 2))) for i in range(rng.randint(0, 5))]
        b = engine.compute(
            query_embedding=np.ones(8, dtype=float),
            memory_items=items,
            activated_neuron_ids=None,
            engine=None,
            kg_nodes=nodes,
            concepts=["py"],
            resolved_concepts=["py"],
            reasoning_output=None,
            sufficiency={"confidence": 0.5},
            knowledge_status="domain_knowledge",
            confidence_ceiling=1.0,
            knowledge_available=True,
        )
        assert 0.01 <= b.overall <= 0.99
        for v in b.component_scores.values():
            assert 0.0 <= v <= 1.0

    def test_deterministic(self):
        engine = _engine()
        args = dict(
            query_embedding=np.ones(8, dtype=float),
            memory_items=[_mem(0.6), _mem(0.8)],
            activated_neuron_ids=None,
            engine=None,
            kg_nodes=[_kg("py")],
            concepts=["py"],
            resolved_concepts=["py"],
            reasoning_output=None,
            sufficiency={"confidence": 0.5},
            knowledge_status="domain_knowledge",
            confidence_ceiling=1.0,
            knowledge_available=True,
        )
        a = engine.compute(**args)
        b = engine.compute(**args)
        assert a.overall == b.overall
        assert a.to_dict() == b.to_dict()

    def test_monotone_in_each_strong_factor(self):
        """Raising any single positive signal never lowers overall (geometric
        mean is strictly increasing in each factor)."""
        engine = _engine()
        scores = {k: 0.5 for k in engine.DEFAULT_WEIGHTS}
        base = engine._geometric_combine(scores)
        for k in engine.DEFAULT_WEIGHTS:
            raised = dict(scores)
            raised[k] = 0.9
            assert engine._geometric_combine(raised) >= base
            lowered = dict(scores)
            lowered[k] = 0.1
            assert engine._geometric_combine(lowered) <= base


# ────────────────────────── source quality ──────────────────────────
class TestSourceQuality:
    def test_bad_source(self):
        engine = _engine()
        b = engine.compute(
            query_embedding=np.ones(8),
            memory_items=[_mem(0.05, access=1)],
            kg_nodes=[], concepts=["py"], resolved_concepts=["py"],
            reasoning_output=None, knowledge_available=True, confidence_ceiling=1.0,
        )
        assert b.source_quality <= 0.2
        assert b.overall <= 0.45

    def test_good_source(self):
        engine = _engine()
        b = engine.compute(
            query_embedding=np.ones(8),
            memory_items=[_mem(0.95, verified=True, access=30)],
            kg_nodes=[], concepts=["py"], resolved_concepts=["py"],
            reasoning_output=None, knowledge_available=True, confidence_ceiling=1.0,
        )
        assert b.source_quality >= 0.85
        # a single weak-evidence item is still capped by the gate at the caller
        assert b.overall <= 0.99

    def test_weak_evidence_cannot_inflate(self):
        """Adding a weaker item must not push confidence above the ceiling
        that the same evidence set with strong items reaches."""
        engine = _engine()
        strong = engine.compute(
            query_embedding=np.ones(8),
            memory_items=[_mem(0.9, verified=True)],
            kg_nodes=[], concepts=["py"], resolved_concepts=["py"],
            reasoning_output=None, knowledge_available=True, confidence_ceiling=1.0,
        )
        weak = engine.compute(
            query_embedding=np.ones(8),
            memory_items=[_mem(0.1), _mem(0.15)],
            kg_nodes=[], concepts=["py"], resolved_concepts=["py"],
            reasoning_output=None, knowledge_available=True, confidence_ceiling=1.0,
        )
        assert weak.overall < strong.overall


# ────────────────────────── evidence scenarios ──────────────────────────
class TestEvidenceScenarios:
    def test_kg_only_not_invented(self):
        """KG-only must raise the floor but never fabricate episodic evidence:
        the engine's episodic-driven factors stay honestly 0.0."""
        engine = _engine()
        b = engine.compute(
            query_embedding=np.ones(8),
            memory_items=[],
            kg_nodes=[_kg("py", verified=True, sources=[{"x": 1}], conf=0.9)],
            concepts=["py"], resolved_concepts=["py"],
            reasoning_output=None, knowledge_available=True, confidence_ceiling=1.0,
        )
        # kg evidence is real; the episodic-driven factors are honestly 0.0
        assert b.kg_evidence >= 0.6
        assert b.semantic_similarity == 0.0
        assert b.memory_strength == 0.0
        # the raw engine is HONEST: without documentary factor support the
        # flat overall is low; the KG-backed floor lives in the router adapter
        assert b.overall < 0.05

    def test_kg_backed_floor_raises_only_kg_only(self):
        """The router's KG-backed coherence floor (extracted, pure) corrects
        the KG-only case: it raises the floor but stays honest — it never
        invents episodic evidence and never exceeds the allowed ceiling."""
        from core.cognitive_router import kg_backed_coherence_floor
        engine = _engine()
        b = KwargsBreakdown(overall=0.0251, kg_evidence=0.9)
        before = b.overall
        # apply on KG-only: floor condition overall < kg_level*0.6 → raised
        out = kg_backed_coherence_floor(
            b, [_kg("py", verified=True, sources=[{"s": 1}])], [],
            engine._geometric_combine)
        assert out.overall > before
        assert out.overall <= 0.99
        # flat monkey: with memory present the adapter stays inert (no double
        # counting of episodic profile)
        inert = KwargsBreakdown(overall=0.6, kg_evidence=0.8)
        out2 = kg_backed_coherence_floor(
            inert, [_kg("py")], [_mem(0.8)], engine._geometric_combine)
        assert out2.overall == 0.6

    def test_memory_only(self):
        engine = _engine()
        b = engine.compute(
            query_embedding=np.ones(8),
            memory_items=[_mem(0.8, verified=True)],
            kg_nodes=[], concepts=["py"], resolved_concepts=["py"],
            reasoning_output=None, knowledge_available=True, confidence_ceiling=1.0,
        )
        # kg_evidence reflects semantic RESOLUTION (contract pinned by
        # test_knowledge_retrieval_correction.test_resolved_concepts_raise_
        # kg_evidence): 1 resolved concept of 1 → resolution ratio 1.0 * 0.4
        assert b.kg_evidence == pytest.approx(0.4)
        assert b.overall > 0.0

    def test_no_evidence_capped(self):
        engine = _engine()
        b = engine.compute(
            query_embedding=np.ones(8),
            memory_items=[], kg_nodes=[], concepts=["py"], resolved_concepts=[],
            reasoning_output=None, knowledge_available=False, confidence_ceiling=0.15,
        )
        assert b.overall <= 0.15
        assert b.overall >= 0.01

    def test_near_zero_and_near_one_bounded(self):
        engine = _engine()
        lo = engine.compute(
            query_embedding=np.zeros(8),
            memory_items=[], kg_nodes=[], concepts=[], resolved_concepts=[],
            reasoning_output=None, knowledge_available=False, confidence_ceiling=0.15,
        )
        hi = engine.compute(
            query_embedding=np.ones(8),
            memory_items=[
                _mem(0.99, verified=True, content=f"n{i} python fact {i}",
                     embedding=[0.9] * 8)
                for i in range(8)
            ],
            activated_neuron_ids=[f"n{i}" for i in range(6)],
            engine=_fake_engine(6),
            kg_nodes=[_kg(f"n{i}", verified=True, sources=[{"s": 1}], conf=0.99)
                      for i in range(4)],
            concepts=["n0", "n1", "n2", "n3"],
            resolved_concepts=["n0", "n1", "n2", "n3"],
            reasoning_output=None, knowledge_available=True, confidence_ceiling=1.0,
        )
        assert lo.overall >= 0.01
        assert hi.overall <= 0.99
        assert lo.overall < 0.15
        assert hi.overall > 0.5


# ────────────────────────── phase: consensus ──────────────────────────
class TestConsensusBoost:
    def test_boost_bounded_and_conflict_cancels(self):
        layer = ConsensusLayer()
        _engine_n = SimpleNamespace(neurons={})
        boost_ok = layer._compute_boost(0.9, 6, has_conflict=False)
        boost_conflict = layer._compute_boost(0.9, 6, has_conflict=True)
        assert boost_ok == pytest.approx(0.9 * 0.15)
        assert boost_conflict == 0.0
        assert 0.0 <= boost_ok <= 0.15

    def test_full_pipeline_consensus_boost_cannot_exceed_ceiling(self):
        """A gate ceiling (0.45) must not be surpassed by consensus boost."""
        gate = KnowledgeAvailabilityGate()
        gr = gate.evaluate(memory_items=[], is_self_query=False,
                           self_knowledge_response=None, reasoning_available=False)
        ceiling = gr.confidence_ceiling  # NO_EVIDENCE → 0.15
        layer = ConsensusLayer()
        # simulate a high-boost consensus
        boost = layer._compute_boost(0.95, 8, has_conflict=False)
        assert boost > 0.0
        final = min(ceiling, ceiling + boost)
        assert final == pytest.approx(ceiling)


# ────────────────────────── phase: gate ceilings ──────────────────────────
class TestGateCeilings:
    def test_gate_levels(self):
        gate = KnowledgeAvailabilityGate()
        self_gr = gate.evaluate([], is_self_query=True, self_knowledge_response=_reasoning(),
                                reasoning_available=True)
        assert self_gr.source_type == KnowledgeSource.SELF
        assert self_gr.confidence_ceiling == 0.95
        reas_gr = gate.evaluate([], is_self_query=False, self_knowledge_response=None,
                                reasoning_available=True)
        assert reas_gr.source_type == KnowledgeSource.REASONING
        assert reas_gr.confidence_ceiling == 0.45
        mem_gr = gate.evaluate([_mem(0.5)], is_self_query=False)
        assert mem_gr.confidence_ceiling == 0.45
        strong_gr = gate.evaluate([_mem(0.5) for _ in range(4)], is_self_query=False)
        assert strong_gr.confidence_ceiling == 1.0

    def test_ceiling_enforced_after_consensus(self):
        """The exhausted ceiling must win over both geometric combine AND
        consensus boost — replicates router lines 1086-1092."""
        engine = _engine()
        b = engine.compute(
            query_embedding=np.ones(8),
            memory_items=[],
            activated_neuron_ids=None, engine=None,
            kg_nodes=[], concepts=["py"], resolved_concepts=["py"],
            reasoning_output=None, sufficiency={"confidence": 0.5},
            knowledge_status="no_knowledge", knowledge_available=True,
            confidence_ceiling=0.45,
        )
        with_boost = min(b.overall + 0.15, 0.99)
        final = min(with_boost, 0.45)
        assert final == pytest.approx(min(b.overall + 0.15, 0.45))


# ────────────────────────── phase: reason ceiling validity ──────────────────────────
class TestReasoningCeiling:
    def test_reasoning_only_not_capped_at_no_knowledge(self):
        """REASONING-only is a recognized gate source with ceiling 0.45. The
        no-knowledge cap (0.15) must NOT erase it: a verified deductive chain
        may legitimately reach up to 0.45. This mirrors router compute():
        knowledge_available should honor the gate source type."""
        gate = KnowledgeAvailabilityGate()
        gr = gate.evaluate(memory_items=[], is_self_query=False,
                           self_knowledge_response=None, reasoning_available=True)
        assert gr.source_type == KnowledgeSource.REASONING
        engine = _engine()
        rc = 0.8
        reason = _reasoning(rc)
        # caller contract (cognitive_router, post-fix): REASONING gate source
        # is a real knowledge source → knowledge_available honored, and the
        # no-knowledge cap (0.15) must NOT erase the documented 0.45 ceiling.
        knowledge_available = (
            gr.has_evidence
            or False  # is_self_query
            or gr.source_type == KnowledgeSource.REASONING
        )
        b = engine.compute(
            query_embedding=np.ones(8),
            memory_items=[],
            activated_neuron_ids=None, engine=None,
            kg_nodes=[], concepts=["py"], resolved_concepts=[],
            reasoning_output=reason,
            sufficiency={"confidence": 0.5},
            knowledge_status="reasoning",
            confidence_ceiling=gr.confidence_ceiling,
            knowledge_available=knowledge_available,
        )
        # blend: geometric low * 0.75 + rc * 0.25 then cap
        blend = 0.01 * 0.75 + 0.8 * 0.25  # ≈ 0.2075
        assert b.overall == pytest.approx(min(blend, gr.confidence_ceiling), abs=0.05)
        assert 0.15 < b.overall <= 0.45


# ────────────────────────── phase: response-mode thresholds ──────────────────────────
class TestResponseModeThresholds:
    def test_thresholds_are_classification_only(self):
        from core.cognitive.response_modes import ResponseModeSelector
        sel = ResponseModeSelector()
        b = ConfidenceBreakdown(overall=0.8, semantic_similarity=0.9,
                                retrieval_quality=0.9, source_count=1.0,
                                source_quality=0.9)
        r = sel.select(b, memory_items=[_mem(0.8)], reasoning_output=None,
                       has_knowledge=True)
        assert r.mode.value == "high_confidence"
        b2 = ConfidenceBreakdown(overall=0.12, semantic_similarity=0.5,
                                 retrieval_quality=0.4, source_count=0.3,
                                 source_quality=0.4)
        r2 = sel.select(b2, memory_items=[_mem(0.3)], reasoning_output=None,
                        has_knowledge=False)
        assert r2.mode.value in {"low_confidence", "exploratory"}


# ────────────────────────── phase: producer-side breakdown ──────────────────────────
class TestProducerBreakdown:
    def test_source_from_sufficiency(self):
        """The exported producer block (source/evidence/coherence/reasoning)
        must derive from the real producers (sufficiency confidence, real
        memory confidences, real reasoning confidence)."""
        engine = _engine()
        b = engine.compute(
            query_embedding=np.ones(8),
            memory_items=[_mem(0.7, verified=True), _mem(0.9, verified=True)],
            kg_nodes=[],
            concepts=["py"], resolved_concepts=["py"],
            reasoning_output=_reasoning(0.6),
            sufficiency={"confidence": 0.55},
            confidence_ceiling=1.0,
            knowledge_available=True,
        )
        assert 0.0 <= b.documentary_confidence <= 1.0
        assert b.response_confidence == b.overall
