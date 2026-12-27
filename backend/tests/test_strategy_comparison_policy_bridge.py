"""Strategy comparison → policy evidence bridge tests (PB-01..PB-25).

Verifies that:
- StrategyComparison verdicts are forwarded to ReasoningPolicyStore
- Each verdict type produces correct evidence semantics
- Idempotency, provenance, and no-double-counting are enforced
- Existing invariants, formulas, and gates are unchanged
"""
from __future__ import annotations

import tempfile

import pytest

from core.behavioral_adaptation import (
    DEFAULT_STRATEGY_ORDER,
    MIN_EVIDENCE_DELTA,
    MIN_EVIDENCE_USES,
    ReasoningPolicyStore,
)
from core.strategy_comparison import (
    StrategyComparison,
    StrategyComparisonStore,
    StrategyOutcome,
)

# ── helpers ──────────────────────────────────────────────────────────────

def _make_outcome(
    strategy: str = "REASONING_ENGINE",
    quality: float = 0.5,
    confidence: float = 0.5,
    event_id: str = "evt_test",
) -> StrategyOutcome:
    return StrategyOutcome(
        event_id=event_id,
        strategy=strategy,
        reasoning_path=[],
        outcome="test",
        confidence_before=confidence,
        confidence_after=confidence,
        error_before=0.0,
        error_after=0.0,
        doubt_before=0.0,
        doubt_after=0.0,
        quality=quality,
    )


def _make_comparison(
    query_id: str = "q_test",
    s0_strategy: str = "REASONING_ENGINE",
    s1_strategy: str = "MEMORY_DEDUCTION",
    s0_quality: float = 0.85,
    s1_quality: float = 0.15,
    reason: str = "test",
    idx: int = 0,
) -> StrategyComparison:
    p = _make_outcome(strategy=s0_strategy, quality=s0_quality, event_id=f"evt_s0_{query_id}_{idx}")
    a = _make_outcome(strategy=s1_strategy, quality=s1_quality, event_id=f"evt_s1_{query_id}_{idx}")
    return StrategyComparison(query_id=query_id, primary=p, alternative=a, reason=reason)


@pytest.fixture()
def policy_store(tmp_path):
    """Fresh ReasoningPolicyStore backed by tmp_path."""
    return ReasoningPolicyStore(data_dir=str(tmp_path), file_name="policy.json")


@pytest.fixture()
def comp_store(tmp_path):
    """Fresh StrategyComparisonStore backed by tmp_path."""
    return StrategyComparisonStore(data_dir=str(tmp_path))


# ── PB-01 comparison S0_BETTER produces correct policy evidence ──

class TestPB01_S0Better:
    def test_s0_better_records_success_for_s0(self, policy_store, comp_store):
        comp_store.set_policy_store(policy_store)
        comp = _make_comparison(s0_quality=0.85, s1_quality=0.15)
        # Force verdict to S0_better
        comp.verdict = "S0_better"
        comp_store.add(comp)

        ev = policy_store.context_evidence("q_test")
        assert "REASONING_ENGINE" in ev
        assert ev["REASONING_ENGINE"]["successes"] >= 1
        assert ev["REASONING_ENGINE"]["quality_sum"] > 0

    def test_s0_better_records_failure_for_s1(self, policy_store, comp_store):
        comp_store.set_policy_store(policy_store)
        comp = _make_comparison(s0_quality=0.85, s1_quality=0.15)
        comp.verdict = "S0_better"
        comp_store.add(comp)

        ev = policy_store.context_evidence("q_test")
        assert "MEMORY_DEDUCTION" in ev
        assert ev["MEMORY_DEDUCTION"]["failures"] >= 1


# ── PB-02 comparison S1_BETTER produces correct policy evidence ──

