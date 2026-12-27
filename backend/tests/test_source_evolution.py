"""Source → Knowledge Evolution & Dynamic Provenance.

Invariants covered (I-SOURCE-1..10) on top of the Source Continuum:

- I-SOURCE-1: every source artifact carries a persistent lifecycle state
  (received → segmented → … → consolidated) derived from real segment states.
- I-SOURCE-2: unprocessed != rejected; rejected material is never deleted.
- I-SOURCE-3: SourceCoverageReport figures derive from persisted segment
  states (no fabricated data).
- I-SOURCE-4: demand/curiosity/error/concept/scheduled triggers mark sources
  REPROCESS_REQUIRED and respect the budget.
- I-SOURCE-5: ExpectedInformationGain weights are configurable + normalized
  and ordering is deterministic.
- I-SOURCE-6: reprocessing flows through the canonical KAE pipeline only
  (no direct KG writes, no second authority).
- I-SOURCE-7: source lifecycle transitions are recorded in the shared
  append-only StateTransitionLedger.
- I-SOURCE-8: segments carry full provenance (source, region, content_hash,
  confidence, knowledge_extracted).
- I-SOURCE-9: no infinite re-read loops: consolidated/archived sources are
  excluded from reprocessing and the backlog converges.
- I-SOURCE-10: CEI contribution is additive + documented and the observatory
  metrics (knowledge_yield, recovery_rate, reprocessing_rate) are reported.
"""
import inspect

from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.evolution_history import StateTransitionLedger
from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
from core.source_continuum import (
    EIG_WEIGHTS,
    LIFECYCLE_ARCHIVED,
    LIFECYCLE_CONSOLIDATED,
    LIFECYCLE_PARTIALLY_PROCESSED,
    LIFECYCLE_PROCESSED,
    LIFECYCLE_REJECTED,
    LIFECYCLE_REPROCESS_REQUIRED,
    LIFECYCLE_SEGMENTED,
    LIFECYCLE_VALIDATED,
    RECOVERABLE_LIFECYCLES,
    TRIGGER_CONCEPT,
    TRIGGER_CURIOSITY,
    TRIGGER_DEMAND,
    TRIGGER_ERROR,
    TRIGGER_SCHEDULED,
    SourceContinuum,
    SourceReprocessingEngine,
)
from tests.test_source_continuum import KNOWLEDGE_POOL, _pdf_corpus


def _make_kae() -> KnowledgeAcquisitionEngine:
    return KnowledgeAcquisitionEngine(knowledge_graph=EnhancedKnowledgeGraph())


def _continuum(**kw) -> SourceContinuum:
    ledger = StateTransitionLedger()
    sc = SourceContinuum(
        acquisition=_make_kae(),
        ledger=ledger,
        **kw,
    )
    sc._test_ledger = ledger  # type: ignore[attr-defined]
    return sc


# ── I-SOURCE-1: persistent lifecycle state machine ───────────────────────
def test_i_source_1_artifact_lifecycle_derived_from_segments():
    sc = _continuum()
    rec = sc.register_source(
        "", origin="life.pdf", source_type="file",
        units=KNOWLEDGE_POOL[:6])
    assert rec.lifecycle == LIFECYCLE_SEGMENTED  # segmented, nothing processed
    sc.process_source(rec.source_id, max_units=2)
    assert rec.lifecycle == LIFECYCLE_PARTIALLY_PROCESSED
    sc.process_source(rec.source_id, max_units=4)
    assert rec.lifecycle in (LIFECYCLE_PROCESSED, LIFECYCLE_VALIDATED,
                             LIFECYCLE_CONSOLIDATED)
    assert rec.artifact_id == rec.source_id
    assert rec.processing_ratio == rec.processing_coverage


# ── I-SOURCE-2: unprocessed != rejected; rejected never deleted ──────────
def test_i_source_2_unprocessed_not_rejected():
    sc = _continuum()
    rec = sc.register_source(
        "", origin="rej.pdf", source_type="file",
        units=KNOWLEDGE_POOL[:2] + ["TESTING" * 40])
    sc.process_source(rec.source_id, max_units=3)
    # the garbage unit never becomes knowledge but is PRESERVED (extracted/
    # unseen state, full text + hash intact) — it is NOT rejected-deleted.
    garbage = [u for u in rec.units if "TESTING" in u.text]
    assert len(garbage) == 1
    assert garbage[0].state in ("unseen", "extracted")
    assert garbage[0].text
    assert garbage[0].content_hash
    # REJECTED (when it occurs) is in the recoverable lifecycle set
    assert LIFECYCLE_REJECTED in RECOVERABLE_LIFECYCLES
    # report distinguishes UNPROCESSED from REJECTED (I-SOURCE-2)
    rep = sc.coverage_report(source_id=rec.source_id)
    assert rep.rejected_segments == 0
    # the garbage material sits in the BACKLOG (extracted, recoverable),
    # never deleted and never conflated with rejected knowledge
    assert rep.unprocessed_backlog >= 1
    assert rep.processed_segments == 3
    # round-trip persistence: rejected/extracted material survives restarts
    data = sc.to_dict()
    sc2 = _continuum()
    sc2.restore(data)
    rec2 = sc2.get_source(rec.source_id)
    garbage2 = [u for u in rec2.units if "TESTING" in u.text]
    assert len(garbage2) == 1
    assert garbage2[0].text == garbage[0].text
    assert garbage2[0].content_hash == garbage[0].content_hash


