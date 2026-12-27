"""Confidence calibration measurement (FASE U — calibration harness).

AGI requirement (program §26/§38.Q): confidence must be PREDICTIVE, not
cosmetic. A system must know when it does not know. This module measures how
well the system's confidence scores predict actual correctness, so that
overconfidence / underconfidence can be detected and corrected.

The harness is a pure measurement instrument:
  * it NEVER modifies confidence values
  * it NEVER writes to the KG, memory, or any store
  * it consumes (confidence, correct) outcome pairs produced by the runtime
    (e.g. the /ask envelope confidence plus a ground-truth verdict) and
    returns the standard calibration metrics.

Metrics:
  * Expected Calibration Error (ECE)  — mean |acc(bin) - conf(bin)| over bins
  * Brier score                       — mean (conf - correct)^2, lower is better
  * overconfidence                    — mean(conf - correct), positive if inflated
  * reliability table                 — per-bin accuracy vs mean-confidence
"""
from __future__ import annotations

import json
import logging
import os
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from core.state_artifacts import write_state_artifact

_N_BINS = 10
_WELL_CALIBRATED_N = 20
_WELL_CALIBRATED_ECE = 0.10
_DEFAULT_UNCERTAINTY_BAR = 0.70
_CALIBRATED_UNCERTAINTY_BAR = 0.85


@dataclass
class CalibrationSample:
    confidence: float
    correct: bool


@dataclass
class CalibrationReport:
    n: int
    ece: float
    brier: float
    overconfidence: float
    accuracy: float
    avg_confidence: float
    bins: List[Dict] = field(default_factory=list)

    def to_dict(self) -> Dict:
        return {
            "n": int(self.n),
            "ece": round(float(self.ece), 4),
            "brier": round(float(self.brier), 4),
            "overconfidence": round(float(self.overconfidence), 4),
            "accuracy": round(float(self.accuracy), 4),
            "avg_confidence": round(float(self.avg_confidence), 4),
            "well_calibrated": self.well_calibrated,
            "bins": self.bins,
        }

    @property
    def well_calibrated(self) -> bool:
        return self.n >= 20 and self.ece <= 0.10


class ConfidenceCalibrationEngine:
    """Stateless calibration metrics over observed (confidence, correctness)
    outcome pairs."""

    def __init__(self, n_bins: int = _N_BINS) -> None:
        self.n_bins = max(1, min(int(n_bins), 20))

    def ece(self, samples: List[CalibrationSample]) -> float:
        """Expected Calibration Error over equal-width confidence bins."""
        if not samples:
            return 0.0
        bins: List[List[CalibrationSample]] = [[] for _ in range(self.n_bins)]
        for s in samples:
            idx = min(len(bins) - 1, int(s.confidence * self.n_bins))
            bins[idx].append(s)
        total = len(samples)
        ece = 0.0
        for b in bins:
            if not b:
                continue
            acc = sum(1 for s in b if s.correct) / len(b)
            conf = sum(s.confidence for s in b) / len(b)
            ece += (len(b) / total) * abs(acc - conf)
        return ece

    def brier(self, samples: List[CalibrationSample]) -> float:
        if not samples:
            return 0.0
        return sum(
            (s.confidence - (1.0 if s.correct else 0.0)) ** 2
            for s in samples
        ) / len(samples)

    def reliability_table(self, samples: List[CalibrationSample]) -> List[Dict]:
        if not samples:
            return []
        bins: List[List[CalibrationSample]] = [[] for _ in range(self.n_bins)]
        for s in samples:
            idx = min(len(bins) - 1, int(s.confidence * self.n_bins))
            bins[idx].append(s)
        rows = []
        for i, b in enumerate(bins):
            if not b:
                rows.append({
                    "bin": f"[{i/self.n_bins:.2f},{(i+1)/self.n_bins:.2f})",
                    "n": 0, "accuracy": 0.0, "confidence": 0.0,
                })
                continue
            acc = sum(1 for s in b if s.correct) / len(b)
            conf = sum(s.confidence for s in b) / len(b)
            rows.append({
                "bin": f"[{i/self.n_bins:.2f},{(i+1)/self.n_bins:.2f})",
                "n": len(b),
                "accuracy": round(acc, 4),
                "confidence": round(conf, 4),
            })
        return rows

    def report(self, samples: List[CalibrationSample]) -> CalibrationReport:
        if not samples:
            return CalibrationReport(
                n=0, ece=0.0, brier=0.0, overconfidence=0.0,
                accuracy=0.0, avg_confidence=0.0, bins=[],
            )
        conf_vals = [max(0.0, min(1.0, s.confidence)) for s in samples]
        confidence = [CalibrationSample(c, s.correct) for c, s in zip(conf_vals, samples)]
        acc = sum(1 for s in confidence if s.correct) / len(confidence)
        avg_conf = sum(s.confidence for s in confidence) / len(confidence)
        overconf = avg_conf - acc
        return CalibrationReport(
            n=len(confidence),
            ece=self.ece(confidence),
            brier=self.brier(confidence),
            overconfidence=overconf,
            accuracy=acc,
            avg_confidence=avg_conf,
            bins=self.reliability_table(confidence),
        )

    @staticmethod
    def from_pairs(pairs: List[Tuple[float, bool]],
                   n_bins: int = _N_BINS) -> CalibrationReport:
        """Convenience: build a report from (confidence, correct) tuples."""
        samples = [
            CalibrationSample(confidence=max(0.0, min(1.0, float(c))), correct=bool(b))
            for c, b in pairs
        ]
        return ConfidenceCalibrationEngine(n_bins=n_bins).report(samples)