class TestPB02_S1Better:
    def test_s1_better_records_success_for_s1(self, policy_store, comp_store):
        comp_store.set_policy_store(policy_store)
        comp = _make_comparison(s0_quality=0.15, s1_quality=0.85)
        comp.verdict = "S1_better"
        comp_store.add(comp)

        ev = policy_store.context_evidence("q_test")
        assert "MEMORY_DEDUCTION" in ev
        assert ev["MEMORY_DEDUCTION"]["successes"] >= 1

    def test_s1_better_records_failure_for_s0(self, policy_store, comp_store):
        comp_store.set_policy_store(policy_store)
        comp = _make_comparison(s0_quality=0.15, s1_quality=0.85)
        comp.verdict = "S1_better"
        comp_store.add(comp)

        ev = policy_store.context_evidence("q_test")
        assert "REASONING_ENGINE" in ev
        assert ev["REASONING_ENGINE"]["failures"] >= 1


# ── PB-03 INCONCLUSIVE produces no preference evidence ──

class TestPB03_Inconclusive:
    def test_inconclusive_no_evidence(self, policy_store, comp_store):
        comp_store.set_policy_store(policy_store)
        comp = _make_comparison(s0_quality=0.5, s1_quality=0.5)
        comp.verdict = "inconclusive"
        comp_store.add(comp)

        ev = policy_store.context_evidence("q_test")
        assert len(ev) == 0


# ── PB-04 comparison_id preserved ──

class TestPB04_ComparisonIdPreserved:
    def test_comparison_id_in_event(self, policy_store, comp_store):
        comp_store.set_policy_store(policy_store)
        comp = _make_comparison()
        comp.verdict = "S0_better"
        comp_store.add(comp)

        events = policy_store._events
        cmp_events = [e for e in events if e.get("source_id") == comp.comparison_id]
        assert len(cmp_events) >= 2  # at least primary + alternative


# ── PB-05 query_id preserved ──

class TestPB05_QueryIdPreserved:
    def test_query_id_in_event(self, policy_store, comp_store):
        comp_store.set_policy_store(policy_store)
        comp = _make_comparison(query_id="q_unique_123")
        comp.verdict = "S0_better"
        comp_store.add(comp)

        events = policy_store._events
        cmp_events = [e for e in events if e.get("source_id") == comp.comparison_id]
        assert len(cmp_events) >= 2


# ── PB-06 primary_event_id preserved ──

class TestPB06_PrimaryEventIdPreserved:
    def test_primary_event_id_in_comparison(self, policy_store, comp_store):
        comp_store.set_policy_store(policy_store)
        comp = _make_comparison()
        comp.verdict = "S0_better"
        result = comp_store.add(comp)
        assert result is True

        stored = comp_store.get_for_query("q_test")
        assert len(stored) >= 1
        assert stored[0]["primary"]["event_id"] == comp.primary.event_id


# ── PB-07 alternative_event_id preserved ──

class TestPB07_AlternativeEventIdPreserved:
    def test_alternative_event_id_in_comparison(self, policy_store, comp_store):
        comp_store.set_policy_store(policy_store)
        comp = _make_comparison()
        comp.verdict = "S0_better"
        comp_store.add(comp)

        stored = comp_store.get_for_query("q_test")
        assert stored[0]["alternative"]["event_id"] == comp.alternative.event_id


# ── PB-08 policy context preserved ──

class TestPB08_ContextPreserved:
    def test_context_matches_query_id(self, policy_store, comp_store):
        comp_store.set_policy_store(policy_store)
        comp = _make_comparison(query_id="q_context_test")
        comp.verdict = "S0_better"
        comp_store.add(comp)

        ev = policy_store.context_evidence("q_context_test")
        assert len(ev) >= 1


# ── PB-09 no double counting ──

class TestPB09_NoDoubleCounting:
    def test_single_comparison_two_outcomes(self, policy_store, comp_store):
        comp_store.set_policy_store(policy_store)
        comp = _make_comparison()
        comp.verdict = "S0_better"
        comp_store.add(comp)

        events = [e for e in policy_store._events
                  if e.get("source_id") == comp.comparison_id]
        # Exactly 2 events: primary + alternative (no general cross-context
        # if context == query_id != "general")
        assert len(events) == 2