# ── I-SOURCE-3: coverage report from real persisted states ───────────────
def test_i_source_3_coverage_report_real_data():
    sc = _continuum()
    rec = sc.register_source(
        "", origin="cov.pdf", source_type="file",
        units=_pdf_corpus())
    sc.process_source(rec.source_id, max_units=10)
    rep = sc.coverage_report(source_id=rec.source_id)
    assert rep.total_segments == 100
    assert rep.processed_segments == 10
    assert rep.unprocessed_segments == 90
    assert rep.coverage_ratio == 0.1
    assert 0.0 < rep.knowledge_coverage <= 0.1
    assert rep.recovery_rate == round(rep.knowledge_coverage / rep.coverage_ratio, 4)
    agg = sc.coverage_report()
    assert agg.total_segments == 100
    assert agg.lifecycle in (LIFECYCLE_PARTIALLY_PROCESSED,)
    # every segment carries a segment_id + position + hash (I-SOURCE-8)
    seg = rec.units[0]
    assert seg.segment_id == "seg_0"
    assert seg.position == 0
    assert seg.processed


# ── I-SOURCE-4: triggers mark sources and respect the budget ─────────────
def test_i_source_4_triggers_and_budget():
    sc = _continuum()
    rec = sc.register_source(
        "", origin="trig.pdf", source_type="file",
        units=_pdf_corpus())
    sc.process_source(rec.source_id, max_units=10)
    out = sc.evaluate_triggers(demand=0.9, demand_topics=["nazione"],
                               budget_units=7)
    fired = out["triggers_fired"]
    assert len(fired) == 1
    assert fired[0]["trigger"] == TRIGGER_DEMAND
    assert fired[0]["lifecycle"] == LIFECYCLE_REPROCESS_REQUIRED
    assert rec.lifecycle == LIFECYCLE_REPROCESS_REQUIRED
    assert len(out["plan"]) <= 7  # budget respected
    # reprocess() runs the pass and leaves a completed lifecycle
    rp = sc.reprocess(rec.source_id, max_units=7, trigger=TRIGGER_DEMAND)
    assert rp["reprocessed"] == 1
    assert rp["lifecycle"] in (LIFECYCLE_PARTIALLY_PROCESSED,
                               LIFECYCLE_PROCESSED, LIFECYCLE_VALIDATED)
    assert rec.reprocess_count == 1


# ── I-SOURCE-5: EIG weights configurable + deterministic ordering ────────
def test_i_source_5_eig_configurable_weights():
    sc = _continuum()
    sc.register_source("", origin="eig.pdf", source_type="file",
                       units=KNOWLEDGE_POOL[:4])
    default = sc.expected_information_gain()
    assert default["weights"] == {k: round(v, 4)
                                  for k, v in EIG_WEIGHTS.items()}
    custom = sc.expected_information_gain(weights={"relevance": 1.0})
    total = sum(custom["weights"].values())
    assert round(total, 4) == 1.0  # normalized
    assert custom["weights"]["relevance"] > EIG_WEIGHTS["relevance"]
    # deterministic ordering: repeated calls identical
    again = sc.expected_information_gain()
    assert [t["eig"] for t in default["targets"]] == \
        [t["eig"] for t in again["targets"]]


# ── I-SOURCE-6: reprocessing goes through the KAE only ───────────────────
def test_i_source_6_reprocess_through_kae_only():
    from core.source_continuum import SourceContinuum as Mod
    src = inspect.getsource(Mod)
    assert ".add_edge" not in src and ".add_node" not in src
    sc = _continuum()
    rec = sc.register_source("", origin="r6.pdf", source_type="file",
                             units=KNOWLEDGE_POOL[:8])
    sc.process_source(rec.source_id, max_units=4)
    edges_before = len(sc.acquisition._kg.edges)
    rp = sc.reprocess(rec.source_id, max_units=4, trigger=TRIGGER_CONCEPT)
    assert rp["reprocessed"] == 1
    for e in sc.acquisition._kg.edges[edges_before:]:
        assert any(str(r).startswith("validated:") for r in e.rules or [])


# ── I-SOURCE-7: lifecycle transitions recorded in the ledger ─────────────
def test_i_source_7_lifecycle_in_ledger():
    sc = _continuum()
    rec = sc.register_source(
        "", origin="ledger.pdf", source_type="file",
        units=KNOWLEDGE_POOL[:4])
    sc.process_source(rec.source_id, max_units=2)
    sc.reprocess(rec.source_id, max_units=2, trigger=TRIGGER_ERROR)
    transitions = sc._test_ledger.history()  # type: ignore[attr-defined]
    actions = [t["action"] for t in transitions]
    assert all(a == "source_evolution" for a in actions)
    assert len(transitions) >= 3  # segmented + processing + reprocessing
    event_types = {t["event_type"] for t in transitions}
    assert "SOURCE_SEGMENTED" in event_types
    assert "SOURCE_REPROCESSING" in event_types
    assert "SOURCE_LIFECYCLE_CHANGED" in event_types