class CalibrationRegistry:
    """Persistent (confidence, correctness) outcome store that closes the
    calibration loop (S7).

    The runtime FEEDS this registry whenever a comparison verdict can be
    cross-checked against the actually chosen strategy (prediction → observed).
    Live ECE computed over the stored pairs drives the exploration gate:

      * well calibrated (n >= 20 AND ECE <= 0.10)  → uncertainty bar 0.85
        (trusted knowledge needs less probing → LESS exploration)
      * still calibrating / poorly calibrated       → uncertainty bar 0.70
        (keep exploring to gather evidence)
    """

    def __init__(self, data_dir: Optional[str] = None,
                 max_samples: int = 2000) -> None:
        self._samples: List[Dict[str, Any]] = []
        self._max = int(max_samples or 2000)
        self._data_dir = data_dir
        self._file = (os.path.join(data_dir, "calibration_samples.json")
                      if data_dir else None)
        self._load()

    def record(self, confidence: float, correct: bool, context: str = "",
               strategy: str = "", ts: Optional[float] = None) -> None:
        conf = max(0.0, min(1.0, float(confidence)))
        self._samples.append({
            "confidence": round(conf, 4),
            "correct": bool(correct),
            "context": str(context or "")[:80],
            "strategy": str(strategy or "")[:40],
            "ts": ts or time.time(),
        })
        if len(self._samples) > self._max:
            self._samples = self._samples[-self._max:]
        self.save()

    def pairs(self) -> List[Tuple[float, bool]]:
        """(confidence, correct) tuples, oldest first."""
        return [(float(s["confidence"]), bool(s["correct"]))
                for s in self._samples]

    def report(self, trailing: int = 500) -> CalibrationReport:
        return ConfidenceCalibrationEngine().from_pairs(self.pairs()[-trailing:])

    @property
    def n(self) -> int:
        return len(self._samples)

    def is_well_calibrated(self) -> bool:
        rpt = self.report()
        return rpt.n >= _WELL_CALIBRATED_N and rpt.ece <= _WELL_CALIBRATED_ECE

    def effective_uncertainty_threshold(self) -> float:
        """Exploration bar for the HIGH_UNCERTAINTY gate (S7)."""
        if self.is_well_calibrated():
            return _CALIBRATED_UNCERTAINTY_BAR
        return _DEFAULT_UNCERTAINTY_BAR

    def to_dict(self) -> Dict[str, Any]:
        return {"calibration_samples": self._samples}

    def restore(self, data: Optional[Dict[str, Any]]) -> None:
        if not data:
            return
        self._samples = list(data.get("calibration_samples") or [])
        self._samples = self._samples[-self._max:]

    def save(self) -> None:
        if not self._file:
            return
        try:
            # Atomicity (tmp + fsync + os.replace) is provided by the unified
            # sidecar choke-point, which also applies the maintenance policy.
            write_state_artifact(self._file, self.to_dict(),
                                 ensure_ascii=False, indent=1, artifact="calibration_samples.json")
        except Exception as exc:  # measurement-only store: never break the runtime
            logging.getLogger("aeon.calibration").warning(
                "calibration sample save failed: %s", exc
            )

    def _load(self) -> None:
        if not self._file or not os.path.exists(self._file):
            return
        try:
            with open(self._file, "r", encoding="utf-8") as f:
                self.restore(json.load(f))
        except Exception as exc:
            logging.getLogger("aeon.calibration").warning(
                "calibration samples unreadable (%s); starting empty", exc
            )
            self._samples = []

    def reset(self) -> None:
        self._samples = []
        self.save()