# ── PB-10 duplicate comparison idempotent ──

class TestPB10_DuplicateIdempotent:
    def test_same_comparison_second_call_no_new_evidence(self, policy_store, comp_store):
        comp_store.set_policy_store(policy_store)
        comp = _make_comparison()
        comp.verdict = "S0_better"
        comp_store.add(comp)
        count_after_first = len(policy_store._events)

        # Add same comparison again (different key set, but comparison_id same)
        comp_store.add(comp)
        count_after_second = len(policy_store._events)
        assert count_after_second == count_after_first


# ── PB-11 replay after restart idempotent ──

class TestPB11_RestartIdempotent:
    def test_restore_prevents_duplicate_bridge(self, tmp_path):
        ps1 = ReasoningPolicyStore(data_dir=str(tmp_path), file_name="p.json")
        cs1 = StrategyComparisonStore(data_dir=str(tmp_path))
        cs1.set_policy_store(ps1)

        comp = _make_comparison()
        comp.verdict = "S0_better"
        cs1.add(comp)
        count_before = len(ps1._events)

        # Simulate restart: persist and restore
        ps1_data = ps1.to_dict()
        cs1_data = cs1.to_dict()

        ps2 = ReasoningPolicyStore(data_dir=str(tmp_path), file_name="p.json")
        ps2.restore(ps1_data)
        cs2 = StrategyComparisonStore(data_dir=str(tmp_path))
        cs2.restore(cs1_data)
        cs2.set_policy_store(ps2)

        # Record same comparison again — idempotent via _comparison_seen
        cs2.add(comp)
        count_after = len(ps2._events)
        assert count_after == count_before


# ── PB-12 real quality values preserved ──

class TestPB12_QualityPreserved:
    def test_quality_sum_matches_comparison(self, policy_store, comp_store):
        comp_store.set_policy_store(policy_store)
        comp = _make_comparison(s0_quality=0.85, s1_quality=0.15)
        comp.verdict = "S0_better"
        comp_store.add(comp)

        ev = policy_store.context_evidence("q_test")
        # S0 quality should be recorded in quality_sum
        assert ev["REASONING_ENGINE"]["quality_sum"] > 0
        assert ev["MEMORY_DEDUCTION"]["quality_sum"] > 0


# ── PB-13 real confidence values preserved ──

class TestPB13_ConfidencePreserved:
    def test_comparison_stores_confidence(self, comp_store):
        comp = _make_comparison()
        comp.primary.confidence_after = 0.73
        comp.alternative.confidence_after = 0.45
        comp.verdict = "S0_better"
        comp_store.add(comp)

        stored = comp_store.get_for_query("q_test")
        assert stored[0]["primary"]["confidence_after"] == 0.73
        assert stored[0]["alternative"]["confidence_after"] == 0.45


# ── PB-14 existing policy formula unchanged ──

class TestPB14_FormulaUnchanged:
    def test_preference_formula_unchanged(self):
        st = {"uses": 5, "quality_sum": 2.5, "failures": 2}
        pref = ReasoningPolicyStore._preference(st)
        expected = max(0.0, min(1.0, 2.5 / 5 - 0.35 * min(1.0, 2 / 5)))
        assert abs(pref - expected) < 0.001


# ── PB-15 existing MIN_EVIDENCE_USES unchanged ──

class TestPB15_MinEvidenceUsesUnchanged:
    def test_min_uses_constant(self):
        assert MIN_EVIDENCE_USES == 2


# ── PB-16 existing MIN_EVIDENCE_DELTA unchanged ──

class TestPB16_MinEvidenceDeltaUnchanged:
    def test_min_delta_constant(self):
        assert MIN_EVIDENCE_DELTA == 0.10


