"""S6 — argumentative generator cites the real reasoning trace.

Every inference produced by the reasoning engine is rendered as a premise line
that quotes the conclusion, justification level, confidence, the supporting
premise text and the resolved KG source label (differential vs opaque LLM).
"""
from core.argumentative_text_generator import ArgumentativeTextGenerator
from core.reasoning_engine import Inference, ReasoningTrace


class _Node:
    def __init__(self, label):
        self.label = label
        self.description = None
        self.id = label


class _FakeKG:
    def __init__(self):
        self.nodes = {"n1": _Node("Python"), "n2": _Node("linguaggio")}


class _FakeReasoner:
    def __init__(self, inferences):
        self._infs = inferences

    def reason(self, question, context=None):
        return ReasoningTrace(
            id="t1", query=question,
            inferences=self._infs,
            final_conclusion="è un linguaggio",
            overall_confidence=0.8,
        )


def _gen(reasoner=None, kg=None):
    return ArgumentativeTextGenerator(
        memory=None, reasoning_engine=reasoner, knowledge_graph=kg)


def test_deduction_cites_type_level_confidence():
    inf = Inference(id="i1", conclusion="Python è un linguaggio interpretato",
                    reasoning_type="deduction", premises=["Python is_a linguaggio"],
                    confidence=0.87, justification_level="SUPPORTED",
                    source_ids=["n1", "n2"])
    g = _gen(reasoner=_FakeReasoner([inf]), kg=_FakeKG())
    out = g.generate("cos'è python", _embed())
    assert len(out["deductions"]) == 1
    d = out["deductions"][0]
    assert "deduction" in d
    assert "SUPPORTED" in d
    assert "0.87" in d
    assert "Python è un linguaggio interpretato" in d


def test_premise_and_source_label_cited():
    inf = Inference(id="i1", conclusion="x",
                    reasoning_type="induction", premises=["Python è un linguaggio"],
                    confidence=0.6, justification_level="PARTIAL",
                    source_ids=["n1"])
    g = _gen(reasoner=_FakeReasoner([inf]), kg=_FakeKG())
    out = g.generate("python", _embed())
    d = out["deductions"][0]
    assert "premessa: Python è un linguaggio" in d
    assert "fonte: Python" in d


def test_reasoning_trace_surfaced_in_structure():
    inf = Inference(id="i1", conclusion="c",
                    reasoning_type="analogy", premises=["a ∝ b"],
                    confidence=0.5, justification_level="SPECULATIVE",
                    source_ids=[])
    g = _gen(reasoner=_FakeReasoner([inf]), kg=None)
    out = g.generate("domanda", _embed())
    assert out["reasoning_trace"] == out["deductions"]
    assert out["reasoning_trace"][0].startswith("analogy")


def test_missing_reasoner_returns_empty_trace():
    g = _gen(reasoner=None)
    out = g.generate("domanda", _embed())
    assert out["deductions"] == []
    assert out["reasoning_trace"] == []


def test_source_fallback_to_raw_ids():
    inf = Inference(id="i1", conclusion="c",
                    reasoning_type="deduction", premises=[],
                    confidence=0.5, justification_level="OK",
                    source_ids=["zz9"])
    g = _gen(reasoner=_FakeReasoner([inf]), kg=None)
    out = g.generate("x", _embed())
    assert "fonte: zz9" in out["deductions"][0]


def _embed():
    import numpy as np
    return np.zeros(8)
