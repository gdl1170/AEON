"""SynthesisOrchestrator knowledge-gate tests (spec v6.0 s.13).

Document/web retrieval enters ONLY when internal knowledge is missing
or insufficient. Strong internal memory → no blind external retrieval.
"""

import numpy as np
import pytest

from core.cognitive_engine import CognitiveEngine
from core.evolutionary_memory import KnowledgeItem
from core.file_parser import FileParser
from core.synthesis_orchestrator import (
    INTERNAL_KNOWLEDGE_MIN_STRENGTH,
    SynthesisOrchestrator,
)
from models.state import QuestionAnalysis


class _ChunksFile:
    def __init__(self, name):
        self.original_name = name
        self.chunks = ["contenuto del file esterno su un argomento sconosciuto abc"]

    def get_embedding(self, embed_fn, i):
        return embed_fn(self.chunks[i])


def _memory_with_item(confidence):
    memory = type("M", (), {
        "ephemeral": type("E", (), {"search": lambda *a, **kw: []})(),
        "consolidated": type("C", (), {
            "search": lambda *a, **kw: [KnowledgeItem(
                id="k1",
                content="Q: python A: python è un linguaggio",
                embedding=np.zeros(8), confidence=confidence,
                creation_time=0, last_access=0, access_count=5,
                source="test", verified=True,
            )],
        })(),
    })()
    return memory


class TestOrchestratorGate:
    def test_internal_knowledge_strength(self):
        engine = CognitiveEngine(5)
        orch = SynthesisOrchestrator(engine, _memory_with_item(0.8), FileParser())
        items = orch._retrieve_relevant_memory(np.zeros(8), top_k=5)
        assert orch._internal_knowledge_strength(items) >= 0.7

    def test_empty_memory_strength_zero(self):
        engine = CognitiveEngine(5)
        memory = type("M", (), {
            "ephemeral": type("E", (), {"search": lambda *a, **kw: []})(),
            "consolidated": type("C", (), {"search": lambda *a, **kw: []})(),
        })()
        orch = SynthesisOrchestrator(engine, memory, FileParser())
        assert orch._internal_knowledge_strength([]) == 0.0

    def test_strong_internal_skips_external_retrieval(self):
        engine = CognitiveEngine(5)
        orch = SynthesisOrchestrator(engine, _memory_with_item(0.8), FileParser())
        calls = {"file": 0, "web": 0}
        original_file = orch._retrieve_file_knowledge
        original_web = orch._process_web_results

        def fake_file(embedding):
            calls["file"] += 1
            return original_file(embedding)

        def fake_web(results, embedding):
            calls["web"] += 1
            return original_web(results, embedding)

        orch._retrieve_file_knowledge = fake_file
        orch._process_web_results = fake_web
        analysis = QuestionAnalysis.from_text("python", np.zeros(8))
        orch.synthesize(analysis, "python è un linguaggio", 0.8, 0.1)
        assert calls["file"] == 0
        assert calls["web"] == 0

    def test_weak_internal_still_retrieves_external(self):
        engine = CognitiveEngine(5)
        orch = SynthesisOrchestrator(engine, _memory_with_item(0.2), FileParser())
        calls = {"file": 0}
        original_file = orch._retrieve_file_knowledge

        def fake_file(embedding):
            calls["file"] += 1
            return original_file(embedding)

        orch._retrieve_file_knowledge = fake_file
        analysis = QuestionAnalysis.from_text("argomento sconosciuto abc", np.zeros(8))
        orch.synthesize(analysis, "non so", 0.3, 0.6)
        assert calls["file"] == 1

    def test_threshold_constant(self):
        assert 0.0 < INTERNAL_KNOWLEDGE_MIN_STRENGTH <= 1.0
