"""FASE 5.3.A — FileKnowledgeRouter routing audit.

Requirements:
  * flag OFF (default, KNOWLEDGE_PIPELINE_UPLOAD_ENABLED=false) → behaviour
    identical to pre-FASE-5.2 legacy upload pipeline;
  * flag ON → routing changes only the *path*, never the response contract.

Both must return the same result shape (success, concepts_extracted,
candidates_submitted, candidates_validated, ...) so consumers are agnostic.
"""
from __future__ import annotations

import os

import pytest

from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.fase52 import (
    KNOWLEDGE_PIPELINE,
    LEGACY_UPLOAD_PIPELINE,
    FileKnowledgeRouter,
    feature_flag_enabled,
)
from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine

DOC = """# Trading Strategy
A momentum strategy buys assets that have recently exhibited strong upward
price movement. The strategy uses a lookback window of 20 days.
"""

RESULT_KEYS = {
    "success", "concepts_extracted", "entities_extracted",
    "provenance_records", "candidates_submitted", "candidates_validated",
    "candidates_duplicated", "nodes_ingested", "error",
}


@pytest.fixture(autouse=True)
def _clean_flag():
    saved = os.environ.get("KNOWLEDGE_PIPELINE_UPLOAD_ENABLED")
    os.environ.pop("KNOWLEDGE_PIPELINE_UPLOAD_ENABLED", None)
    yield
    if saved is not None:
        os.environ["KNOWLEDGE_PIPELINE_UPLOAD_ENABLED"] = saved
    else:
        os.environ.pop("KNOWLEDGE_PIPELINE_UPLOAD_ENABLED", None)


def test_flag_default_is_off():
    os.environ.pop("KNOWLEDGE_PIPELINE_UPLOAD_ENABLED", None)
    assert feature_flag_enabled() is False


def test_flag_off_matches_legacy_contract():
    os.environ["KNOWLEDGE_PIPELINE_UPLOAD_ENABLED"] = "false"
    kae = KnowledgeAcquisitionEngine(knowledge_graph=EnhancedKnowledgeGraph())
    r = FileKnowledgeRouter()
    assert r.mode() == LEGACY_UPLOAD_PIPELINE
    res = r.process(content=DOC, filename="doc_r.py", acquisition=kae)
    assert res.get("success") is True
    # Legacy contract keys — identical to pre-5.2 pipeline output.
    assert RESULT_KEYS.issubset(res.keys())
    # No candidate chain in legacy mode.
    assert res.get("candidates_submitted", 0) == 0


def test_flag_on_keeps_same_contract():
    os.environ["KNOWLEDGE_PIPELINE_UPLOAD_ENABLED"] = "true"
    kae = KnowledgeAcquisitionEngine(knowledge_graph=EnhancedKnowledgeGraph())
    r = FileKnowledgeRouter()
    assert r.mode() == KNOWLEDGE_PIPELINE
    res = r.process(content=DOC, filename="doc_r.py", acquisition=kae)
    assert res.get("success") is True
    # The contract is identical (same keys), only the path differs.
    assert RESULT_KEYS.issubset(res.keys())


def test_flag_on_changes_path_not_contract():
    """Same keys for both modes; only the routing/path differs."""
    os.environ["KNOWLEDGE_PIPELINE_UPLOAD_ENABLED"] = "false"
    kae_legacy = KnowledgeAcquisitionEngine(knowledge_graph=EnhancedKnowledgeGraph())
    legacy = FileKnowledgeRouter().process(
        content=DOC, filename="doc_r.py", acquisition=kae_legacy)

    os.environ["KNOWLEDGE_PIPELINE_UPLOAD_ENABLED"] = "true"
    kae_new = KnowledgeAcquisitionEngine(knowledge_graph=EnhancedKnowledgeGraph())
    new = FileKnowledgeRouter().process(
        content=DOC, filename="doc_r.py", acquisition=kae_new)

    assert set(legacy.keys()) == set(new.keys())
    # The knowledge path actually submits candidates; legacy does not.
    assert new.get("candidates_submitted", 0) > 0
    assert legacy.get("candidates_submitted", 0) == 0