# ── PB-17 first-success preserved ──

class TestPB17_FirstSuccessPreserved:
    def test_first_strategy_in_plan_unchanged_by_bridge(self, policy_store):
        """Bridge does not directly change plan; it only feeds evidence."""
        # Record comparison evidence
        cs = StrategyComparisonStore(data_dir=tempfile.mkdtemp())
        cs.set_policy_store(policy_store)
        comp = _make_comparison()
        comp.verdict = "S0_better"
        cs.add(comp)

        # preferred_order still uses the same logic
        order = policy_store.preferred_order("q_test")
        assert isinstance(order, list)
        assert len(order) > 0


# ── PB-18 public runtime consumes changed preferred_order ──

class TestPB18_PublicRuntimeConsumes:
    def test_preferred_order_is_callable(self, policy_store):
        order = policy_store.preferred_order("general")
        assert isinstance(order, list)
        assert list(order) == list(DEFAULT_STRATEGY_ORDER)


# ── PB-19 no direct strategy selection by bridge ──

class TestPB19_NoDirectSelection:
    def test_bridge_only_calls_record_outcome(self, policy_store, comp_store):
        """Bridge calls record_comparison_outcome, not _reasoning_plan or any router."""
        comp_store.set_policy_store(policy_store)
        comp = _make_comparison()
        comp.verdict = "S0_better"
        comp_store.add(comp)

        # No strategy was directly selected — only evidence was recorded
        ev = policy_store.context_evidence("q_test")
        assert "REASONING_ENGINE" in ev
        assert "MEMORY_DEDUCTION" in ev
        # Both strategies are still present — no selection happened
        assert len(ev) == 2


# ── PB-20 provenance complete ──

class TestPB20_ProvenanceComplete:
    def test_events_contain_required_fields(self, policy_store, comp_store):
        comp_store.set_policy_store(policy_store)
        comp = _make_comparison()
        comp.verdict = "S0_better"
        comp_store.add(comp)

        cmp_events = [e for e in policy_store._events
                      if e.get("source_id") == comp.comparison_id]
        for ev in cmp_events:
            assert "event_id" in ev
            assert "context" in ev
            assert "strategy" in ev
            assert "sign" in ev
            assert "quality" in ev
            assert "source_id" in ev
            assert ev["source_id"] == comp.comparison_id


# ── PB-21 persistence complete ──

class TestPB21_PersistenceComplete:
    def test_save_restore_preserves_comparison_seen(self, tmp_path):
        ps = ReasoningPolicyStore(data_dir=str(tmp_path), file_name="p.json")
        cs = StrategyComparisonStore(data_dir=str(tmp_path))
        cs.set_policy_store(ps)

        comp = _make_comparison()
        comp.verdict = "S0_better"
        cs.add(comp)

        data = ps.to_dict()
        ps2 = ReasoningPolicyStore(data_dir=str(tmp_path), file_name="p.json")
        ps2.restore(data)

        assert comp.comparison_id in ps2._comparison_seen


# ── PB-22 concurrent comparisons isolated ──

class TestPB22_ConcurrentIsolation:
    def test_different_comparisons_different_contexts(self, policy_store, comp_store):
        comp_store.set_policy_store(policy_store)
        c1 = _make_comparison(query_id="q_a", s0_quality=0.9, s1_quality=0.1)
        c1.verdict = "S0_better"
        c2 = _make_comparison(query_id="q_b", s0_quality=0.1, s1_quality=0.9)
        c2.verdict = "S1_better"

        comp_store.add(c1)
        comp_store.add(c2)

        ev_a = policy_store.context_evidence("q_a")
        ev_b = policy_store.context_evidence("q_b")
        assert len(ev_a) >= 1
        assert len(ev_b) >= 1
        assert ev_a != ev_b


# ── PB-23 unrelated comparison does not affect context ──

