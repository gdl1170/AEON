"""Tests for the ConfidenceCalibrationEngine measurement harness.

Verifies the standard calibration metrics (ECE, Brier, overconfidence) are
computed correctly on synthetic well- and mis-calibrated samples — the
measurement instrument required by the calibration gate (a system must know
when it does not know).
"""

import pytest

from core.confidence_calibration import (
    CalibrationSample,
    ConfidenceCalibrationEngine,
)


def _perfectly_calibrated(n_per_bin: int = 100):
    """confidence == accuracy within every bin (quantization error shrinks
    with n_per_bin): ece → 0."""
    samples = []
    for bin_i in range(10):
        center = bin_i / 10.0 + 0.05  # 0.05..0.95
        n_correct = int(round(center * n_per_bin))
        for k in range(n_per_bin):
            samples.append(
                CalibrationSample(confidence=center, correct=(k < n_correct))
            )
    return samples


def _overconfident(n: int = 200):
    """confidence inflated ~0.2 above accuracy."""
    samples = []
    for i in range(n):
        acc_i = (i % 3) / 3.0
        conf_i = min(1.0, acc_i + 0.2)
        correct = i % 3 < acc_i * 3
        samples.append(CalibrationSample(confidence=conf_i, correct=correct))
    return samples


@pytest.fixture
def engine():
    return ConfidenceCalibrationEngine(n_bins=10)


class TestMetrics:

    def test_ece_zero_on_perfect_calibration(self, engine):
        report = engine.report(_perfectly_calibrated(100))
        assert report.ece < 0.01
        assert report.well_calibrated

    def test_overconfidence_positive_on_inflated(self, engine):
        report = engine.report(_overconfident(200))
        assert report.overconfidence > 0.05
        assert not report.well_calibrated

    def test_accuracy_reported(self, engine):
        samples = [CalibrationSample(0.9, True), CalibrationSample(0.9, False)]
        report = engine.report(samples)
        assert report.accuracy == 0.5

    def test_brier_perfect(self, engine):
        samples = [CalibrationSample(1.0, True), CalibrationSample(0.0, False)]
        report = engine.report(samples)
        assert report.brier == 0.0

    def test_brier_worst(self, engine):
        samples = [CalibrationSample(1.0, False), CalibrationSample(0.0, True)]
        report = engine.report(samples)
        assert report.brier == 1.0

    def test_empty_report(self, engine):
        report = engine.report([])
        assert report.n == 0
        assert report.ece == 0.0
        assert report.brier == 0.0


class TestReliabilityTable:

    def test_has_n_bins(self, engine):
        tables = engine.reliability_table(_perfectly_calibrated(100))
        assert len(tables) == 10

    def test_edge_bin_placement(self, engine):
        samples = [CalibrationSample(0.95, True), CalibrationSample(0.05, False)]
        tables = engine.reliability_table(samples)
        assert tables[-1]["n"] == 1
        assert tables[0]["n"] == 1

    def test_from_pairs_convenience(self):
        report = ConfidenceCalibrationEngine.from_pairs(
            [(0.9, True), (0.8, False), (0.1, False)]
        )
        assert report.n == 3
        assert report.accuracy == pytest.approx(1 / 3)


class TestWellCalibratedGate:

    def test_threshold_respects_n_and_ece(self, engine):
        assert ConfidenceCalibrationEngine.from_pairs([]).well_calibrated is False
        small = [CalibrationSample(0.5, True)] * 5
        assert engine.report(small).well_calibrated is False  # n < 20
