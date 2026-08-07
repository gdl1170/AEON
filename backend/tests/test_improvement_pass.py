"""Tests for the surgical improvement pass (P0/P0.5/P1 fixes):

- AEONObservatory replay/compare/explain/export methods (previously missing,
  called by endpoints that therefore 500'd).
- ReasoningEngine honesty: an empty/insufficient-source trace is explicit.
- Web/external claims are never auto-"verified" by consolidation.
"""

from __future__ import annotations

import time

import numpy as np

from core.concept_formation_engine import FormedConcept
from core.concept_merger import ConceptMerger
from core.concept_validator import ConceptValidator
from core.evolutionary_memory import ConsolidatedMemory, KnowledgeItem
from core.observatory import AEONObservatory
from core.reasoning_engine import ReasoningEngine


# ── Observatory: replay / compare / explain / export ─────────────────────

def test_observatory_build_replay_explicit_unavailable():
    obs = AEONObservatory()
    res = obs.build_replay("missing_response_id")
    assert res["replay_available"] is False
    assert res["events"] == []


def test_observatory_build_replay_finds_related_events():
    obs = AEONObservatory()
    obs.record_event(
        component="cognitive", event_type="answer_generated",
        metadata={"response_id": "resp_123"},
    )
    res = obs.build_replay("resp_123")
    assert res["replay_available"] is True
    assert len(res["events"]) == 1


def test_observatory_compare_snapshots():
    obs = AEONObservatory()
    a = obs.record_snapshot("one", {"memory": {"total_items": 10}})
    b = obs.record_snapshot("two", {"memory": {"total_items": 25}})
    res = obs.compare_snapshots(a, b)
    assert res["valid"] is True
    diff = res["component_diffs"][0]
    assert diff["component"] == "memory"
    assert diff["changes"][0]["before"] == 10
    assert diff["changes"][0]["after"] == 25

    missing = obs.compare_snapshots("nope_a", "nope_b")
    assert missing["valid"] is False
    assert "nope_a" in missing["error"]


def test_observatory_explain_change_and_cei():
    obs = AEONObservatory()
    res = obs.explain_change("no_such_component")
    assert res["available"] is False

    res2 = obs.explain_cei_change()
    assert res2["available"] is False

    obs.compute_cei({"components": {}})
    obs.compute_cei({"components": {
        "knowledge_graph": {"total_nodes": 100},
        "evolutionary_memory": {"total_items": 500},
    }})
    history = obs.get_cei_history()
    assert len(history) >= 2

    explain = obs.explain_cei_change()
    assert explain["available"] is True
    assert explain["trend"] in ("growing", "declining", "stable")
    assert explain["to_value"] > 0


def test_observatory_export_json_and_csv():
    obs = AEONObservatory()
    obs.record_snapshot("one", {"memory": {"total_items": 5}})
    j = obs.export_json("full")
    assert '"snapshots"' in j
    assert '"trajectories"' in j

    c = obs.export_csv("events")
    header = c.splitlines()[0]
    assert "timestamp,component" in header


# ── Reasoning engine: explicit no-inference state ─────────────────────────

def test_reasoning_trace_insufficient_sources_is_explicit():
    engine = ReasoningEngine(embed_fn=lambda x: np.zeros(384))
    trace = engine.reason("domanda senza sorgenti")
    assert trace.final_conclusion is None
    assert trace.overall_confidence == 0.0
    assert trace.inference_available is False
    assert trace.status == "insufficient_sources"
    assert trace.conclusion is None
    d = trace.to_dict()
    assert d["status"] == "insufficient_sources"
    assert d["inference_available"] is False
    assert d["confidence"] == 0.0


# ── Concept merger: self-merge / duplicate-id guard (regression) ─────────

def test_merge_candidates_duplicate_object_does_not_hang():
    """Raw duplicate concepts produced the same FormedConcept object twice;
    merging it with itself looped forever in merge(). Now it must terminate."""
    def mk(label, i):
        return FormedConcept(
            label=label, id=f"id_{i}", embedding=np.zeros(384),
            properties={}, relations=[], origin_events=[
                {"type": "test", "time": time.time(), "source_id": "s", "context": label},
            ],
            confidence=0.5, stability=0.5, age=1, language_labels={"it": label},
            historical_versions=[], formed_at=time.time(), last_updated=time.time(),
        )
    same = mk("aeon", 7)
    cm = ConceptMerger(embed_fn=lambda x: np.zeros(384))
    merged = cm.merge_candidates([mk("hello", 1), same, same])
    assert len(merged) >= 2


def test_merge_self_is_noop():
    cm = ConceptMerger(embed_fn=lambda x: np.zeros(384))
    c = FormedConcept(
        label="x", id="x1", embedding=np.zeros(384), properties={}, relations=[],
        origin_events=[{"type": "t", "time": time.time(), "source_id": "s", "context": "x"}],
        confidence=0.5, stability=0.5, age=1, language_labels={"it": "x"},
        historical_versions=[], formed_at=time.time(), last_updated=time.time(),
    )
    assert cm.merge(c, c) is c
    assert len(c.origin_events) == 1


# ── Memory trust: external claims never auto-verified ─────────────────────

def _make_item(item_id: str, knowledge_state: str) -> KnowledgeItem:
    return KnowledgeItem(
        id=item_id, content="contenuto",
        embedding=np.zeros(384), confidence=0.9,
        creation_time=time.time(), last_access=time.time(),
        access_count=5, source="http://external.example",
        verified=False, knowledge_state=knowledge_state,
    )


def test_external_claim_not_verified_by_consolidation():
    mem = ConsolidatedMemory(n_dims=384)
    item = _make_item("w1", knowledge_state="external_claim")
    mem.consolidate(item, frequency_bonus=1.0, importance=0.9)
    assert item.verified is False


def test_normal_item_verified_by_consolidation():
    mem = ConsolidatedMemory(n_dims=384)
    item = _make_item("n1", knowledge_state="observation")
    mem.consolidate(item, frequency_bonus=1.0, importance=0.9)
    assert item.verified is True


def test_external_claim_not_verified_by_advanced_consolidation():
    mem = ConsolidatedMemory(n_dims=384)
    item = _make_item("w2", knowledge_state="external_claim")
    mem.advanced_consolidation(item, access_frequency=1.0, importance_score=0.9,
                               historical_significance=0.9)
    assert item.verified is False