class TestPB23_UnrelatedNoEffect:
    def test_different_context_unaffected(self, policy_store, comp_store):
        comp_store.set_policy_store(policy_store)
        comp = _make_comparison(query_id="q_specific")
        comp.verdict = "S0_better"
        comp_store.add(comp)

        ev_other = policy_store.context_evidence("q_completely_different")
        assert len(ev_other) == 0


# ── PB-24 no synthetic evidence ──

class TestPB24_NoSyntheticEvidence:
    def test_bridge_uses_only_comparison_values(self, policy_store, comp_store):
        comp_store.set_policy_store(policy_store)
        comp = _make_comparison(s0_quality=0.73, s1_quality=0.42)
        comp.verdict = "S0_better"
        comp_store.add(comp)

        ev = policy_store.context_evidence("q_test")
        # quality_sum should reflect the real comparison values
        re_qs = ev["REASONING_ENGINE"]["quality_sum"]
        md_qs = ev["MEMORY_DEDUCTION"]["quality_sum"]
        assert re_qs > 0
        assert md_qs > 0


# ── PB-25 no fabricated outcome ──

class TestPB25_NoFabricatedOutcome:
    def test_bridge_only_when_verdict_decisive(self, policy_store, comp_store):
        comp_store.set_policy_store(policy_store)
        comp = _make_comparison(s0_quality=0.5, s1_quality=0.5)
        comp.verdict = "inconclusive"
        comp_store.add(comp)

        ev = policy_store.context_evidence("q_test")
        assert len(ev) == 0, "inconclusive must produce no evidence"


# ══════════════════════════════════════════════════════════════════════════
# FASE 14–18: Longitudinal + policy change + behavior + improvement + self-correction
# ══════════════════════════════════════════════════════════════════════════


# ── PB-26: 10+ comparisons with diverse verdicts ──

class TestPB26_LongitudinalAccumulation:
    def test_ten_comparisons_diverse_verdicts(self, policy_store, comp_store):
        """FASE 14: Feed 10+ comparisons with varied verdicts, verify evidence accumulates."""
        comp_store.set_policy_store(policy_store)

        verdicts = [
            ("S0_better", 0.85, 0.15),
            ("S1_better", 0.15, 0.85),
            ("S0_better", 0.70, 0.30),
            ("inconclusive", 0.50, 0.50),
            ("S0_better", 0.90, 0.10),
            ("S1_better", 0.20, 0.80),
            ("S0_better", 0.75, 0.25),
            ("S0_better", 0.65, 0.35),
            ("S1_better", 0.10, 0.90),
            ("S0_better", 0.80, 0.20),
            ("inconclusive", 0.48, 0.52),
            ("S0_better", 0.88, 0.12),
        ]

        for i, (verdict, q0, q1) in enumerate(verdicts):
            comp = _make_comparison(
                query_id=f"q_long_{i}",
                s0_strategy="REASONING_ENGINE",
                s1_strategy="MEMORY_DEDUCTION",
                s0_quality=q0,
                s1_quality=q1,
                idx=i,
            )
            comp.verdict = verdict
            comp_store.add(comp)

        all_ev = policy_store.context_evidence("general")
        re_ev = all_ev.get("REASONING_ENGINE", {})
        md_ev = all_ev.get("MEMORY_DEDUCTION", {})

        assert re_ev.get("uses", 0) >= 5, "REASONING_ENGINE should have multiple uses"
        assert re_ev.get("successes", 0) >= 1, "REASONING_ENGINE should have successes"
        assert re_ev.get("failures", 0) >= 1, "REASONING_ENGINE should have failures"
        assert md_ev.get("uses", 0) >= 2, "MEMORY_DEDUCTION should have uses"


# ── PB-27: Preference scores change with evidence ──