# ── I-SOURCE-8: segment provenance complete ──────────────────────────────
def test_i_source_8_segment_provenance():
    sc = _continuum()
    rec = sc.register_source(
        "", origin="prov8.pdf", source_type="file",
        units=KNOWLEDGE_POOL[:4])
    sc.process_source(rec.source_id, max_units=4)
    unit = rec.units[0]
    prov = unit.provenance[0]
    assert prov["source"] == "file:prov8.pdf"
    assert prov["region"] == 0
    assert prov["validated"] >= 0
    assert unit.content_hash
    assert unit.knowledge_extracted >= 0
    assert unit.relevance >= 0.0
    assert unit.confidence >= 0.0
    edges = [e for e in sc.acquisition._kg.edges
             if e.source == "file:prov8.pdf"]
    assert len(edges) >= 3
    for e in edges:
        assert any(str(r).startswith("validated:") for r in e.rules or [])


# ── I-SOURCE-9: no infinite re-read; backlog converges ───────────────────
def test_i_source_9_no_infinite_reread():
    sc = _continuum()
    rec = sc.register_source(
        "", origin="noloop.pdf", source_type="file",
        units=KNOWLEDGE_POOL[:6])
    sc.process_source(rec.source_id, max_units=6)
    # fully processed + low novelty → excluded from future plans
    rec.novelty = 0.0
    rec.utility = 1.0
    plan = sc.plan_revisit(budget_units=20)
    assert not any(t["source_id"] == rec.source_id for t in plan)
    # reprocessing a consolidated source yields no segments
    out = sc.evaluate_triggers(budget_units=10)
    assert out["plan"] == []
    rep = sc.coverage_report(source_id=rec.source_id)
    assert rep.unprocessed_backlog == 0
    assert rec.lifecycle == LIFECYCLE_CONSOLIDATED
    # archived sources are terminal and excluded
    sc.archive_source(rec.source_id)
    assert rec.lifecycle == LIFECYCLE_ARCHIVED
    rp = sc.reprocess(rec.source_id, max_units=5)
    assert rp.get("error") == "archived"


# ── I-SOURCE-10: CEI contribution + observatory metrics ──────────────────
def test_i_source_10_cei_contribution_and_metrics():
    sc = _continuum()
    rec = sc.register_source(
        "", origin="cei.pdf", source_type="file",
        units=KNOWLEDGE_POOL[:8])
    sc.process_source(rec.source_id, max_units=4)
    sc.reprocess(rec.source_id, max_units=4, trigger=TRIGGER_CURIOSITY)
    contrib = sc.cei_contribution()
    assert set(contrib) == {"knowledge_acquisition_quality",
                            "knowledge_recovery", "learning_efficiency"}
    for v in contrib.values():
        assert 0.0 <= v <= 1.0
    m = sc.metrics()
    for key in ("knowledge_yield", "recovery_rate", "reprocessing_rate",
                "unprocessed_backlog", "coverage_ratio",
                "lifecycle_distribution"):
        assert key in m
    assert m["reprocessing_rate"] >= 0.0
    assert isinstance(m["lifecycle_distribution"], dict)


# ── engine facade: vocabulary + thin delegation ──────────────────────────
def test_engine_facade_delegates_to_continuum():
    sc = _continuum()
    sc.register_source("", origin="facade.pdf", source_type="file",
                       units=KNOWLEDGE_POOL[:3])
    engine = SourceReprocessingEngine(sc)
    assert engine.continuum is sc
    budget = engine.compute_budget(base_budget=4.0, t_ref=0.0, r_min=0.0,
                                   dt_ref=100.0, t=100.0)
    assert budget["Ch_t"] > 4.0
    assert budget["B_t"] >= 1
    cov = engine.coverage()
    assert cov["total_segments"] == 3
    eig = engine.eig()
    assert len(eig["targets"]) == 3


# ── scheduled trigger: elapsed-time based ────────────────────────────────
def test_scheduled_trigger_fires_after_interval():
    import time
    sc = _continuum()
    # conflict-free corpus (boilerplate filler) so only SCHEDULED can fire
    units = [("Riga tecnica %d senza affermazioni in conflitto tra loro. "
              "Contenuto di servizio." % i) for i in range(40)]
    rec = sc.register_source(
        "", origin="sched.pdf", source_type="file", units=units)
    sc.process_source(rec.source_id, max_units=35)
    assert rec.processing_coverage > 0.3
    rec.last_reprocessed_at = time.time() - 99999.0
    out = sc.evaluate_triggers(scheduled_interval=1000.0, budget_units=3)
    assert any(t["trigger"] == TRIGGER_SCHEDULED for t in out["triggers_fired"])
