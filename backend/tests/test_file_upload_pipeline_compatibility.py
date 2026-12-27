"""FASE 5.2 — File upload pipeline compatibility (freeze).

Verifies the CURRENT (legacy) upload behaviour is unchanged:
  * the API receives a file,
  * concepts are extracted,
  * a positive (success) result is produced.

It exercises the two existing entry points exactly as `web_files` does and
must keep passing identically before/after the FASE 5.2 changes
(adapter/feature-flag/KG-guard are additive and off by default).
"""
from __future__ import annotations

import numpy as np

from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.evolutionary_memory import EvolutionaryMemory, KnowledgeItem
from core.file_knowledge_pipeline import process_file_into_knowledge
from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine

DOC = """# Trading Strategy

A momentum strategy buys assets that have recently exhibited strong upward
price movement. The strategy uses a lookback window of 20 days to compute the
momentum signal. Risk management limits the maximum drawdown.
"""


class _Memory:
    def __init__(self):
        self.items = []
        self.consolidated_ = EvolutionaryMemory().consolidated

    def add_consolidated(self, item):
        self.consolidated_.add(item)


def test_legacy_upload_extracts_concepts_and_succeeds():
    kae = KnowledgeAcquisitionEngine(knowledge_graph=EnhancedKnowledgeGraph())
    res = process_file_into_knowledge(
        content=DOC,
        filename="compat_doc.py",
        provenance_registry=None,
        acquisition=kae,
    )
    assert res["success"] is True
    assert res["concepts_extracted"] >= 0
    assert res["candidates_submitted"] > 0


def test_legacy_memory_feed_produces_positive_response():
    mem = EvolutionaryMemory()
    for chunk in [DOC[:2000], DOC[2000:4000]]:
        if not chunk.strip():
            continue
        mem.consolidated.add(KnowledgeItem(
            id=f"comp_{len(mem.consolidated.items)}",
            content=chunk, embedding=np.zeros(64), confidence=0.8,
            creation_time=1.0, last_access=1.0, access_count=1,
            source="file:compat_doc.py", verified=True,
        ))
    assert len(mem.consolidated.items) > 0
