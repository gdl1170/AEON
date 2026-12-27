"""F-07: the /ask retrieval stage forwards the question text to the memory.

The lexical relevance signal needs the query text; a memory that does not
accept ``query_text`` (test doubles, legacy stores) keeps working unchanged.
"""

from __future__ import annotations

import numpy as np

from core.application.retrieval_stage import RetrievalStage
from models.state import QuestionAnalysis


class _Item:
    content = "memoria"
    embedding = np.ones(4)


class _QueryAwareMemory:
    def __init__(self):
        self.seen = []

    def retrieve(self, embedding, top_k=5, query_text=None):
        self.seen.append((top_k, query_text))
        return [_Item()]


class _LegacyMemory:
    def __init__(self):
        self.calls = 0

    def retrieve(self, embedding, top_k=5):
        self.calls += 1
        return [_Item()]


class _Engine:
    neurons = {"n1": object()}

    def process_question(self, embedding):
        return np.zeros(4)

    def update_neuron_specializations(self, question_type, embedding):
        return None


def _stage():
    return RetrievalStage(lambda comp, exc, **kw: None)


def _run(stage, memory):
    return stage.run(
        q="Che cos'è Python?",
        embedding=np.ones(4),
        ctx_raw=None,
        memory=memory,
        memory_retrieval=None,
        engine=_Engine(),
        request_ctx=None,
        publish_event=lambda *a, **k: None,
        detect_question_type=lambda q: "knowledge",
        question_analysis_cls=QuestionAnalysis,
    )


def test_retrieval_stage_passes_question_text_to_query_aware_memory():
    memory = _QueryAwareMemory()
    out = _run(_stage(), memory)
    assert memory.seen == [(5, "Che cos'è Python?")]
    assert len(out.memory_items) == 1


def test_retrieval_stage_keeps_supporting_legacy_retrieve_signature():
    memory = _LegacyMemory()
    out = _run(_stage(), memory)
    assert memory.calls == 1
    assert len(out.memory_items) == 1