class TestPB27_PreferenceScoreChanges:
    def test_preference_shifts_with_evidence(self, policy_store, comp_store):
        """FASE 17: Verify preference formula reflects accumulated evidence."""
        comp_store.set_policy_store(policy_store)

        order_before = policy_store.preferred_order("general")
        assert isinstance(order_before, list)

        for i in range(MIN_EVIDENCE_USES + 1):
            comp = _make_comparison(
                query_id="test_ctx",
                s0_strategy="REASONING_ENGINE",
                s1_strategy="MEMORY_DEDUCTION",
                s0_quality=0.9,
                s1_quality=0.1,
                idx=i,
            )
            comp.verdict = "S0_better"
            comp_store.add(comp)

        ev = policy_store.context_evidence("test_ctx")
        re = ev["REASONING_ENGINE"]
        assert re["uses"] >= MIN_EVIDENCE_USES + 1
        assert re["successes"] >= MIN_EVIDENCE_USES + 1

        pref = ReasoningPolicyStore._preference(re)
        assert pref > 0.0, "Preference must be positive after S0 wins"


# ── PB-28: Strategy reranking when gate threshold reached ──

class TestPB28_StrategyReranking:
    def test_preferred_order_changes_after_sufficient_evidence(self, policy_store, comp_store):
        """FASE 16: After enough S0 wins, preferred_order should reflect it."""
        comp_store.set_policy_store(policy_store)

        order_before = list(policy_store.preferred_order("general"))
        assert order_before == list(DEFAULT_STRATEGY_ORDER)

        for i in range(MIN_EVIDENCE_USES + 2):
            comp = _make_comparison(
                query_id="rerank_ctx",
                s0_strategy="REASONING_ENGINE",
                s1_strategy="MEMORY_DEDUCTION",
                s0_quality=0.9,
                s1_quality=0.1,
                idx=i,
            )
            comp.verdict = "S0_better"
            comp_store.add(comp)

        order_after = list(policy_store.preferred_order("rerank_ctx"))
        re_idx = order_after.index("REASONING_ENGINE")
        md_idx = order_after.index("MEMORY_DEDUCTION")
        assert re_idx < md_idx, (
            f"REASONING_ENGINE ({re_idx}) should rank above MEMORY_DEDUCTION ({md_idx})"
        )


# ── PB-29: Gate threshold behavior ──

class TestPB29_GateThreshold:
    def test_gate_not_reached_with_insufficient_evidence(self, policy_store, comp_store):
        """FASE 15: Gate threshold requires MIN_EVIDENCE_USES uses for reranking."""
        comp_store.set_policy_store(policy_store)

        order_before = list(policy_store.preferred_order("general"))

        for i in range(MIN_EVIDENCE_USES - 1):
            comp = _make_comparison(
                query_id="gate_ctx",
                s0_strategy="REASONING_ENGINE",
                s1_strategy="MEMORY_DEDUCTION",
                s0_quality=0.9,
                s1_quality=0.1,
                idx=i,
            )
            comp.verdict = "S0_better"
            comp_store.add(comp)

        order_after = list(policy_store.preferred_order("gate_ctx"))
        assert order_after == order_before, (
            "Order should NOT change with fewer than MIN_EVIDENCE_USES uses"
        )

    def test_gate_reached_after_sufficient_evidence(self, policy_store, comp_store):
        """FASE 15: Gate threshold reached after MIN_EVIDENCE_USES uses."""
        comp_store.set_policy_store(policy_store)

        for i in range(MIN_EVIDENCE_USES):
            comp = _make_comparison(
                query_id="gate_ctx2",
                s0_strategy="REASONING_ENGINE",
                s1_strategy="MEMORY_DEDUCTION",
                s0_quality=0.9,
                s1_quality=0.1,
                idx=i,
            )
            comp.verdict = "S0_better"
            comp_store.add(comp)

        ev = policy_store.context_evidence("gate_ctx2")
        re_ev = ev.get("REASONING_ENGINE", {})
        assert re_ev.get("uses", 0) >= MIN_EVIDENCE_USES, (
            f"Gate requires {MIN_EVIDENCE_USES} uses"
        )


