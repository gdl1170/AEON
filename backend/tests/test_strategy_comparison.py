"""Tests for StrategyComparison (FASE 12)."""
from core.strategy_comparison import StrategyComparison, StrategyComparisonStore, StrategyOutcome


class TestStrategyComparison:

    def _make_outcome(self, event_id="e0", strategy="REASONING_ENGINE",
                      confidence_after=0.7, error_after=0.2, doubt_after=0.3,
                      quality=0.6):
        return StrategyOutcome(
            event_id=event_id,
            strategy=strategy,
            reasoning_path=["step1"],
            outcome="test outcome",
            confidence_before=0.5,
            confidence_after=confidence_after,
            error_before=0.3,
            error_after=error_after,
            doubt_before=0.4,
            doubt_after=doubt_after,
            quality=quality,
        )

    def test_cmp_01_s0_s1_distinguishable(self):
        s0 = self._make_outcome("e0", "REASONING_ENGINE")
        s1 = self._make_outcome("e1", "MEMORY_DEDUCTION")
        comp = StrategyComparison(query_id="q1", primary=s0, alternative=s1)
        assert comp.primary.event_id == "e0"
        assert comp.alternative.event_id == "e1"
        assert comp.primary.strategy == "REASONING_ENGINE"
        assert comp.alternative.strategy == "MEMORY_DEDUCTION"

    def test_cmp_02_s1_better(self):
        s0 = self._make_outcome("e0", "REASONING_ENGINE",
                                confidence_after=0.4, quality=0.3)
        s1 = self._make_outcome("e1", "MEMORY_DEDUCTION",
                                confidence_after=0.9, quality=0.8)
        comp = StrategyComparison(query_id="q1", primary=s0, alternative=s1)
        assert comp.verdict == "S1_better"

    def test_cmp_03_s0_better(self):
        s0 = self._make_outcome("e0", "REASONING_ENGINE",
                                confidence_after=0.9, quality=0.8)
        s1 = self._make_outcome("e1", "MEMORY_DEDUCTION",
                                confidence_after=0.4, quality=0.3)
        comp = StrategyComparison(query_id="q1", primary=s0, alternative=s1)
        assert comp.verdict == "S0_better"

    def test_cmp_04_equivalent(self):
        s0 = self._make_outcome("e0", "REASONING_ENGINE",
                                confidence_after=0.6, quality=0.5)
        s1 = self._make_outcome("e1", "MEMORY_DEDUCTION",
                                confidence_after=0.6, quality=0.5)
        comp = StrategyComparison(query_id="q1", primary=s0, alternative=s1)
        assert comp.verdict in ("inconclusive", "S0_better")

    def test_cmp_05_inconclusive(self):
        s0 = self._make_outcome("e0", "REASONING_ENGINE",
                                confidence_after=0.55, quality=0.5)
        s1 = self._make_outcome("e1", "MEMORY_DEDUCTION",
                                confidence_after=0.52, quality=0.5)
        comp = StrategyComparison(query_id="q1", primary=s0, alternative=s1)
        assert comp.verdict in ("inconclusive", "S0_better")

    def test_cmp_06_no_synthetic_outcome(self):
        s0 = self._make_outcome("e0", "REASONING_ENGINE")
        s1 = self._make_outcome("e1", "MEMORY_DEDUCTION")
        comp = StrategyComparison(query_id="q1", primary=s0, alternative=s1)
        d = comp.to_dict()
        assert d["primary"]["event_id"] == "e0"
        assert d["alternative"]["event_id"] == "e1"

    def test_comparison_store_dedup(self):
        store = StrategyComparisonStore()
        s0 = self._make_outcome("dedup_e0", "REASONING_ENGINE")
        s1 = self._make_outcome("dedup_e1", "MEMORY_DEDUCTION")
        comp = StrategyComparison(query_id="dedup_q1", primary=s0, alternative=s1)
        added1 = store.add(comp)
        assert added1 is True
        added2 = store.add(comp)
        assert added2 is False

    def test_comparison_store_persistence(self):
        store = StrategyComparisonStore()
        s0 = self._make_outcome("e0", "REASONING_ENGINE")
        s1 = self._make_outcome("e1", "MEMORY_DEDUCTION")
        comp = StrategyComparison(query_id="q1", primary=s0, alternative=s1)
        store.add(comp)
        d = store.to_dict()
        store2 = StrategyComparisonStore()
        store2.restore(d)
        assert len(store2.get_for_query("q1")) == 1
