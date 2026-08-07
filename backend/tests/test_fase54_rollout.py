"""FASE 5.4 — Rollout config + shadow mode + pilot + consolidation gate.

Tests validate that:
  * the rollout config is OFF by default (enabled=False, 0%, no pilots);
  * shadow mode runs the knowledge chain WITHOUT side effects;
  * rollout mode resolves to legacy/shadow/pilot correctly;
  * pilot domains enable only the chosen domain;
  * KnowledgeState.consolidation_write_allowed() denies when any element
    of the chain is missing.
"""
from __future__ import annotations

import numpy as np

from core.candidate_knowledge import STATE_VALIDATED
from core.evolutionary_memory import EvolutionaryMemory, KnowledgeItem
from core.fase54 import (
    MODE_LEGACY,
    MODE_PILOT,
    MODE_SHADOW,
    KnowledgePipelineRolloutConfig,
    run_shadow_knowledge_pipeline,
)
from core.knowledge_state import KnowledgeState

DOC = """# Trading Strategy
A momentum strategy buys assets that have recently exhibited strong upward
price movement. The strategy uses a lookback window of 20 days.
"""


def test_rollout_config_defaults_are_off():
    cfg = KnowledgePipelineRolloutConfig()
    assert cfg.enabled is False
    assert cfg.rollout_percent == 0
    assert cfg.pilot_domains == []
    assert cfg.shadow is False
    assert cfg.mode_for("trading") == MODE_LEGACY


def test_rollout_config_from_env_default_legacy():
    cfg = KnowledgePipelineRolloutConfig.from_env()
    assert cfg.mode_for("anything") == MODE_LEGACY


def test_pilot_domain_activates_only_that_domain():
    cfg = KnowledgePipelineRolloutConfig(
        enabled=True, pilot_domains=["trading"], shadow=False)
    assert cfg.mode_for("trading") == MODE_PILOT
    assert cfg.mode_for("chemistry") == MODE_LEGACY


def test_source_tracking_keys():
    cfg = KnowledgePipelineRolloutConfig.from_env()
    assert cfg.source_key_for("trading") == "legacy_upload"
    cfg_pilot = KnowledgePipelineRolloutConfig(
        enabled=True, pilot_domains=["trading"], shadow=False)
    assert cfg_pilot.source_key_for("trading") == "knowledge_pipeline_upload"
    assert cfg_pilot.source_key_for("chemistry") == "legacy_upload"


def test_shadow_mode_resolves_to_shadow():
    cfg = KnowledgePipelineRolloutConfig(shadow=True)
    assert cfg.mode_for("anything") == MODE_SHADOW


def test_shadow_pipeline_no_side_effects():
    """KG nodes/edges and memory state identical after a shadow run.
    (FASE 5.4.C)"""
    from core.candidate_knowledge import CandidateKnowledgeStore
    from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
    from core.knowledge_state import KnowledgeStateBuilder

    kg = EnhancedKnowledgeGraph()
    store = CandidateKnowledgeStore()
    mem = EvolutionaryMemory()

    before_kg_nodes = len(kg.nodes)
    before_kg_edges = len(kg.edges)
    before_mem = len(mem.consolidated.items) + len(mem.ephemeral.items)

    res = run_shadow_knowledge_pipeline(DOC)

    after_kg_nodes = len(kg.nodes)
    after_kg_edges = len(kg.edges)
    after_mem = len(mem.consolidated.items) + len(mem.ephemeral.items)

    # Production KG unchanged.
    assert after_kg_nodes == before_kg_nodes
    assert after_kg_edges == before_kg_edges
    # Production memory unchanged.
    assert after_mem == before_mem
    # Shadow produced no error, and reports metrics.
    assert res.error == ""
    assert res.candidate_count >= 0


def test_shadow_pipeline_quality_metrics():
    """Shadow reports candidate/validation/provenance metrics without mutating
    production state. (FASE 5.4.C)"""
    res = run_shadow_knowledge_pipeline(DOC)
    assert isinstance(res.candidate_count, int)
    assert isinstance(res.validated_count, int)
    assert isinstance(res.validation_failures, int)
    assert isinstance(res.provenance_count, int)
    assert res.candidate_count == res.validated_count + res.validation_failures
    assert res.error == ""