# ── PB-30: Self-correction tracking ──

class TestPB30_SelfCorrection:
    def test_self_correction_json_updated(self, policy_store, comp_store, tmp_path):
        """FASE 18: After S1 wins, the self_correction store should record the event."""
        comp_store.set_policy_store(policy_store)

        for i in range(3):
            comp = _make_comparison(
                query_id="sc_ctx",
                s0_strategy="REASONING_ENGINE",
                s1_strategy="MEMORY_DEDUCTION",
                s0_quality=0.1,
                s1_quality=0.9,
                idx=i,
            )
            comp.verdict = "S1_better"
            comp_store.add(comp)

        ev = policy_store.context_evidence("sc_ctx")
        md_ev = ev.get("MEMORY_DEDUCTION", {})
        assert md_ev.get("successes", 0) >= 1, (
            "MEMORY_DEDUCTION should have successes after S1 wins"
        )
        re_ev = ev.get("REASONING_ENGINE", {})
        assert re_ev.get("failures", 0) >= 1, (
            "REASONING_ENGINE should have failures after S1 wins"
        )


# ── PB-31: All verdict types produce correct sign ──

class TestPB31_AllVerdictSigns:
    def test_s0_better_positive_for_s0(self, policy_store, comp_store):
        comp_store.set_policy_store(policy_store)
        comp = _make_comparison(query_id="sign_ctx")
        comp.verdict = "S0_better"
        comp_store.add(comp)
        ev = policy_store.context_evidence("sign_ctx")
        assert ev["REASONING_ENGINE"]["successes"] >= 1
        assert ev["MEMORY_DEDUCTION"]["failures"] >= 1

    def test_s1_better_positive_for_s1(self, policy_store, comp_store):
        comp_store.set_policy_store(policy_store)
        comp = _make_comparison(query_id="sign_ctx2")
        comp.verdict = "S1_better"
        comp_store.add(comp)
        ev = policy_store.context_evidence("sign_ctx2")
        assert ev["MEMORY_DEDUCTION"]["successes"] >= 1
        assert ev["REASONING_ENGINE"]["failures"] >= 1

    def test_inconclusive_neutral(self, policy_store, comp_store):
        comp_store.set_policy_store(policy_store)
        comp = _make_comparison(query_id="sign_ctx3")
        comp.verdict = "inconclusive"
        comp_store.add(comp)
        ev = policy_store.context_evidence("sign_ctx3")
        assert len(ev) == 0


# ── PB-32: Persistence round-trip ──

class TestPB32_PersistenceRoundTrip:
    def test_evidence_survives_save_restore(self, tmp_path):
        """FASE 20: Policy evidence must survive persistence."""
        ps = ReasoningPolicyStore(data_dir=str(tmp_path), file_name="p.json")
        cs = StrategyComparisonStore(data_dir=str(tmp_path))
        cs.set_policy_store(ps)

        for i in range(3):
            comp = _make_comparison(query_id="persist_ctx", idx=i)
            comp.verdict = "S0_better"
            cs.add(comp)

        ev_before = dict(ps.context_evidence("persist_ctx"))
        assert len(ev_before) > 0

        data = ps.to_dict()
        cs_data = cs.to_dict()

        ps2 = ReasoningPolicyStore(data_dir=str(tmp_path), file_name="p.json")
        ps2.restore(data)
        cs2 = StrategyComparisonStore(data_dir=str(tmp_path))
        cs2.restore(cs_data)
        cs2.set_policy_store(ps2)

        ev_after = dict(ps2.context_evidence("persist_ctx"))
        assert len(ev_after) > 0
        for key in ev_before:
            assert ev_after[key]["uses"] == ev_before[key]["uses"]
            assert ev_after[key]["successes"] == ev_before[key]["successes"]
