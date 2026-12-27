"""FASE 5.2 — Feature flag pipeline routing (5.2.C).

`FileKnowledgeRouter.route()` decides which pipeline to use:

  * default  -> LEGACY_UPLOAD_PIPELINE (behaviour identical to today)
  * enabled  -> KNOWLEDGE_PIPELINE (extract -> candidate -> validate -> KAE
    -> KG -> KnowledgeState)

Controlled by the environment feature flag
`KNOWLEDGE_PIPELINE_UPLOAD_ENABLED`. Both modes must remain functional.
"""
from __future__ import annotations

import os

import pytest

from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.fase52 import (
    KNOWLEDGE_PIPELINE,
    LEGACY_UPLOAD_PIPELINE,
    FileKnowledgeRouter,
)
from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine

DOC = """# Trading Strategy
A momentum strategy buys assets that have recently exhibited strong upward
price movement. The strategy uses a lookback window of 20 days.
"""


@pytest.fixture(autouse=True)
def _clean_flag():
    saved = os.environ.get("KNOWLEDGE_PIPELINE_UPLOAD_ENABLED")
    os.environ.pop("KNOWLEDGE_PIPELINE_UPLOAD_ENABLED", None)
    yield
    if saved is not None:
        os.environ["KNOWLEDGE_PIPELINE_UPLOAD_ENABLED"] = saved
    else:
        os.environ.pop("KNOWLEDGE_PIPELINE_UPLOAD_ENABLED", None)


def test_default_route_is_legacy_pipeline():
    r = FileKnowledgeRouter()
    assert r.mode() == LEGACY_UPLOAD_PIPELINE


def test_route_returns_legacy_when_flag_false():
    os.environ["KNOWLEDGE_PIPELINE_UPLOAD_ENABLED"] = "false"
    r = FileKnowledgeRouter()
    assert r.mode() == LEGACY_UPLOAD_PIPELINE


def test_route_returns_knowledge_pipeline_when_flag_true():
    os.environ["KNOWLEDGE_PIPELINE_UPLOAD_ENABLED"] = "true"
    r = FileKnowledgeRouter()
    assert r.mode() == KNOWLEDGE_PIPELINE


def test_knowledge_pipeline_runs_full_chain():
    os.environ["KNOWLEDGE_PIPELINE_UPLOAD_ENABLED"] = "true"
    kae = KnowledgeAcquisitionEngine(knowledge_graph=EnhancedKnowledgeGraph())
    r = FileKnowledgeRouter()
    res = r.process(
        content=DOC, filename="routed_doc.py",
        acquisition=kae,
    )
    assert res.get("success") is True
    # Full chain: candidates submitted AND validated into the KG.
    assert res.get("candidates_submitted", 0) > 0
    assert res.get("candidates_validated", 0) > 0
    assert len(kae._kg.nodes) > 0


def test_legacy_pipeline_unchanged():
    os.environ.pop("KNOWLEDGE_PIPELINE_UPLOAD_ENABLED", None)
    kae = KnowledgeAcquisitionEngine(knowledge_graph=EnhancedKnowledgeGraph())
    r = FileKnowledgeRouter()
    res = r.process(
        content=DOC, filename="routed_doc.py",
        acquisition=kae,
    )
    assert res.get("success") is True
