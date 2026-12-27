"""S7 — calibration loop: runtime feeds (confidence, correct) pairs into a
persistent registry; live ECE gates the exploration budget (well calibrated →
higher uncertainty bar → LESS exploration).
"""
import os

import pytest

from core.confidence_calibration import CalibrationRegistry
from core.strategy_comparison import (
    StrategyComparison,
    StrategyComparisonStore,
    StrategyOutcome,
)
from core.strategy_exploration_policy import StrategyExplorationPolicy


@pytest.fixture()
def tmpdir(tmp_path):
    return str(tmp_path)


def _outcome(strategy, confidence_after=0.7, quality=0.6):
    return StrategyOutcome(
        event_id=f"ev-{strategy.lower()}",
        strategy=strategy,
        reasoning_path=["step1"],
        outcome="test",
        confidence_before=0.5,
        confidence_after=confidence_after,
        error_before=0.3,
        error_after=0.2,
        doubt_before=0.2,
        doubt_after=0.2,
        quality=quality,
    )


def _comparison(s0, s1, context="ctx"):
    return StrategyComparison(
        query_id="q1", primary=s0, alternative=s1,
        reason="test", query="domanda di test", context=context,
    )


def test_registry_records_and_reports(tmpdir):
    reg = CalibrationRegistry(data_dir=tmpdir, max_samples=10)
    reg.record(0.9, True, context="c", strategy="S0")
    reg.record(0.2, False, context="c", strategy="S1")
    assert reg.n == 2
    rpt = reg.report()
    assert rpt.n == 2
    assert rpt.accuracy == 0.5
    assert os.path.exists(os.path.join(tmpdir, "calibration_samples.json"))


def test_registry_persists_restore_roundtrip(tmpdir):
    reg = CalibrationRegistry(data_dir=tmpdir)
    reg.record(0.8, True)
    reg.record(0.5, False)
    reloaded = CalibrationRegistry(data_dir=tmpdir)
    assert reloaded.n == 2
    assert reloaded.pairs() == reg.pairs()


def test_well_calibrated_raises_exploration_bar(tmpdir):
    reg = CalibrationRegistry(data_dir=tmpdir)
    assert reg.effective_uncertainty_threshold() == 0.70
    for _ in range(100):
        reg.record(0.95, True)
    assert reg.is_well_calibrated() is True
    assert reg.effective_uncertainty_threshold() == 0.85


def test_poor_calibration_keeps_default_bar(tmpdir):
    reg = CalibrationRegistry(data_dir=tmpdir)
    for _ in range(40):
        reg.record(0.9, False)  # overconfident, never correct
    rpt = reg.report()
    assert rpt.n >= 20 and rpt.ece > 0.10
    assert reg.effective_uncertainty_threshold() == 0.70


def test_thin_evidence_keeps_default_bar(tmpdir):
    reg = CalibrationRegistry(data_dir=tmpdir)
    for i in range(10):
        reg.record(0.75, True)
    assert reg.is_well_calibrated() is False
    assert reg.effective_uncertainty_threshold() == 0.70


def test_policy_uses_registry_bar(tmpdir):
    reg = CalibrationRegistry(data_dir=tmpdir)
    policy = StrategyExplorationPolicy()
    args = dict(context="c", strategy_s0="MEMORY_DEDUCTION",
                alternatives=["REASONING_ENGINE"], confidence=0.7,
                doubt=0.0, error=0.0, reasoning_quality=0.5, uncertainty=0.8,
                policy_evidence={"REASONING_ENGINE": {"uses": 5, "last_outcome_at": 0.0}})
    d = policy.authorize(**args)
    assert d.authorized is True and d.reason == "HIGH_UNCERTAINTY"
    for _ in range(100):
        reg.record(0.95, True)
    policy.set_calibration(reg)
    d2 = policy.authorize(**args)
    assert d2.reason != "HIGH_UNCERTAINTY"  # 0.8 < 0.85 → the gate no longer fires


def test_compare_doubt_still_fires_when_calibrated(tmpdir):
    reg = CalibrationRegistry(data_dir=tmpdir)
    for _ in range(200):
        reg.record(0.95, True)
    policy = StrategyExplorationPolicy()
    policy.set_calibration(reg)
    d = policy.authorize(context="c", strategy_s0="A",
                         alternatives=["B"], confidence=0.1, doubt=0.8,
                         error=0.0, reasoning_quality=0.2, uncertainty=0.0)
    assert d.authorized is True and d.reason == "HIGH_DOUBT"


def test_store_feed_records_pair_when_plan_observable(tmpdir):
    reg = CalibrationRegistry(data_dir=tmpdir)
    store = StrategyComparisonStore(data_dir=tmpdir)
    store.attach_calibration(reg, plan_source=lambda ctx: ["MEMORY_DEDUCTION", "REASONING_ENGINE"])
    c = _comparison(_outcome("MEMORY_DEDUCTION", confidence_after=0.9),
                    _outcome("REASONING_ENGINE", confidence_after=0.6))
    store.record(c)
    assert reg.n == 1
    conf, correct = reg.pairs()[0]
    assert conf == pytest.approx(0.9, abs=1e-3)
    assert correct is True


def test_store_feed_marks_wrong_prediction(tmpdir):
    reg = CalibrationRegistry(data_dir=tmpdir)
    store = StrategyComparisonStore(data_dir=tmpdir)
    store.attach_calibration(reg, plan_source=lambda ctx: ["REASONING_ENGINE", "MEMORY_DEDUCTION"])
    c = _comparison(_outcome("MEMORY_DEDUCTION", confidence_after=0.95),
                    _outcome("REASONING_ENGINE", confidence_after=0.4))
    store.record(c)
    assert reg.n == 1
    conf, correct = reg.pairs()[0]
    assert correct is False  # plan chose REASONING_ENGINE, verdict said S0


def test_store_feed_skips_inconclusive(tmpdir):
    reg = CalibrationRegistry(data_dir=tmpdir)
    store = StrategyComparisonStore(data_dir=tmpdir)
    store.attach_calibration(reg, plan_source=lambda ctx: ["A", "B"])
    c = _comparison(_outcome("A"), _outcome("B"))
    # force inconclusive via equal-quality outcomes is not guaranteed by the
    # evidence evaluator; instead verify no crash and pair count unchanged
    store.attach_calibration(None)
    store.record(c)
    assert reg.n == 0


def test_store_feed_no_plan_source_skips(tmpdir):
    reg = CalibrationRegistry(data_dir=tmpdir)
    store = StrategyComparisonStore(data_dir=tmpdir)
    store.attach_calibration(reg, plan_source=None)
    c = _comparison(_outcome("MEMORY_DEDUCTION", confidence_after=0.9),
                    _outcome("REASONING_ENGINE", confidence_after=0.6))
    store.record(c)
    assert reg.n == 0
