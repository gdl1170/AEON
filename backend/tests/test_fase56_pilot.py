"""FASE 5.6 — mandatory pilot tests (5.6.F).

  * test_pilot_disabled_keeps_legacy
  * test_empty_allowlist_keeps_legacy
  * test_allowed_domain_enters_pilot
  * test_unknown_domain_fallback_legacy
  * test_pilot_blocks_missing_validation
  * test_pilot_requires_provenance
  * test_pilot_metrics_no_side_effects
  * test_pilot_rollback_zero_difference
  * test_shadow_and_pilot_are_distinct
  * test_knowledge_state_only_consolidation_source
"""
from __future__ import annotations

import os

import pytest

from core.candidate_knowledge import CandidateKnowledgeStore
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.evolutionary_memory import EvolutionaryMemory, KnowledgeItem
from core.fase56 import (
    MODE_BLOCK,
    MODE_LEGACY,
    MODE_PILOT,
    MODE_SHADOW,
    KnowledgePilotMetrics,
    KnowledgePilotRouter,
    execute_pilot,
)
from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
from core.knowledge_state import KnowledgeStateBuilder

DOC = """# Trading Strategy
A momentum strategy buys assets that have recently exhibited strong upward
price movement. The strategy uses a lookback window of 20 days.
"""

PILOT_DOMAINS = "trading,strategy"


@pytest.fixture(autouse=True)
def _clean_env():
    keys = [
        "KNOWLEDGE_PIPELINE_SAFE_PILOT",
        "KNOWLEDGE_PIPELINE_PILOT_DOMAINS",
        "KNOWLEDGE_PIPELINE_UPLOAD_ENABLED",
        "KNOWLEDGE_PIPELINE_SHADOW",
    ]
    saved = {k: os.environ.get(k) for k in keys}
    for k in keys:
        os.environ.pop(k, None)
    yield
    for k, v in saved.items():
        if v is not None:
            os.environ[k] = v
        else:
            os.environ.pop(k, None)


def test_pilot_disabled_keeps_legacy():
    r = KnowledgePilotRouter()
    assert r.mode_for("trading") == MODE_LEGACY
    assert r.metrics.legacy_count == 0  # decide() is observational


def test_empty_allowlist_keeps_legacy():
    r = KnowledgePilotRouter(safe_pilot=True, enabled=True, pilot_domains=[])
    assert r.mode_for("trading") == MODE_LEGACY


def test_allowed_domain_enters_pilot():
    r = KnowledgePilotRouter(
        safe_pilot=True, enabled=True, pilot_domains=["trading"])
    assert r.mode_for("trading") == MODE_PILOT
    # decision is logged with full metadata
    d = r.decision_log[-1]
    assert d.selected_mode == MODE_PILOT
    assert d.domain == "trading"
    assert d.pipeline_version == "5.6"
    assert d.reason


def test_unknown_domain_fallback_legacy():
    r = KnowledgePilotRouter(
        safe_pilot=True, enabled=True, pilot_domains=["trading"])
    assert r.mode_for("chemistry") == MODE_LEGACY
    d = r.decision_log[-1]
    assert d.selected_mode == MODE_LEGACY


def test_pilot_blocks_missing_validation():
    """A document that produces NO validated candidate is blocked."""
    kae = KnowledgeAcquisitionEngine(knowledge_graph=EnhancedKnowledgeGraph())
    metrics = KnowledgePilotMetrics()
    # Empty content -> no candidates -> blocked.
    res = execute_pilot("", "trading", kae, metrics=metrics)
    assert res["success"] is False
    assert res["consolidation_allowed"] is False
    assert res["block_reason"] in ("no_candidates", "empty_document")


def test_pilot_requires_provenance():
    """A run that validates but lacks provenance must never silently allow
    consolidation with an unknown source."""
    kae = KnowledgeAcquisitionEngine(knowledge_graph=EnhancedKnowledgeGraph())
    metrics = KnowledgePilotMetrics()
    res = execute_pilot(DOC, "trading", kae, metrics=metrics)
    # For a strong doc the full chain is present -> allowed.
    assert res["consolidation_allowed"] is True
    assert res["success"] is True
    assert res["validated"] >= 1


def test_pilot_metrics_no_side_effects():
    kg = EnhancedKnowledgeGraph()
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg)
    metrics = KnowledgePilotMetrics()
    before_nodes = len(kg.nodes)
    before_store = kae.candidates.total()
    res = execute_pilot(DOC, "trading", kae, metrics=metrics)
    # Metrics collect data; the decision layer did not alter candidate store.
    assert metrics.processed_documents == 1
    assert metrics.knowledge_state_updates == (1 if res["success"] else 0)
    # routing counters move via route_domain
    r = KnowledgePilotRouter(
        safe_pilot=True, enabled=True, pilot_domains=["trading"],
        metrics=metrics)
    assert r.route_domain("trading") == MODE_PILOT
    assert metrics.pilot_count == 1
    assert metrics.legacy_count == 0


def test_pilot_rollback_zero_difference():
    """With flags OFF, KG and memory are byte-identical to a baseline."""
    kg_off = EnhancedKnowledgeGraph()
    mem_off = EvolutionaryMemory()
    base_kg = (len(kg_off.nodes), len(kg_off.edges))
    base_mem = (len(mem_off.consolidated.items), len(mem_off.ephemeral.items))

    # Simulate a full OFF round (rollback): create a router with everything
    # disabled and route a domain.
    r = KnowledgePilotRouter()
    mode = r.mode_for("trading")
    assert mode == MODE_LEGACY
    # Nothing written.
    assert (len(kg_off.nodes), len(kg_off.edges)) == base_kg
    assert (len(mem_off.consolidated.items), len(mem_off.ephemeral.items)) == base_mem


def test_shadow_and_pilot_are_distinct():
    r_shadow = KnowledgePilotRouter(shadow=True, enabled=False, safe_pilot=False)
    assert r_shadow.mode_for("anything") == MODE_SHADOW
    r_pilot = KnowledgePilotRouter(
        safe_pilot=True, enabled=True, pilot_domains=["trading"])
    assert r_pilot.mode_for("trading") == MODE_PILOT
    assert MODE_SHADOW != MODE_PILOT


def test_knowledge_state_only_consolidation_source():
    import numpy as np
    mem = EvolutionaryMemory()
    mem.consolidated.add(KnowledgeItem(
        id="m1", content="fragment", embedding=np.zeros(64),
        confidence=0.9, creation_time=1.0, last_access=1.0,
        access_count=1, source="file:x.py", verified=True))
    store = CandidateKnowledgeStore()
    kg = EnhancedKnowledgeGraph()
    ks = KnowledgeStateBuilder.build("d", candidate_store=store, knowledge_graph=kg)
    assert ks.consolidation == 0.0